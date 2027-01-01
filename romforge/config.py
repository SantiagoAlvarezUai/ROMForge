"""Configuración persistente y detección de herramientas CLI locales."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


def is_frozen() -> bool:
    """Devuelve True cuando ROMForge corre empaquetado con PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> Path:
    """Directorio base persistente (junto al .exe o raíz del repo)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_dir() -> Path:
    """Directorio de recursos embebidos (sys._MEIPASS cuando está empaquetado)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", get_app_dir())).resolve()
    return get_app_dir()


APP_DIR = get_app_dir()
RESOURCE_DIR = get_resource_dir()
PROJECT_ROOT = APP_DIR
UI_DIR = RESOURCE_DIR / "ui"
TOOLS_DIR = APP_DIR / "tools"
CONFIG_FILE = APP_DIR / "romforge_config.json"


TOOL_SPECS: dict[str, dict[str, str]] = {
    "chdman": {
        "key": "chdman",
        "exe": "chdman.exe",
        "label": "chdman",
        "desc": "CD/DVD a CHD (PS1, Saturn, Dreamcast, Sega CD, PS2, PSP)",
        "official_url": "https://github.com/mamedev/mame/releases/latest",
        "install_note": "Descarga el paquete oficial de MAME (~95 MB) y extrae únicamente chdman.exe.",
    },
    "DolphinTool": {
        "key": "DolphinTool",
        "exe": "DolphinTool.exe",
        "label": "DolphinTool",
        "desc": "ISO/WBFS a RVZ y verificación (GameCube, Wii)",
        "official_url": "https://dolphin-emu.org/download/",
        "install_note": "Primero busca una instalación local de Dolphin; si falta, descarga la versión oficial x64.",
    },
    "maxcso": {
        "key": "maxcso",
        "exe": "maxcso.exe",
        "label": "maxcso",
        "desc": "ISO a ZSO/CSO y descompresión (PS2, PSP)",
        "official_url": "https://github.com/unknownbrackets/maxcso/releases/latest",
        "install_note": "Descarga la versión oficial Windows x64 desde GitHub Releases.",
    },
    "extract-xiso": {
        "key": "extract-xiso",
        "exe": "extract-xiso.exe",
        "label": "extract-xiso",
        "desc": "Redump ISO, extracción y creación de XISO (Xbox Clásica)",
        "official_url": "https://github.com/XboxDev/extract-xiso/releases/latest",
        "install_note": "Descarga liviana directa desde GitHub Releases (XboxDev).",
    },
    "7z": {
        "key": "7z",
        "exe": "7z.exe",
        "label": "7-Zip",
        "desc": "Compresión ZIP/7z y extracción (Cartuchos)",
        "official_url": "https://www.7-zip.org/download.html",
        "install_note": "Detecta 7-Zip del sistema o instala la versión standalone oficial (7za.exe).",
    },
}


def _build_system_fallbacks() -> dict[str, list[Path]]:
    fallbacks: dict[str, list[Path]] = {
        "7z": [
            Path(r"C:\Program Files\7-Zip\7z.exe"),
            Path(r"C:\Program Files (x86)\7-Zip\7z.exe"),
        ]
    }
    dolphin_dirs: list[Path] = []
    for env_var, subdirs in (
        ("ProgramFiles", ("Dolphin-x64", "Dolphin", "Dolphin Emulator")),
        ("ProgramFiles(x86)", ("Dolphin-x64", "Dolphin")),
        ("LOCALAPPDATA", ("Dolphin-x64", "Dolphin", "Programs\\Dolphin-x64")),
        ("USERPROFILE", ("Desktop\\Dolphin-x64", "Downloads\\Dolphin-x64")),
    ):
        base = os.environ.get(env_var)
        if base:
            for sub in subdirs:
                dolphin_dirs.append(Path(base) / sub / "DolphinTool.exe")
    for drive in ("C:", "D:"):
        for folder in ("Dolphin", "Dolphin-x64"):
            dolphin_dirs.append(Path(f"{drive}\\{folder}\\DolphinTool.exe"))
    fallbacks["DolphinTool"] = dolphin_dirs
    return fallbacks


_SYSTEM_FALLBACKS = _build_system_fallbacks()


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
        entries = list(tools_dir.iterdir())
    except OSError:
        return None

    # Primero buscar directamente en /tools/<exe>
    for entry in entries:
        if entry.is_file() and entry.name.lower() == target_lower:
            return entry.resolve()

    # Luego buscar en subcarpetas de 1 nivel (ej. /tools/Dolphin/DolphinTool.exe)
    for entry in entries:
        if not entry.is_dir():
            continue
        try:
            for child in entry.iterdir():
                if child.is_file() and child.name.lower() == target_lower:
                    return child.resolve()
        except OSError:
            continue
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

        # 2. Carpeta local /tools/ (incluye subcarpetas de 1 nivel)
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

        # 4. Rutas estándar del sistema (7z y DolphinTool)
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
            "official_url": spec.get("official_url", ""),
            "install_note": spec.get("install_note", ""),
            "found": found,
            "path": resolved_path,
            "source": source,
            "manual_path": manual_path,
        }

    def detect_all_tools(self) -> dict[str, dict[str, Any]]:
        return {key: self.detect_tool(key) for key in TOOL_SPECS}
