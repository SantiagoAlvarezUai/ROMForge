"""Motor de cola de conversión con subprocesos en vivo y cancelación limpia."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .catalog import (
    CONVERSIONS,
    CommandSpec,
    build_command,
    calculate_input_size,
    dir_size_bytes,
    parse_gdi_tracks,
)
from .config import ConfigManager, ToolDetector

_PROGRESS_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
_SEVENZIP_SIZE_RE = re.compile(r"Size:\s*(\d+)", re.IGNORECASE)
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_MAX_LOGS = 800


@dataclass
class QueueItem:
    id: str
    console_id: str
    conversion_id: str
    conversion_label: str
    tool: str
    input_path: str
    filename: str
    output_dir: str
    output_path: str = ""
    options: dict[str, Any] = field(default_factory=dict)
    input_size: int = 0
    output_size: int | None = None
    savings_pct: float | None = None
    status: str = "pending"  # pending | running | ok | error | cancelled
    progress: float | None = None
    message: str = "Pendiente"
    command_preview: str = ""
    deleted_source: bool = False
    is_verify: bool = False
    related_inputs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "console_id": self.console_id,
            "conversion_id": self.conversion_id,
            "conversion_label": self.conversion_label,
            "tool": self.tool,
            "input_path": self.input_path,
            "filename": self.filename,
            "output_dir": self.output_dir,
            "output_path": self.output_path,
            "options": dict(self.options),
            "input_size": self.input_size,
            "output_size": self.output_size,
            "savings_pct": self.savings_pct,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "command_preview": self.command_preview,
            "deleted_source": self.deleted_source,
            "is_verify": self.is_verify,
        }


def _snapshot_dir(directory: Path) -> dict[str, tuple[int, int]]:
    snap: dict[str, tuple[int, int]] = {}
    if not directory.is_dir():
        return snap
    for root, _dirs, files in os.walk(directory):
        for fname in files:
            fpath = Path(root) / fname
            try:
                st = fpath.stat()
                rel = str(fpath.relative_to(directory)).lower()
                snap[rel] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
    return snap


def _compute_output_size(
    spec: CommandSpec,
    before_snap: dict[str, tuple[int, int]] | None,
    raw_output: str,
) -> tuple[int, str]:
    if spec.is_verify:
        return 0, ""

    if spec.output_mode == "file":
        if not spec.output_paths:
            return 0, ""
        p = spec.output_paths[0]
        return (p.stat().st_size if p.is_file() else 0), str(p)

    if spec.output_mode == "multi_file":
        total = 0
        primary = str(spec.output_paths[0]) if spec.output_paths else ""
        for p in spec.output_paths:
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
        return total, primary

    if spec.output_mode == "gdi":
        if not spec.output_paths:
            return 0, ""
        gdi_path = spec.output_paths[0]
        if not gdi_path.is_file():
            return 0, str(gdi_path)
        total = gdi_path.stat().st_size
        for track in parse_gdi_tracks(gdi_path):
            try:
                total += track.stat().st_size
            except OSError:
                pass
        return total, str(gdi_path)

    if spec.output_mode == "dir":
        if not spec.output_paths:
            return 0, ""
        target = spec.output_paths[0]
        return dir_size_bytes(target), str(target)

    if spec.output_mode == "extract_dir" and spec.extract_dir:
        after_snap = _snapshot_dir(spec.extract_dir)
        before = before_snap or {}
        total = 0
        for rel, (size, mtime_ns) in after_snap.items():
            prev = before.get(rel)
            if prev is None or prev[0] != size or prev[1] != mtime_ns:
                total += size
        if total == 0:
            # Fallback si 7z sobrescribió un archivo idéntico (tamaño/mtime)
            matches = _SEVENZIP_SIZE_RE.findall(raw_output)
            if matches:
                try:
                    total = int(matches[-1])
                except ValueError:
                    total = 0
        return total, str(spec.extract_dir)

    return 0, ""


def _kill_process_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return
    try:
        proc.wait(timeout=1.5)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        proc.kill()
    except OSError:
        pass
    if os.name == "nt" and proc.poll() is None:
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
                timeout=3,
                check=False,
            )
        except Exception:
            pass


def _is_same_path(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return str(a).lower() == str(b).lower()


class ConversionEngine:
    """Gestiona la cola y ejecuta conversiones reales en un hilo secundario."""

    def __init__(
        self,
        config: ConfigManager,
        detector: ToolDetector,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.config = config
        self.detector = detector
        self._on_event = on_event or (lambda _evt: None)
        self._lock = threading.RLock()
        self._queue: list[QueueItem] = []
        self._logs: list[dict[str, str]] = []
        self._running = False
        self._cancel_event = threading.Event()
        self._active_proc: subprocess.Popen[bytes] | None = None
        self._worker: threading.Thread | None = None
        self._last_output_dir: str = ""

    def _emit(self, event_type: str, data: Any) -> None:
        try:
            self._on_event({"type": event_type, "data": data})
        except Exception:
            pass

    def _log(self, text: str, level: str = "info") -> None:
        entry = {
            "ts": time.strftime("%H:%M:%S"),
            "level": level,
            "text": text,
        }
        with self._lock:
            self._logs.append(entry)
            if len(self._logs) > _MAX_LOGS:
                self._logs = self._logs[-_MAX_LOGS:]
        self._emit("log", entry)

    def get_queue(self) -> list[dict[str, Any]]:
        with self._lock:
            return [item.to_dict() for item in self._queue]

    def get_logs(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self._logs)

    def clear_logs(self) -> None:
        with self._lock:
            self._logs.clear()

    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def get_last_output_dir(self) -> str:
        with self._lock:
            return self._last_output_dir

    def _emit_queue(self) -> None:
        self._emit("queue_updated", self.get_queue())

    def add_paths(
        self,
        paths: list[str | Path],
        console_id: str,
        conversion_id: str,
        output_dir: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if conversion_id not in CONVERSIONS:
            raise ValueError(f"Conversión inválida: {conversion_id}")
        conv = CONVERSIONS[conversion_id]
        added: list[QueueItem] = []

        with self._lock:
            existing_keys = {
                (
                    str(Path(it.input_path).resolve()).lower(),
                    it.conversion_id,
                )
                for it in self._queue
                if it.status in ("pending", "running")
            }

            for raw_p in paths:
                p = Path(raw_p)
                if not p.exists():
                    continue
                norm_key = (str(p.resolve()).lower(), conversion_id)
                if norm_key in existing_keys:
                    continue
                existing_keys.add(norm_key)

                size_bytes, related = calculate_input_size(p)
                out_dir_str = str(Path(output_dir).resolve()) if output_dir else ""
                item = QueueItem(
                    id=uuid.uuid4().hex[:10],
                    console_id=console_id,
                    conversion_id=conversion_id,
                    conversion_label=conv["label"],
                    tool=conv["tool"],
                    input_path=str(p.resolve()),
                    filename=p.name,
                    output_dir=out_dir_str,
                    options=dict(options or {}),
                    input_size=size_bytes,
                    is_verify=bool(conv.get("is_verify", False)),
                    related_inputs=[str(r.resolve()) for r in related],
                )
                self._queue.append(item)
                added.append(item)

        if added:
            self._log(
                f"Añadido(s) {len(added)} elemento(s) a la cola ({conv['label']}).",
                "info",
            )
            self._emit_queue()
        return self.get_queue()

    def remove_item(self, item_id: str) -> list[dict[str, Any]]:
        with self._lock:
            self._queue = [
                it
                for it in self._queue
                if not (it.id == item_id and it.status != "running")
            ]
        self._emit_queue()
        return self.get_queue()

    def clear_completed(self) -> list[dict[str, Any]]:
        with self._lock:
            self._queue = [
                it
                for it in self._queue
                if it.status in ("pending", "running")
            ]
        self._emit_queue()
        return self.get_queue()

    def clear_queue(self) -> list[dict[str, Any]]:
        with self._lock:
            if self._running:
                self._queue = [it for it in self._queue if it.status == "running"]
            else:
                self._queue.clear()
        self._emit_queue()
        return self.get_queue()

    def start(
        self,
        output_dir: str | None = None,
        options: dict[str, Any] | None = None,
        options_conversion_id: str | None = None,
        delete_original: bool = False,
        delete_confirmed: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if self._running:
                return {"ok": False, "error": "Ya hay una conversión en curso."}
            pending = [it for it in self._queue if it.status == "pending"]
            if not pending:
                return {"ok": False, "error": "No hay archivos pendientes en la cola."}
            if delete_original and not delete_confirmed:
                return {
                    "ok": False,
                    "error": "Debes confirmar explícitamente antes de eliminar archivos originales.",
                }
            self._running = True
            self._cancel_event.clear()

        self._emit("run_state", {"running": True})
        self._worker = threading.Thread(
            target=self._run_loop,
            args=(
                output_dir,
                dict(options or {}),
                options_conversion_id,
                bool(delete_original),
                bool(delete_confirmed),
            ),
            daemon=True,
            name="ROMForge-Worker",
        )
        self._worker.start()
        return {"ok": True}

    def wait(self, timeout: float | None = None) -> None:
        worker = self._worker
        if worker and worker.is_alive():
            worker.join(timeout=timeout)

    def cancel(self) -> dict[str, Any]:
        self._cancel_event.set()
        with self._lock:
            proc = self._active_proc
        if proc is not None and proc.poll() is None:
            self._log("Cancelando proceso activo...", "warn")
            _kill_process_tree(proc)
        return {"ok": True}

    def _run_loop(
        self,
        override_output_dir: str | None,
        run_options: dict[str, Any],
        options_conversion_id: str | None,
        delete_original: bool,
        delete_confirmed: bool,
    ) -> None:
        try:
            while not self._cancel_event.is_set():
                with self._lock:
                    next_item = next(
                        (it for it in self._queue if it.status == "pending"),
                        None,
                    )
                if next_item is None:
                    break
                self._process_item(
                    next_item,
                    override_output_dir,
                    run_options,
                    options_conversion_id,
                    delete_original,
                    delete_confirmed,
                )

            if self._cancel_event.is_set():
                self._log("Cola detenida por el usuario.", "warn")
            else:
                self._log("Cola finalizada.", "ok")
        finally:
            with self._lock:
                self._active_proc = None
                self._running = False
            self._emit("run_state", {"running": False})
            self._emit_queue()

    def _process_item(
        self,
        item: QueueItem,
        override_output_dir: str | None,
        run_options: dict[str, Any],
        options_conversion_id: str | None,
        delete_original: bool,
        delete_confirmed: bool,
    ) -> None:
        tool_info = self.detector.detect_tool(item.tool)
        if not tool_info["found"] or not tool_info["path"]:
            item.status = "error"
            item.message = f"No se encontró {tool_info['exe']}"
            self._log(
                f"[ERROR] {item.filename}: {tool_info['exe']} no está disponible. "
                "Copialo en /tools/ o configuralo en Configuración.",
                "error",
            )
            self._emit("item_updated", item.to_dict())
            return

        merged_opts = dict(item.options)
        if not options_conversion_id or options_conversion_id == item.conversion_id:
            merged_opts.update(run_options)

        in_path = Path(item.input_path)
        target_out_dir_str = override_output_dir or item.output_dir or ""
        out_dir = Path(target_out_dir_str) if target_out_dir_str else in_path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        item.output_dir = str(out_dir)

        try:
            spec = build_command(
                conversion_id=item.conversion_id,
                tool_path=tool_info["path"],
                input_path=in_path,
                output_dir=out_dir,
                options=merged_opts,
            )
        except Exception as exc:
            item.status = "error"
            item.message = str(exc)
            self._log(f"[ERROR] {item.filename}: {exc}", "error")
            self._emit("item_updated", item.to_dict())
            return

        cmd_preview = subprocess.list2cmdline(spec.args)
        item.status = "running"
        item.progress = 0.0
        item.message = "Convirtiendo..."
        item.command_preview = cmd_preview
        self._emit("item_updated", item.to_dict())

        self._log(f"Iniciando: {item.filename}", "accent")
        self._log(f"$ {cmd_preview}", "cmd")

        before_snap = (
            _snapshot_dir(spec.extract_dir)
            if spec.output_mode == "extract_dir" and spec.extract_dir
            else None
        )

        raw_chunks: list[str] = []
        returncode: int | None = None
        last_progress_emit = 0.0

        try:
            proc = subprocess.Popen(
                spec.args,
                cwd=spec.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                creationflags=_CREATE_NO_WINDOW,
            )
            with self._lock:
                self._active_proc = proc

            buf = ""
            assert proc.stdout is not None
            while True:
                chunk = proc.stdout.read(256)
                if not chunk:
                    break
                decoded = chunk.decode("utf-8", errors="replace")
                raw_chunks.append(decoded)
                buf += decoded
                while "\r" in buf or "\n" in buf:
                    idx_r = buf.find("\r")
                    idx_n = buf.find("\n")
                    if idx_r == -1:
                        sep_idx = idx_n
                    elif idx_n == -1:
                        sep_idx = idx_r
                    else:
                        sep_idx = min(idx_r, idx_n)
                    line = buf[:sep_idx].strip()
                    buf = buf[sep_idx + 1 :]
                    if not line:
                        continue
                    pm = _PROGRESS_RE.search(line)
                    if pm:
                        try:
                            pct = max(0.0, min(100.0, float(pm.group(1))))
                            item.progress = pct
                            now = time.monotonic()
                            if now - last_progress_emit >= 0.066:
                                last_progress_emit = now
                                self._emit("item_updated", item.to_dict())
                        except ValueError:
                            pass
                    # Evita saturar la consola con miles de líneas idénticas de progreso
                    if not (pm and "%" in line and len(line) < 90):
                        self._log(line, "stdout")
                    else:
                        now = time.monotonic()
                        if last_progress_emit == now:
                            item.message = line[:64]

            tail = buf.strip()
            if tail:
                self._log(tail, "stdout")

            returncode = proc.wait()
        except OSError as exc:
            item.status = "error"
            item.progress = None
            item.message = f"Error ejecutando herramienta: {exc}"
            self._log(f"[ERROR] No se pudo ejecutar {tool_info['exe']}: {exc}", "error")
            self._emit("item_updated", item.to_dict())
            return
        finally:
            if "proc" in locals() and proc.stdout is not None:
                try:
                    proc.stdout.close()
                except OSError:
                    pass
            with self._lock:
                self._active_proc = None

        if self._cancel_event.is_set():
            item.status = "cancelled"
            item.progress = None
            item.message = "Cancelado"
            self._log(f"[CANCELADO] {item.filename}", "warn")
            self._emit("item_updated", item.to_dict())
            return

        raw_output = "".join(raw_chunks)
        if returncode != 0:
            item.status = "error"
            item.progress = None
            item.message = f"Error (código {returncode})"
            self._log(
                f"[ERROR] {item.filename} terminó con código {returncode}.",
                "error",
            )
            self._emit("item_updated", item.to_dict())
            return

        # Verificar tamaño de salida
        out_size, primary_out = _compute_output_size(spec, before_snap, raw_output)
        item.output_path = primary_out

        if not spec.is_verify and out_size <= 0:
            item.status = "error"
            item.progress = None
            item.message = "Salida vacía o no encontrada"
            self._log(
                f"[ERROR] {item.filename}: código 0 pero no se encontró salida con tamaño > 0.",
                "error",
            )
            self._emit("item_updated", item.to_dict())
            return

        item.status = "ok"
        item.progress = 100.0
        with self._lock:
            self._last_output_dir = str(out_dir)

        if spec.is_verify:
            item.output_size = None
            item.savings_pct = None
            item.message = "Verificado OK"
            self._log(f"[OK] Verificación correcta: {item.filename}", "ok")
        else:
            item.output_size = out_size
            if item.input_size > 0:
                item.savings_pct = round(
                    ((item.input_size - out_size) / item.input_size) * 100.0, 1
                )
            else:
                item.savings_pct = 0.0
            item.message = "Completado"
            self._log(
                f"[OK] {item.filename} → {Path(primary_out).name if primary_out else 'OK'} "
                f"(ahorro: {item.savings_pct:+.1f}%)",
                "ok",
            )

            # Regla de seguridad estricta para borrar el original
            if (
                delete_original
                and delete_confirmed
                and returncode == 0
                and not spec.is_verify
                and not spec.same_path_overwrite
                and out_size > 0
                and not self._cancel_event.is_set()
            ):
                output_set = [Path(p) for p in spec.output_paths]
                deleted_any = False
                for src_str in item.related_inputs:
                    src = Path(src_str)
                    if any(_is_same_path(src, out_p) for out_p in output_set):
                        continue
                    try:
                        if src.is_file():
                            src.unlink()
                            deleted_any = True
                            self._log(f"[BORRADO] Original eliminado: {src.name}", "warn")
                        elif src.is_dir():
                            import shutil
                            shutil.rmtree(src)
                            deleted_any = True
                            self._log(f"[BORRADO] Carpeta original eliminada: {src.name}", "warn")
                    except OSError as exc:
                        self._log(
                            f"[AVISO] No se pudo borrar {src.name}: {exc}",
                            "warn",
                        )
                item.deleted_source = deleted_any

        self._emit("item_updated", item.to_dict())
