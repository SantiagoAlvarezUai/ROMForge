"""Configuración persistente y detección de herramientas CLI locales."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = PROJECT_ROOT / "tools"
CONFIG_FILE = PROJECT_ROOT / "romforge_config.json"

TOOL_SPECS: dict[str, dict[str, str]] = {
    "chdman": {
        "key": "chdman",
        "exe": "chdman.exe",
        "label": "chdman",
        "desc": "CD/DVD a CHD (PS1, Saturn, Dreamcast, Sega CD, PS2, PSP)",
    },
    "DolphinTool": {
        "key": "DolphinTool",
        "exe": "DolphinTool.exe",
        "label": "DolphinTool",
        "desc": "ISO/WBFS a RVZ y verificación (GameCube, Wii)",
    },
    "maxcso": {
        "key": "maxcso",
        "exe": "maxcso.exe",
        "label": "maxcso",
        "desc": "ISO a ZSO/CSO y descompresión (PS2, PSP)",
    },
    "extract-xiso": {
        "key": "extract-xiso",
        "exe": "extract-xiso.exe",
        "label": "extract-xiso",
        "desc": "Redump ISO, extracción y creación de XISO (Xbox Clásica)",
    },
    "7z": {
        "key": "7z",
        "exe": "7z.exe",
        "label": "7-Zip",
        "desc": "Compresión ZIP/7z y extracción (Cartuchos)",
    },
}

_SYSTEM_FALLBACKS: dict[str, list[Path]] = {
    "7z": [
        Path(r"C:\Program Files\7-Zip\7z.exe"),
        Path(r"C:\Program Files (x86)\7-Zip\7z.exe"),
    ]
}


def default_threads() -> int:
    return max(1, os.cpu_count() or 4)


class ConfigManager:
    """Lee y guarda romforge_config.json de forma segura."""

    def __init__(self, config_path: Path = CONFIG_FILE) -> None:
        self.config_path = Path(config_path)
        self._data: dict[str, Any] = self._load()

    def _default_config(self) -> dict[str, Any]:
        return {
            "tool_paths": {},
            "default_threads": default_threads(),
            "last_input_dir": "",
            "last_output_dir": "",
        }

    def _load(self) -> dict[str, Any]:
        data = self._default_config()
        if self.config_path.is_file():
            try:
                loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    if isinstance(loaded.get("tool_paths"), dict):
                        data["tool_paths"] = {
                            str(k): str(v)
                            for k, v in loaded["tool_paths"].items()
                            if v
                        }
                    if isinstance(loaded.get("default_threads"), int):
                        data["default_threads"] = max(
                            1, min(128, loaded["default_threads"])
                        )
                    if isinstance(loaded.get("last_input_dir"), str):
                        data["last_input_dir"] = loaded["last_input_dir"]
                    if isinstance(loaded.get("last_output_dir"), str):
                        data["last_output_dir"] = loaded["last_output_dir"]
            except (OSError, json.JSONDecodeError):
                pass
        return data

    def save(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.config_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp.replace(self.config_path)

    @property
    def data(self) -> dict[str, Any]:
        return dict(self._data)

    def get_tool_override(self, tool_key: str) -> str:
        return str(self._data.get("tool_paths", {}).get(tool_key, "") or "")

    def set_tool_override(self, tool_key: str, path: str) -> None:
        tool_paths = self._data.setdefault("tool_paths", {})
        if path:
            tool_paths[tool_key] = path
        else:
            tool_paths.pop(tool_key, None)
        self.save()

    def get_default_threads(self) -> int:
        return int(self._data.get("default_threads", default_threads()))

    def set_default_threads(self, threads: int) -> int:
        value = max(1, min(128, int(threads)))
        self._data["default_threads"] = value
        self.save()
        return value

    def get_last_input_dir(self) -> str:
        return str(self._data.get("last_input_dir", "") or "")

    def set_last_input_dir(self, path: str) -> None:
        self._data["last_input_dir"] = path or ""
        self.save()

    def get_last_output_dir(self) -> str:
        return str(self._data.get("last_output_dir", "") or "")

    def set_last_output_dir(self, path: str) -> None:
        self._data["last_output_dir"] = path or ""
        self.save()


def _find_in_tools_dir(exe_name: str, tools_dir: Path) -> Path | None:
    if not tools_dir.is_dir():
        return None
    target_lower = exe_name.lower()
    try:
        for entry in tools_dir.iterdir():
            if entry.is_file() and entry.name.lower() == target_lower:
                return entry.resolve()
    except OSError:
        return None
    return None


class ToolDetector:
    """Detecta ejecutables en orden: manual -> /tools/ -> PATH -> sistema."""

    def __init__(
        self,
        config: ConfigManager,
        tools_dir: Path = TOOLS_DIR,
    ) -> None:
        self.config = config
        self.tools_dir = Path(tools_dir)

    def detect_tool(self, tool_key: str) -> dict[str, Any]:
        spec = TOOL_SPECS[tool_key]
        exe_name = spec["exe"]
        manual_path = self.config.get_tool_override(tool_key)

        found = False
        resolved_path: str | None = None
        source = "missing"

        # 1. Ruta manual configurada
        if manual_path and os.path.isfile(manual_path):
            found = True
            resolved_path = str(Path(manual_path).resolve())
            source = "manual"

        # 2. Carpeta local /tools/
        if not found:
            local_match = _find_in_tools_dir(exe_name, self.tools_dir)
            if local_match is not None:
                found = True
                resolved_path = str(local_match)
                source = "tools"

        # 3. Variable de entorno PATH
        if not found:
            which_match = shutil.which(tool_key) or shutil.which(exe_name)
            if which_match:
                found = True
                resolved_path = which_match
                source = "path"

        # 4. Rutas estándar del sistema (solo 7z)
        if not found:
            for candidate in _SYSTEM_FALLBACKS.get(tool_key, []):
                if candidate.is_file():
                    found = True
                    resolved_path = str(candidate)
                    source = "system"
                    break

        return {
            "key": tool_key,
            "exe": exe_name,
            "label": spec["label"],
            "desc": spec["desc"],
            "found": found,
            "path": resolved_path,
            "source": source,
            "manual_path": manual_path,
        }

    def detect_all_tools(self) -> dict[str, dict[str, Any]]:
        return {key: self.detect_tool(key) for key in TOOL_SPECS}
