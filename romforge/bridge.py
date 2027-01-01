"""Puente JS <-> Python para pywebview con diálogos nativos de Windows."""

from __future__ import annotations

import json
import os
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable

import webview

from .catalog import (
    CONVERSIONS,
    get_catalog_payload,
    get_extensions_for,
    scan_folder_for_conversion,
)
from .config import PROJECT_ROOT, TOOL_SPECS, TOOLS_DIR, ConfigManager, ToolDetector
from .engine import ConversionEngine
from .tool_installer import ToolInstaller


def _dialog_open_const() -> Any:
    file_dialog = getattr(webview, "FileDialog", None)
    if file_dialog is not None and hasattr(file_dialog, "OPEN"):
        return file_dialog.OPEN
    return getattr(webview, "OPEN_DIALOG")


def _dialog_folder_const() -> Any:
    file_dialog = getattr(webview, "FileDialog", None)
    if file_dialog is not None and hasattr(file_dialog, "FOLDER"):
        return file_dialog.FOLDER
    return getattr(webview, "FOLDER_DIALOG")


class RomForgeApi:
    """API expuesta a window.pywebview.api."""

    def __init__(
        self,
        config: ConfigManager,
        detector: ToolDetector,
        engine: ConversionEngine,
        installer: ToolInstaller | None = None,
        on_smoke_ready: Callable[[bool, str], None] | None = None,
    ) -> None:
        self._config = config
        self._detector = detector
        self._engine = engine
        self._installer = installer
        self._window: webview.Window | None = None
        self._on_smoke_ready = on_smoke_ready
        self._closing = False

    def attach_window(self, window: webview.Window) -> None:
        self._window = window

    def mark_closing(self) -> None:
        self._closing = True

    def push_event(self, payload: dict[str, Any]) -> None:
        if self._closing or self._window is None:
            return
        try:
            encoded = json.dumps(payload, ensure_ascii=False)
            self._window.evaluate_js(
                f"window.__romforgeEvent && window.__romforgeEvent({encoded})"
            )
        except Exception:
            pass

    # --- Bootstrap & config ---
    def get_bootstrap(self) -> dict[str, Any]:
        return {
            "catalog": get_catalog_payload(),
            "tools": self._detector.detect_all_tools(),
            "config": self._config.data,
            "tools_dir": str(TOOLS_DIR),
            "queue": self._engine.get_queue(),
            "logs": self._engine.get_logs(),
            "running": self._engine.is_running(),
            "installing_tools": self._installer.get_active_tools() if self._installer else [],
            "smoke_mode": self._on_smoke_ready is not None,
        }

    def refresh_tools(self) -> dict[str, dict[str, Any]]:
        return self._detector.detect_all_tools()

    def install_tool(self, tool_key: str) -> dict[str, Any]:
        if self._installer is None:
            return {"ok": False, "error": "Instalador no disponible."}
        return self._installer.install_tool(tool_key)

    def install_missing_tools(self) -> dict[str, Any]:
        if self._installer is None:
            return {"ok": False, "error": "Instalador no disponible."}
        return self._installer.install_missing_tools()

    def open_official_url(self, tool_key: str) -> dict[str, Any]:
        spec = TOOL_SPECS.get(tool_key)
        if not spec:
            return {"ok": False, "error": "Herramienta desconocida."}
        url = spec.get("official_url", "")
        if not url.startswith("https://"):
            return {"ok": False, "error": "URL oficial no válida."}
        try:
            webbrowser.open(url)
            return {"ok": True, "url": url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def pick_tool_exe(self, tool_key: str) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "tools": self._detector.detect_all_tools()}
        current = self._config.get_tool_override(tool_key)
        initial_dir = str(Path(current).parent) if current and Path(current).exists() else str(TOOLS_DIR)
        result = self._window.create_file_dialog(
            _dialog_open_const(),
            directory=initial_dir,
            allow_multiple=False,
            file_types=("Ejecutables (*.exe)", "Todos los archivos (*.*)"),
        )
        if result and len(result) > 0:
            self._config.set_tool_override(tool_key, result[0])
            return {"ok": True, "tools": self._detector.detect_all_tools()}
        return {"ok": False, "tools": self._detector.detect_all_tools()}

    def clear_tool_exe(self, tool_key: str) -> dict[str, Any]:
        self._config.set_tool_override(tool_key, "")
        return {"ok": True, "tools": self._detector.detect_all_tools()}

    def set_default_threads(self, threads: int) -> dict[str, Any]:
        value = self._config.set_default_threads(threads)
        return {"ok": True, "default_threads": value}

    # --- Input / Output native dialogs ---
    def pick_input_files(
        self,
        console_id: str,
        conversion_id: str,
        output_dir: str = "",
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "queue": self._engine.get_queue()}
        conv = CONVERSIONS[conversion_id]
        if conv.get("input_mode") == "folder":
            return self.pick_input_folder(
                console_id, conversion_id, output_dir, options
            )

        exts = get_extensions_for(console_id, conversion_id)
        if exts:
            pattern = ";".join(f"*{e}" for e in exts)
            file_types = (
                f"{conv.get('file_type_label', 'Archivos')} ({pattern})",
                "Todos los archivos (*.*)",
            )
        else:
            file_types = ("Todos los archivos (*.*)",)

        initial_dir = self._config.get_last_input_dir()
        if not initial_dir or not Path(initial_dir).is_dir():
            initial_dir = str(PROJECT_ROOT)

        result = self._window.create_file_dialog(
            _dialog_open_const(),
            directory=initial_dir,
            allow_multiple=True,
            file_types=file_types,
        )
        if not result:
            return {"ok": False, "added": 0, "queue": self._engine.get_queue()}

        paths = list(result)
        self._config.set_last_input_dir(str(Path(paths[0]).parent))
        queue = self._engine.add_paths(
            paths=paths,
            console_id=console_id,
            conversion_id=conversion_id,
            output_dir=output_dir or None,
            options=options,
        )
        return {"ok": True, "added": len(paths), "queue": queue}

    def pick_input_folder(
        self,
        console_id: str,
        conversion_id: str,
        output_dir: str = "",
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "queue": self._engine.get_queue()}
        initial_dir = self._config.get_last_input_dir()
        if not initial_dir or not Path(initial_dir).is_dir():
            initial_dir = str(PROJECT_ROOT)

        result = self._window.create_file_dialog(
            _dialog_folder_const(),
            directory=initial_dir,
        )
        if not result or len(result) == 0:
            return {"ok": False, "added": 0, "queue": self._engine.get_queue()}

        folder = Path(result[0])
        self._config.set_last_input_dir(str(folder))
        found = scan_folder_for_conversion(folder, console_id, conversion_id)
        if not found:
            return {
                "ok": False,
                "added": 0,
                "error": "No se encontraron archivos compatibles en esa carpeta.",
                "queue": self._engine.get_queue(),
            }
        queue = self._engine.add_paths(
            paths=found,
            console_id=console_id,
            conversion_id=conversion_id,
            output_dir=output_dir or None,
            options=options,
        )
        return {"ok": True, "added": len(found), "queue": queue}

    def pick_output_folder(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "path": self._config.get_last_output_dir()}
        initial_dir = self._config.get_last_output_dir()
        if not initial_dir or not Path(initial_dir).is_dir():
            initial_dir = self._config.get_last_input_dir() or str(PROJECT_ROOT)
        result = self._window.create_file_dialog(
            _dialog_folder_const(),
            directory=initial_dir,
        )
        if not result or len(result) == 0:
            return {"ok": False, "path": self._config.get_last_output_dir()}
        path = result[0]
        self._config.set_last_output_dir(path)
        return {"ok": True, "path": path}

    def clear_output_folder(self) -> dict[str, Any]:
        self._config.set_last_output_dir("")
        return {"ok": True, "path": ""}

    # --- Queue management ---
    def remove_queue_item(self, item_id: str) -> list[dict[str, Any]]:
        return self._engine.remove_item(item_id)

    def clear_completed(self) -> list[dict[str, Any]]:
        return self._engine.clear_completed()

    def clear_queue(self) -> list[dict[str, Any]]:
        return self._engine.clear_queue()

    def clear_logs(self) -> dict[str, Any]:
        self._engine.clear_logs()
        return {"ok": True}

    def start_queue(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = payload or {}
        output_dir = str(data.get("output_dir") or "").strip() or None
        options = data.get("options") if isinstance(data.get("options"), dict) else {}
        delete_original = bool(data.get("delete_original", False))
        delete_confirmed = bool(data.get("delete_confirmed", False))
        return self._engine.start(
            output_dir=output_dir,
            options=options,
            options_conversion_id=str(data.get("conversion_id") or "").strip() or None,
            delete_original=delete_original,
            delete_confirmed=delete_confirmed,
        )

    def cancel_queue(self) -> dict[str, Any]:
        return self._engine.cancel()

    # --- OS helpers ---
    def open_output_folder(self, path_override: str = "") -> dict[str, Any]:
        candidates = [
            path_override,
            self._engine.get_last_output_dir(),
            self._config.get_last_output_dir(),
            self._config.get_last_input_dir(),
            str(PROJECT_ROOT),
        ]
        for raw in candidates:
            if raw and Path(raw).is_dir():
                try:
                    os.startfile(raw)  # type: ignore[attr-defined]
                    return {"ok": True, "path": raw}
                except OSError as exc:
                    return {"ok": False, "error": str(exc)}
        return {"ok": False, "error": "No hay carpeta de salida disponible."}

    def open_tools_folder(self) -> dict[str, Any]:
        TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(TOOLS_DIR))  # type: ignore[attr-defined]
            return {"ok": True, "path": str(TOOLS_DIR)}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def smoke_ready(self, ok: bool, info: str = "") -> dict[str, Any]:
        if self._on_smoke_ready is not None:
            threading.Thread(
                target=self._on_smoke_ready,
                args=(bool(ok), str(info)),
                daemon=True,
            ).start()
        return {"ok": True}
