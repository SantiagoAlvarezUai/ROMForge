"""Instalador automático de 1 clic desde fuentes y Releases oficiales."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from .config import TOOL_SPECS, TOOLS_DIR, ToolDetector

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_USER_AGENT = "ROMForge-ToolInstaller/1.0 (+https://github.com/romforge/romforge)"
_SEVENZR_OFFICIAL_URL = "https://www.7-zip.org/a/7zr.exe"

_GITHUB_REPOS: dict[str, str] = {
    "extract-xiso": "XboxDev/extract-xiso",
    "maxcso": "unknownbrackets/maxcso",
    "chdman": "mamedev/mame",
    "7z": "ip7z/7zip",
}

_MISSING_DLL_EXIT_CODES = {-1073741515, 3221225781, -1073741701, 3221225595}


def _validate_https_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError(f"URL insegura o inválida (se requiere HTTPS): {url}")
    return url


def _is_unsafe_archive_path(member_name: str) -> bool:
    if not member_name or "\x00" in member_name:
        return True
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/"):
        return True
    if re.match(r"^[A-Za-z]:", normalized):
        return True
    parts = [p for p in normalized.split("/") if p]
    if ".." in parts:
        return True
    return False


def select_github_asset(tool_key: str, assets: list[dict[str, Any]]) -> dict[str, Any]:
    """Selecciona el asset oficial correcto para Windows x64 a partir de la API de GitHub."""
    valid = [
        a
        for a in assets
        if isinstance(a, dict)
        and isinstance(a.get("name"), str)
        and isinstance(a.get("browser_download_url"), str)
    ]

    if tool_key == "extract-xiso":
        candidates: list[tuple[int, dict[str, Any]]] = []
        for a in valid:
            n = a["name"].lower()
            if not n.endswith(".zip"):
                continue
            if "debug" in n or "linux" in n or "macos" in n or "osx" in n or "ubuntu" in n:
                continue
            if "win64" in n and "release" in n:
                candidates.append((100, a))
            elif "win64" in n or ("windows" in n and "64" in n):
                candidates.append((90, a))
            elif "win32" in n and "release" in n:
                candidates.append((80, a))
            elif "win32" in n or "windows" in n or "win" in n:
                candidates.append((70, a))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]

    elif tool_key == "maxcso":
        candidates = []
        for a in valid:
            n = a["name"].lower()
            if not (n.endswith(".7z") or n.endswith(".zip")):
                continue
            if "linux" in n or "macos" in n or "osx" in n or "src" in n or "source" in n:
                continue
            if "32bit" in n or "win32" in n or "x86" in n:
                candidates.append((50, a))
            elif "win" in n and ("64" in n or "x64" in n):
                candidates.append((100, a))
            elif "windows" in n:
                candidates.append((90, a))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]

    elif tool_key == "chdman":
        candidates = []
        for a in valid:
            n = a["name"].lower()
            if re.match(r"^mame\d+b_(x64|64bit)\.exe$", n):
                candidates.append((100, a))
            elif "mame" in n and ("x64" in n or "64bit" in n) and n.endswith(".exe"):
                candidates.append((80, a))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]

    elif tool_key == "7z":
        candidates = []
        for a in valid:
            n = a["name"].lower()
            if n.endswith("-extra.7z"):
                candidates.append((100, a))
            elif "extra" in n and n.endswith(".7z"):
                candidates.append((80, a))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]

    raise RuntimeError(
        f"No se encontró un asset compatible de Windows para '{tool_key}' en el último release."
    )


def _fetch_json(url: str, timeout: int = 20) -> dict[str, Any]:
    _validate_https_url(url)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise RuntimeError(f"Respuesta JSON inesperada de {url}")
    return data


def resolve_github_release_asset(
    tool_key: str,
    fetch_json_fn: Callable[[str], dict[str, Any]] = _fetch_json,
) -> dict[str, Any]:
    repo = _GITHUB_REPOS[tool_key]
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    release = fetch_json_fn(api_url)
    assets = release.get("assets") or []
    if not isinstance(assets, list):
        raise RuntimeError(f"El release de {repo} no incluye assets.")
    asset = select_github_asset(tool_key, assets)
    return {
        "name": asset["name"],
        "url": _validate_https_url(asset["browser_download_url"]),
        "size": int(asset.get("size") or 0),
        "tag": str(release.get("tag_name") or ""),
    }


def resolve_dolphin_release(
    fetch_json_fn: Callable[[str], dict[str, Any]] = _fetch_json,
) -> dict[str, Any]:
    """Consulta el canal oficial de Dolphin para obtener el paquete Windows x64 (.7z)."""
    last_err: Exception | None = None
    for channel in ("stable", "beta"):
        url = f"https://dolphin-emu.org/update/latest/{channel}"
        try:
            data = fetch_json_fn(url)
        except Exception as exc:
            last_err = exc
            continue

        # Buscar URL directa en artifacts si existe
        artifacts = data.get("artifacts")
        if isinstance(artifacts, list):
            for art in artifacts:
                if not isinstance(art, dict):
                    continue
                sys_name = str(art.get("system") or "").lower()
                dl_url = str(art.get("url") or "")
                if "windows" in sys_name and ("x64" in dl_url.lower() or "x86-64" in sys_name or "x64" in sys_name):
                    if dl_url.lower().endswith(".7z"):
                        return {
                            "name": Path(urllib.parse.urlparse(dl_url).path).name or "dolphin-x64.7z",
                            "url": _validate_https_url(dl_url),
                            "size": 0,
                            "tag": str(data.get("shortrev") or channel),
                        }

        shortrev = str(data.get("shortrev") or data.get("version") or "").strip()
        if shortrev:
            dl_url = f"https://dl.dolphin-emu.org/releases/{shortrev}/dolphin-{shortrev}-x64.7z"
            return {
                "name": f"dolphin-{shortrev}-x64.7z",
                "url": _validate_https_url(dl_url),
                "size": 0,
                "tag": shortrev,
            }

    raise RuntimeError(
        f"No se pudo resolver la descarga oficial de Dolphin ({last_err or 'respuesta inválida'})."
    )


def download_file(
    url: str,
    dest_path: Path,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    timeout: int = 30,
) -> Path:
    """Descarga un archivo por HTTPS con reporte de progreso en vivo."""
    _validate_https_url(url)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})

    downloaded = 0
    last_pct_sent = -1
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        if final_url:
            _validate_https_url(final_url)
        header_len = resp.headers.get("Content-Length")
        total = int(header_len) if header_len and header_len.isdigit() else 0

        with open(dest_path, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if on_progress:
                    pct = int((downloaded * 100) / total) if total > 0 else None
                    if pct is None or pct != last_pct_sent or downloaded == total:
                        if pct is not None:
                            last_pct_sent = pct
                        on_progress(
                            {
                                "pct": pct,
                                "downloaded_bytes": downloaded,
                                "total_bytes": total,
                            }
                        )
    return dest_path


def safe_extract_from_zip(
    zip_path: Path,
    target_basenames: set[str],
    dest_dir: Path,
) -> list[Path]:
    """Extrae únicamente los archivos solicitados de un .zip validando contra zip-slip."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    wanted = {name.lower() for name in target_basenames}
    extracted: list[Path] = []

    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        # Primero validar TODOS los miembros del archivo contra path traversal
        for info in infos:
            if _is_unsafe_archive_path(info.filename):
                raise ValueError(f"Ruta insegura en el archivo ZIP: {info.filename}")

        for info in infos:
            if info.is_dir():
                continue
            base = Path(info.filename.replace("\\", "/")).name
            if base.lower() not in wanted:
                continue
            target_path = (dest_resolved / base).resolve()
            if target_path.parent != dest_resolved and dest_resolved not in target_path.parents:
                raise ValueError(f"Intento de escape fuera del directorio destino: {info.filename}")
            with zf.open(info, "r") as src, open(target_path, "wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted.append(target_path)

    return extracted


def _list_7z_members(extractor_exe: str, archive_path: Path) -> list[str]:
    proc = subprocess.run(
        [extractor_exe, "l", "-slt", str(archive_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        creationflags=_CREATE_NO_WINDOW,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"No se pudo leer el archivo comprimido ({proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()[:160]}"
        )
    members: list[str] = []
    in_listing = False
    for line in proc.stdout.splitlines():
        if line.strip() == "----------":
            in_listing = True
            continue
        if in_listing and line.startswith("Path = "):
            members.append(line[7:].strip())
    return members


def safe_extract_from_7z(
    extractor_exe: str,
    archive_path: Path,
    dest_dir: Path,
    target_basenames: set[str] | None = None,
    prefer_subpath_prefix: str = "",
    rename_map: dict[str, str] | None = None,
    preserve_dolphin_layout: bool = False,
) -> list[Path]:
    """Extrae de forma segura desde .7z / SFX usando un ejecutable 7z sin shell=True."""
    members = _list_7z_members(extractor_exe, archive_path)
    for m in members:
        if _is_unsafe_archive_path(m):
            raise ValueError(f"Ruta insegura en el archivo 7z: {m}")

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    wanted = {n.lower() for n in target_basenames} if target_basenames else set()
    renames = {k.lower(): v for k, v in (rename_map or {}).items()}
    prefix_norm = prefer_subpath_prefix.replace("\\", "/").lower()

    selected_members: list[str] = []
    for m in members:
        m_norm = m.replace("\\", "/")
        base = Path(m_norm).name.lower()
        if preserve_dolphin_layout:
            # Copiar DolphinTool.exe y DLLs/Sys esenciales junto a él
            if base == "dolphintool.exe" or base.endswith(".dll") or "/sys/" in f"/{m_norm.lower()}":
                selected_members.append(m)
        else:
            if base in wanted:
                selected_members.append(m)

    if not selected_members:
        raise RuntimeError("El archivo oficial descargado no contiene el ejecutable esperado.")

    # Si hay varias coincidencias para un mismo nombre (ej. x86 vs x64), priorizar el prefijo
    if not preserve_dolphin_layout and prefix_norm:
        by_name: dict[str, list[str]] = {}
        for m in selected_members:
            b = Path(m.replace("\\", "/")).name.lower()
            by_name.setdefault(b, []).append(m)
        chosen: list[str] = []
        for _b, group in by_name.items():
            preferred = [g for g in group if g.replace("\\", "/").lower().startswith(prefix_norm)]
            chosen.append(preferred[0] if preferred else group[0])
        selected_members = chosen

    extracted_files: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="romforge_7z_") as tmp_extract:
        tmp_root = Path(tmp_extract).resolve()
        if preserve_dolphin_layout:
            cmd = [extractor_exe, "x", "-y", f"-o{tmp_root}", str(archive_path)]
            # Extraer en bloques si es razonable; para Dolphin x64, -r con patrones es rápido
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                creationflags=_CREATE_NO_WINDOW,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Fallo al extraer Dolphin: {proc.stderr.strip() or proc.stdout.strip()[:160]}")

            # Encontrar la carpeta donde quedó DolphinTool.exe
            found_dt = next(tmp_root.rglob("DolphinTool.exe"), None)
            if found_dt is None:
                raise RuntimeError("No se encontró DolphinTool.exe dentro del archivo de Dolphin.")
            dt_root = found_dt.parent
            for item in dt_root.iterdir():
                target = (dest_resolved / item.name).resolve()
                if dest_resolved not in target.parents and target != dest_resolved:
                    raise ValueError(f"Ruta fuera de destino: {item.name}")
                if item.is_file() and (item.suffix.lower() in (".dll", ".exe") or item.name.lower() == "dolphintool.exe"):
                    if item.name.lower() == "dolphintool.exe" or item.suffix.lower() == ".dll":
                        shutil.copy2(item, target)
                        extracted_files.append(target)
                elif item.is_dir() and item.name.lower() == "sys":
                    if target.exists():
                        shutil.rmtree(target)
                    shutil.copytree(item, target)
        else:
            cmd = [extractor_exe, "x", "-y", f"-o{tmp_root}", str(archive_path), *selected_members]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                creationflags=_CREATE_NO_WINDOW,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Fallo al extraer archivo 7z: {proc.stderr.strip() or proc.stdout.strip()[:160]}")

            for m in selected_members:
                src = (tmp_root / m.replace("\\", "/")).resolve()
                if not src.is_file():
                    continue
                if tmp_root not in src.parents:
                    raise ValueError(f"Archivo extraído fuera de directorio temporal: {m}")
                out_name = renames.get(src.name.lower(), src.name)
                target = (dest_resolved / out_name).resolve()
                if target.parent != dest_resolved:
                    raise ValueError(f"Destino inválido: {out_name}")
                shutil.copy2(src, target)
                extracted_files.append(target)

    return extracted_files


def _can_run_7z(exe_path: str) -> bool:
    try:
        proc = subprocess.run(
            [exe_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=_CREATE_NO_WINDOW,
            check=False,
        )
        return proc.returncode == 0 and "7-zip" in (proc.stdout + proc.stderr).lower()
    except OSError:
        return False


def verify_tool_binary(tool_key: str, exe_path: Path) -> tuple[bool, str]:
    """Ejecuta un chequeo rápido sin shell=True para confirmar que el binario funciona."""
    if not exe_path.is_file() or exe_path.stat().st_size == 0:
        return False, "El ejecutable no existe o está vacío."

    args_map: dict[str, list[str]] = {
        "extract-xiso": [str(exe_path), "-h"],
        "maxcso": [str(exe_path), "--help"],
        "chdman": [str(exe_path)],
        "DolphinTool": [str(exe_path), "--help"],
        "7z": [str(exe_path)],
    }
    args = args_map.get(tool_key, [str(exe_path), "--help"])

    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
            check=False,
        )
    except OSError as exc:
        return False, f"No se pudo ejecutar {exe_path.name}: {exc}"
    except subprocess.TimeoutExpired:
        return False, f"Tiempo agotado al verificar {exe_path.name}."

    output = f"{proc.stdout}\n{proc.stderr}".lower()

    if proc.returncode in _MISSING_DLL_EXIT_CODES:
        return (
            False,
            f"Falta una DLL del sistema (ej. Visual C++ Redistributable x64). Código {proc.returncode}.",
        )

    if tool_key == "extract-xiso":
        ok = ("extract-xiso" in output or "xiso" in output or "usage" in output) and proc.returncode in (0, 1)
    elif tool_key == "maxcso":
        ok = ("maxcso" in output or "usage" in output or "format" in output) and proc.returncode in (0, 1)
    elif tool_key == "chdman":
        ok = ("chdman" in output or "mame" in output) and proc.returncode in (0, 1, 2)
    elif tool_key == "DolphinTool":
        ok = ("dolphintool" in output or "convert" in output or "usage" in output) and proc.returncode in (0, 1)
    elif tool_key == "7z":
        ok = "7-zip" in output and proc.returncode == 0
    else:
        ok = proc.returncode == 0

    if not ok:
        snippet = (proc.stderr.strip() or proc.stdout.strip() or f"código {proc.returncode}")[:120]
        return False, f"La verificación falló: {snippet}"
    return True, "OK"


class ToolInstaller:
    """Gestor de descargas e instalación automática en segundo plano."""

    def __init__(
        self,
        detector: ToolDetector,
        tools_dir: Path = TOOLS_DIR,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.detector = detector
        self.tools_dir = Path(tools_dir)
        self._on_event = on_event or (lambda _evt: None)
        self._lock = threading.Lock()
        self._active_tools: set[str] = set()
        self._batch_running = False

    def get_active_tools(self) -> list[str]:
        with self._lock:
            return sorted(self._active_tools)

    def _emit(self, event_type: str, data: Any) -> None:
        try:
            self._on_event({"type": event_type, "data": data})
        except Exception:
            pass

    def _emit_progress(
        self,
        tool_key: str,
        phase: str,
        message: str,
        pct: int | None = None,
        done: bool = False,
        ok: bool | None = None,
    ) -> None:
        self._emit(
            "tool_install_progress",
            {
                "tool_key": tool_key,
                "phase": phase,
                "message": message,
                "pct": pct,
                "done": done,
                "ok": ok,
            },
        )

    def _emit_tools_updated(self) -> None:
        self._emit("tools_updated", self.detector.detect_all_tools())

    def install_tool(self, tool_key: str) -> dict[str, Any]:
        if tool_key not in TOOL_SPECS:
            return {"ok": False, "error": f"Herramienta desconocida: {tool_key}"}
        with self._lock:
            if tool_key in self._active_tools:
                return {"ok": False, "error": f"{tool_key} ya se está instalando."}
            self._active_tools.add(tool_key)

        threading.Thread(
            target=self._run_single,
            args=(tool_key,),
            daemon=True,
            name=f"ROMForge-Install-{tool_key}",
        ).start()
        return {"ok": True}

    def install_missing_tools(self) -> dict[str, Any]:
        with self._lock:
            if self._batch_running:
                return {"ok": False, "error": "Ya hay una instalación automática en curso."}
            tools = self.detector.detect_all_tools()
            missing = [k for k, info in tools.items() if not info["found"]]
            if not missing:
                return {"ok": True, "count": 0, "message": "Todas las herramientas ya están instaladas."}
            # Instalar 7z primero porque ayuda a extraer otros paquetes .7z
            if "7z" in missing:
                missing.remove("7z")
                missing.insert(0, "7z")
            self._batch_running = True
            for k in missing:
                self._active_tools.add(k)

        threading.Thread(
            target=self._run_batch,
            args=(missing,),
            daemon=True,
            name="ROMForge-Install-All",
        ).start()
        return {"ok": True, "count": len(missing), "tools": missing}

    def _run_single(self, tool_key: str) -> None:
        try:
            ok, msg = self.install_tool_sync(tool_key)
            self._emit_progress(
                tool_key,
                "done" if ok else "error",
                msg,
                pct=100 if ok else None,
                done=True,
                ok=ok,
            )
            self._emit_tools_updated()
        finally:
            with self._lock:
                self._active_tools.discard(tool_key)

    def _run_batch(self, missing: list[str]) -> None:
        try:
            for key in missing:
                try:
                    ok, msg = self.install_tool_sync(key)
                    self._emit_progress(
                        key,
                        "done" if ok else "error",
                        msg,
                        pct=100 if ok else None,
                        done=True,
                        ok=ok,
                    )
                finally:
                    with self._lock:
                        self._active_tools.discard(key)
                    self._emit_tools_updated()
        finally:
            with self._lock:
                self._batch_running = False

    def _ensure_7z_extractor(
        self,
        tmp_dir: Path,
        tool_key: str,
        download_fn: Callable[..., Path] = download_file,
    ) -> str:
        info = self.detector.detect_tool("7z")
        if info["found"] and info["path"] and _can_run_7z(info["path"]):
            return info["path"]

        self._emit_progress(
            tool_key,
            "bootstrap",
            "Descargando extractor temporal oficial 7zr.exe...",
            pct=5,
        )
        sevenzr_path = tmp_dir / "7zr.exe"
        download_fn(_SEVENZR_OFFICIAL_URL, sevenzr_path, timeout=30)
        if not _can_run_7z(str(sevenzr_path)):
            raise RuntimeError("No se pudo iniciar el extractor temporal 7zr.exe.")
        return str(sevenzr_path)

    def install_tool_sync(
        self,
        tool_key: str,
        *,
        fetch_json_fn: Callable[[str], dict[str, Any]] = _fetch_json,
        download_fn: Callable[..., Path] = download_file,
    ) -> tuple[bool, str]:
        """Ejecuta descarga, extracción segura, limpieza temporal y chequeo de salud."""
        self.tools_dir.mkdir(parents=True, exist_ok=True)
        extracted_paths: list[Path] = []

        # DolphinTool: re-verificar primero instalaciones locales antes de bajar
        if tool_key == "DolphinTool":
            existing = self.detector.detect_tool("DolphinTool")
            if existing["found"] and existing["path"]:
                ok, msg = verify_tool_binary("DolphinTool", Path(existing["path"]))
                if ok:
                    return True, f"DolphinTool detectado y verificado ({existing['source']})."

        with tempfile.TemporaryDirectory(prefix=f"romforge_{tool_key}_") as tmp:
            tmp_dir = Path(tmp)
            try:
                self._emit_progress(tool_key, "resolve", "Consultando release oficial...", pct=2)

                if tool_key == "extract-xiso":
                    asset = resolve_github_release_asset("extract-xiso", fetch_json_fn)
                    archive_path = tmp_dir / asset["name"]
                    self._download_with_events(tool_key, asset, archive_path, download_fn)
                    self._emit_progress(tool_key, "extract", "Extrayendo extract-xiso.exe...", pct=92)
                    extracted_paths = safe_extract_from_zip(
                        archive_path, {"extract-xiso.exe"}, self.tools_dir
                    )
                    if not extracted_paths:
                        raise RuntimeError("No se encontró extract-xiso.exe dentro del ZIP oficial.")
                    exe_path = extracted_paths[0]

                elif tool_key == "maxcso":
                    asset = resolve_github_release_asset("maxcso", fetch_json_fn)
                    archive_path = tmp_dir / asset["name"]
                    self._download_with_events(tool_key, asset, archive_path, download_fn)
                    self._emit_progress(tool_key, "extract", "Extrayendo maxcso.exe...", pct=90)
                    if archive_path.suffix.lower() == ".zip":
                        extracted_paths = safe_extract_from_zip(
                            archive_path, {"maxcso.exe"}, self.tools_dir
                        )
                    else:
                        extractor = self._ensure_7z_extractor(tmp_dir, tool_key, download_fn)
                        extracted_paths = safe_extract_from_7z(
                            extractor,
                            archive_path,
                            self.tools_dir,
                            target_basenames={"maxcso.exe"},
                        )
                    exe_path = extracted_paths[0]

                elif tool_key == "chdman":
                    asset = resolve_github_release_asset("chdman", fetch_json_fn)
                    archive_path = tmp_dir / asset["name"]
                    self._download_with_events(tool_key, asset, archive_path, download_fn)
                    self._emit_progress(tool_key, "extract", "Extrayendo solo chdman.exe...", pct=92)
                    extractor = self._ensure_7z_extractor(tmp_dir, tool_key, download_fn)
                    extracted_paths = safe_extract_from_7z(
                        extractor,
                        archive_path,
                        self.tools_dir,
                        target_basenames={"chdman.exe"},
                    )
                    exe_path = extracted_paths[0]

                elif tool_key == "7z":
                    # Intentar paquete oficial 7z-extra (x64/7za.exe con soporte ZIP + 7z)
                    try:
                        asset = resolve_github_release_asset("7z", fetch_json_fn)
                        archive_path = tmp_dir / asset["name"]
                        extractor = self._ensure_7z_extractor(tmp_dir, tool_key, download_fn)
                        self._download_with_events(tool_key, asset, archive_path, download_fn)
                        self._emit_progress(tool_key, "extract", "Extrayendo 7za.exe como 7z.exe...", pct=92)
                        extracted_paths = safe_extract_from_7z(
                            extractor,
                            archive_path,
                            self.tools_dir,
                            target_basenames={"7za.exe"},
                            prefer_subpath_prefix="x64/",
                            rename_map={"7za.exe": "7z.exe"},
                        )
                        exe_path = extracted_paths[0]
                    except Exception:
                        # Respaldo: 7zr.exe oficial (standalone para archivos .7z)
                        fallback_path = self.tools_dir / "7z.exe"
                        self._emit_progress(
                            tool_key,
                            "download",
                            "Descargando 7zr.exe oficial...",
                            pct=50,
                        )
                        download_fn(_SEVENZR_OFFICIAL_URL, fallback_path, timeout=30)
                        extracted_paths = [fallback_path]
                        exe_path = fallback_path

                elif tool_key == "DolphinTool":
                    asset = resolve_dolphin_release(fetch_json_fn)
                    archive_path = tmp_dir / asset["name"]
                    self._download_with_events(tool_key, asset, archive_path, download_fn)
                    self._emit_progress(
                        tool_key,
                        "extract",
                        "Extrayendo DolphinTool.exe y DLLs en tools/Dolphin...",
                        pct=90,
                    )
                    extractor = self._ensure_7z_extractor(tmp_dir, tool_key, download_fn)
                    dolphin_dir = self.tools_dir / "Dolphin"
                    extracted_paths = safe_extract_from_7z(
                        extractor,
                        archive_path,
                        dolphin_dir,
                        preserve_dolphin_layout=True,
                    )
                    exe_path = dolphin_dir / "DolphinTool.exe"
                    if not exe_path.is_file():
                        raise RuntimeError("No se encontró DolphinTool.exe tras la extracción.")

                else:
                    raise ValueError(f"Herramienta no soportada: {tool_key}")

                self._emit_progress(tool_key, "verify", f"Verificando {exe_path.name}...", pct=96)
                ok, reason = verify_tool_binary(tool_key, exe_path)
                if not ok:
                    # Limpiar archivos recién instalados si la verificación falla
                    if tool_key == "DolphinTool" and (self.tools_dir / "Dolphin").is_dir():
                        shutil.rmtree(self.tools_dir / "Dolphin", ignore_errors=True)
                    else:
                        for p in extracted_paths:
                            try:
                                if p.is_file():
                                    p.unlink()
                            except OSError:
                                pass
                    return False, reason

                return True, f"Instalada y verificada en {exe_path.name}."

            except urllib.error.HTTPError as exc:
                return False, f"Error HTTP {exc.code} al descargar desde la fuente oficial."
            except urllib.error.URLError as exc:
                return False, f"Error de conexión: {exc.reason}"
            except Exception as exc:
                return False, str(exc)

    def _download_with_events(
        self,
        tool_key: str,
        asset: dict[str, Any],
        dest_path: Path,
        download_fn: Callable[..., Path],
    ) -> None:
        name = asset["name"]
        expected_total = int(asset.get("size") or 0)

        def on_dl(info: dict[str, Any]) -> None:
            downloaded = int(info.get("downloaded_bytes") or 0)
            total = int(info.get("total_bytes") or expected_total)
            if total > 0:
                pct = min(88, max(5, int((downloaded * 83) / total) + 5))
                mb_dl = downloaded / (1024 * 1024)
                mb_tot = total / (1024 * 1024)
                msg = f"Descargando {name} ({mb_dl:.1f}/{mb_tot:.1f} MB)..."
            else:
                pct = None
                mb_dl = downloaded / (1024 * 1024)
                msg = f"Descargando {name} ({mb_dl:.1f} MB)..."
            self._emit_progress(tool_key, "download", msg, pct=pct)

        self._emit_progress(tool_key, "download", f"Descargando {name}...", pct=5)
        download_fn(asset["url"], dest_path, on_progress=on_dl, timeout=60)
