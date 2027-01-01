"""Catálogo de consolas, conversiones y constructores exactos de comandos."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import default_threads

_CUE_FILE_RE = re.compile(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))', re.IGNORECASE)
_GDI_LINE_RE = re.compile(
    r'^\s*\d+\s+\d+\s+\d+\s+\d+\s+(?:"([^"]+)"|(\S+))\s+\d+\s*$'
)


@dataclass
class CommandSpec:
    args: list[str]
    output_paths: list[Path]
    output_mode: str = "file"  # file | multi_file | gdi | dir | extract_dir | verify
    cwd: str | None = None
    is_verify: bool = False
    same_path_overwrite: bool = False
    extract_dir: Path | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


CONVERSIONS: dict[str, dict[str, Any]] = {
    # --- CD-ROM (chdman) ---
    "cd_to_chd": {
        "id": "cd_to_chd",
        "label": "BIN/CUE, GDI o ISO → CHD",
        "from_label": "CUE / GDI / ISO",
        "to_label": "CHD",
        "tool": "chdman",
        "ideal_for": ["ps1", "saturn", "dreamcast", "segacd"],
        "default_note": "Formato estándar sin pérdidas con gran compresión y soporte nativo.",
        "notes_by_console": {
            "ps1": "Ideal para DuckStation, SwanStation y RetroArch (Beetle PSX).",
            "saturn": "Ideal para Beetle Saturn, Kronos y Yaba Sanshiro.",
            "dreamcast": "Ideal para Flycast y Redream (soporta GDI y CUE).",
            "segacd": "Ideal para Genesis Plus GX y Picodrive en RetroArch.",
        },
        "input_mode": "file",
        "input_extensions": [".cue", ".gdi", ".iso", ".toc"],
        "file_type_label": "Imágenes de CD (*.cue;*.gdi;*.iso;*.toc)",
        "output_ext": ".chd",
        "is_verify": False,
        "options_schema": [
            {
                "key": "codec",
                "type": "select",
                "label": "Codec (-c)",
                "default": "auto",
                "choices": [
                    {"value": "auto", "label": "Auto (por defecto chdman)"},
                    {"value": "zstd", "label": "zstd"},
                    {"value": "zstd,flac", "label": "zstd,flac (ideal con pistas de audio)"},
                ],
            },
            {
                "key": "force",
                "type": "checkbox",
                "label": "Sobrescribir si existe (-f)",
                "default": False,
            },
        ],
    },
    "chd_to_bincue": {
        "id": "chd_to_bincue",
        "label": "CHD → BIN/CUE",
        "from_label": "CHD",
        "to_label": "BIN/CUE",
        "tool": "chdman",
        "ideal_for": [],
        "default_note": "Útil para parches, grabadoras o emuladores antiguos sin soporte CHD.",
        "notes_by_console": {
            "ps1": "Restaura el dúo .cue/.bin idéntico para parches PPF o emuladores clásicos.",
            "saturn": "Restaura BIN/CUE para SSF o Mednafen antiguo.",
            "segacd": "Restaura BIN/CUE para Kega Fusion.",
        },
        "input_mode": "file",
        "input_extensions": [".chd"],
        "file_type_label": "Archivos CHD (*.chd)",
        "output_ext": ".cue",
        "is_verify": False,
        "options_schema": [
            {
                "key": "force",
                "type": "checkbox",
                "label": "Sobrescribir si existe (-f)",
                "default": False,
            },
        ],
    },
    "chd_to_gdi": {
        "id": "chd_to_gdi",
        "label": "CHD → GDI",
        "from_label": "CHD",
        "to_label": "GDI",
        "tool": "chdman",
        "ideal_for": [],
        "default_note": "Restaura imagen GDI con sus pistas (Dreamcast).",
        "notes_by_console": {
            "dreamcast": "Para GDEMU o herramientas que requieren GDI descomprimido.",
        },
        "input_mode": "file",
        "input_extensions": [".chd"],
        "file_type_label": "Archivos CHD (*.chd)",
        "output_ext": ".gdi",
        "is_verify": False,
        "options_schema": [
            {
                "key": "force",
                "type": "checkbox",
                "label": "Sobrescribir si existe (-f)",
                "default": False,
            },
        ],
    },
    "chd_verify": {
        "id": "chd_verify",
        "label": "Verificar CHD",
        "from_label": "CHD",
        "to_label": "Check",
        "tool": "chdman",
        "ideal_for": [],
        "default_note": "Comprueba integridad SHA1/checksums sin modificar el archivo.",
        "notes_by_console": {},
        "input_mode": "file",
        "input_extensions": [".chd"],
        "file_type_label": "Archivos CHD (*.chd)",
        "output_ext": "",
        "is_verify": True,
        "options_schema": [],
    },
    # --- DVD / UMD (chdman & maxcso) ---
    "dvd_to_chd": {
        "id": "dvd_to_chd",
        "label": "ISO → CHD",
        "from_label": "ISO",
        "to_label": "CHD",
        "tool": "chdman",
        "ideal_for": ["ps2", "psp"],
        "default_note": "Máxima compresión sin pérdidas con soporte nativo en emuladores modernos.",
        "notes_by_console": {
            "ps2": "Ideal para PCSX2, AetherSX2 y NetherSX2 (usa -hs 2048 por defecto).",
            "psp": "Ideal para PPSSPP y RetroArch (usa -hs 2048 por defecto).",
        },
        "input_mode": "file",
        "input_extensions": [".iso"],
        "file_type_label": "Imágenes ISO (*.iso)",
        "output_ext": ".chd",
        "is_verify": False,
        "options_schema": [
            {
                "key": "hs_2048",
                "type": "checkbox",
                "label": "Sector DVD/UMD (-hs 2048)",
                "default": True,
            },
            {
                "key": "codec",
                "type": "select",
                "label": "Codec (-c)",
                "default": "auto",
                "choices": [
                    {"value": "auto", "label": "Auto (por defecto chdman)"},
                    {"value": "zstd", "label": "zstd"},
                    {"value": "zlib", "label": "zlib"},
                    {"value": "lzma", "label": "lzma"},
                ],
            },
            {
                "key": "force",
                "type": "checkbox",
                "label": "Sobrescribir si existe (-f)",
                "default": False,
            },
        ],
    },
    "chd_to_dvd": {
        "id": "chd_to_dvd",
        "label": "CHD → ISO",
        "from_label": "CHD",
        "to_label": "ISO",
        "tool": "chdman",
        "ideal_for": [],
        "default_note": "Restaura ISO completa para hardware real, OPL o parches.",
        "notes_by_console": {
            "ps2": "Necesario para OPL en PS2 real o parches ISO.",
            "psp": "Necesario para PSP real o emuladores sin CHD.",
        },
        "input_mode": "file",
        "input_extensions": [".chd"],
        "file_type_label": "Archivos CHD (*.chd)",
        "output_ext": ".iso",
        "is_verify": False,
        "options_schema": [
            {
                "key": "force",
                "type": "checkbox",
                "label": "Sobrescribir si existe (-f)",
                "default": False,
            },
        ],
    },
    "iso_to_zso": {
        "id": "iso_to_zso",
        "label": "ISO → ZSO",
        "from_label": "ISO",
        "to_label": "ZSO",
        "tool": "maxcso",
        "ideal_for": [],
        "default_note": "Compresión LZ4 rápida, excelente para carga ágil en OPL/PPSSPP.",
        "notes_by_console": {
            "ps2": "Compatible con OPL moderno y PCSX2; lectura muy rápida.",
            "psp": "Compatible con PPSSPP y CFW modernos.",
        },
        "input_mode": "file",
        "input_extensions": [".iso"],
        "file_type_label": "Imágenes ISO (*.iso)",
        "output_ext": ".zso",
        "is_verify": False,
        "options_schema": [
            {
                "key": "threads",
                "type": "number",
                "label": "Hilos (--threads)",
                "min": 1,
                "max": 64,
                "default": default_threads(),
            },
        ],
    },
    "iso_to_cso": {
        "id": "iso_to_cso",
        "label": "ISO → CSO",
        "from_label": "ISO",
        "to_label": "CSO",
        "tool": "maxcso",
        "ideal_for": [],
        "default_note": "Formato clásico compatible con hardware real y emuladores antiguos.",
        "notes_by_console": {
            "psp": "Compatible con prácticamente toda PSP con CFW y PPSSPP.",
            "ps2": "Compatible con OPL antiguo y PCSX2.",
        },
        "input_mode": "file",
        "input_extensions": [".iso"],
        "file_type_label": "Imágenes ISO (*.iso)",
        "output_ext": ".cso",
        "is_verify": False,
        "options_schema": [
            {
                "key": "threads",
                "type": "number",
                "label": "Hilos (--threads)",
                "min": 1,
                "max": 64,
                "default": default_threads(),
            },
        ],
    },
    "cso_zso_to_iso": {
        "id": "cso_zso_to_iso",
        "label": "CSO / ZSO → ISO",
        "from_label": "CSO / ZSO",
        "to_label": "ISO",
        "tool": "maxcso",
        "ideal_for": [],
        "default_note": "Descomprime CSO o ZSO de vuelta a ISO estándar.",
        "notes_by_console": {},
        "input_mode": "file",
        "input_extensions": [".cso", ".zso"],
        "file_type_label": "Imágenes CSO/ZSO (*.cso;*.zso)",
        "output_ext": ".iso",
        "is_verify": False,
        "options_schema": [],
    },
    # --- GameCube / Wii (DolphinTool) ---
    "gcwii_to_rvz": {
        "id": "gcwii_to_rvz",
        "label": "ISO / GCM / WBFS → RVZ",
        "from_label": "ISO / GCM / WBFS",
        "to_label": "RVZ",
        "tool": "DolphinTool",
        "ideal_for": ["gc", "wii"],
        "default_note": "Formato oficial de Dolphin: sin pérdidas y reversible a ISO Redump.",
        "notes_by_console": {
            "gc": "Ideal para Dolphin y RetroArch Dolphin (zstd nivel 5 recomendado).",
            "wii": "Ideal para Dolphin (conserva datos necesarios para verificación).",
        },
        "input_mode": "file",
        "input_extensions": [".iso", ".gcm", ".wbfs"],
        "file_type_label": "Imágenes GC/Wii (*.iso;*.gcm;*.wbfs)",
        "output_ext": ".rvz",
        "is_verify": False,
        "options_schema": [
            {
                "key": "level",
                "type": "range",
                "label": "Nivel zstd (-l)",
                "min": 1,
                "max": 22,
                "default": 5,
            },
        ],
    },
    "rvz_to_iso": {
        "id": "rvz_to_iso",
        "label": "RVZ → ISO",
        "from_label": "RVZ",
        "to_label": "ISO",
        "tool": "DolphinTool",
        "ideal_for": [],
        "default_note": "Restaura ISO para consola real (Nintendont / USB Loader GX).",
        "notes_by_console": {
            "gc": "Ideal para usar con Nintendont o Swiss en GameCube/Wii.",
            "wii": "Ideal para USB Loader GX o convertir a WBFS.",
        },
        "input_mode": "file",
        "input_extensions": [".rvz"],
        "file_type_label": "Imágenes RVZ (*.rvz)",
        "output_ext": ".iso",
        "is_verify": False,
        "options_schema": [],
    },
    "rvz_verify": {
        "id": "rvz_verify",
        "label": "Verificar RVZ",
        "from_label": "RVZ",
        "to_label": "Check",
        "tool": "DolphinTool",
        "ideal_for": [],
        "default_note": "Verifica integridad interna de la imagen RVZ con DolphinTool.",
        "notes_by_console": {},
        "input_mode": "file",
        "input_extensions": [".rvz"],
        "file_type_label": "Imágenes RVZ (*.rvz)",
        "output_ext": "",
        "is_verify": True,
        "options_schema": [],
    },
    # --- Xbox Clásica (extract-xiso) ---
    "xbox_redump_to_xiso": {
        "id": "xbox_redump_to_xiso",
        "label": "Redump ISO → XISO",
        "from_label": "Redump ISO",
        "to_label": "XISO",
        "tool": "extract-xiso",
        "ideal_for": ["xbox"],
        "default_note": "Ideal para xemu: recorta el relleno del disco y optimiza la imagen.",
        "notes_by_console": {
            "xbox": "Compatible con xemu. Si eliges carpeta de salida distinta, conserva la original.",
        },
        "input_mode": "file",
        "input_extensions": [".iso"],
        "file_type_label": "Imágenes Xbox ISO (*.iso)",
        "output_ext": ".iso",
        "is_verify": False,
        "options_schema": [
            {
                "key": "skip_sysupdate",
                "type": "checkbox",
                "label": "Omitir $SystemUpdate (-s)",
                "default": True,
            },
            {
                "key": "delete_old",
                "type": "checkbox",
                "label": "Eliminar .old/.iso previo (-D)",
                "default": False,
                "dangerous": True,
            },
        ],
    },
    "xbox_iso_to_folder": {
        "id": "xbox_iso_to_folder",
        "label": "ISO / XISO → Carpeta",
        "from_label": "ISO / XISO",
        "to_label": "Carpeta",
        "tool": "extract-xiso",
        "ideal_for": [],
        "default_note": "Extrae archivos del juego (útil para FTP a Xbox real o parches).",
        "notes_by_console": {
            "xbox": "Crea una subcarpeta con el nombre del juego y extrae default.xbe y assets.",
        },
        "input_mode": "file",
        "input_extensions": [".iso", ".xiso"],
        "file_type_label": "Imágenes Xbox (*.iso;*.xiso)",
        "output_ext": "",
        "is_verify": False,
        "options_schema": [
            {
                "key": "skip_sysupdate",
                "type": "checkbox",
                "label": "Omitir $SystemUpdate (-s)",
                "default": True,
            },
        ],
    },
    "xbox_folder_to_xiso": {
        "id": "xbox_folder_to_xiso",
        "label": "Carpeta → XISO",
        "from_label": "Carpeta",
        "to_label": "XISO",
        "tool": "extract-xiso",
        "ideal_for": [],
        "default_note": "Empaqueta una carpeta extraída en una imagen XISO lista para xemu.",
        "notes_by_console": {
            "xbox": "Selecciona la carpeta raíz del juego (donde está default.xbe).",
        },
        "input_mode": "folder",
        "input_extensions": [],
        "file_type_label": "Carpeta de juego Xbox",
        "output_ext": ".iso",
        "is_verify": False,
        "options_schema": [],
    },
    # --- Cartuchos (7z) ---
    "cart_to_zip": {
        "id": "cart_to_zip",
        "label": "ROM → ZIP",
        "from_label": "ROM",
        "to_label": "ZIP",
        "tool": "7z",
        "ideal_for": ["snes", "n64", "gba", "nds", "megadrive"],
        "default_note": "Máxima compatibilidad: casi todos los emuladores abren ZIP al instante.",
        "notes_by_console": {
            "snes": "Compatible con bsnes, Snes9x, Mesen y RetroArch.",
            "n64": "Compatible con Mupen64Plus, RMG y RetroArch (Ares).",
            "gba": "Compatible con mGBA, VisualBoyAdvance-M y RetroArch.",
            "nds": "Compatible con melonDS, DeSmuME y RetroArch.",
            "megadrive": "Compatible con Genesis Plus GX, BlastEm y Kega Fusion.",
        },
        "input_mode": "file",
        "input_extensions": [],  # se completa por consola
        "file_type_label": "ROMs de cartucho",
        "output_ext": ".zip",
        "is_verify": False,
        "options_schema": [
            {
                "key": "level",
                "type": "range",
                "label": "Nivel (-mx)",
                "min": 1,
                "max": 9,
                "default": 5,
            },
        ],
    },
    "cart_to_7z": {
        "id": "cart_to_7z",
        "label": "ROM → 7z",
        "from_label": "ROM",
        "to_label": "7z",
        "tool": "7z",
        "ideal_for": [],
        "default_note": "Menor peso que ZIP; ideal para archivo o RetroArch (carga algo más lenta).",
        "notes_by_console": {
            "nds": "Ahorra mucho espacio en ROMs grandes de Nintendo DS.",
        },
        "input_mode": "file",
        "input_extensions": [],
        "file_type_label": "ROMs de cartucho",
        "output_ext": ".7z",
        "is_verify": False,
        "options_schema": [
            {
                "key": "level",
                "type": "range",
                "label": "Nivel (-mx)",
                "min": 1,
                "max": 9,
                "default": 7,
            },
        ],
    },
    "cart_extract": {
        "id": "cart_extract",
        "label": "ZIP / 7z → Extraer",
        "from_label": "ZIP / 7z",
        "to_label": "ROM",
        "tool": "7z",
        "ideal_for": [],
        "default_note": "Extrae la ROM sin comprimir (útil para flashcarts o parches IPS/BPS).",
        "notes_by_console": {},
        "input_mode": "file",
        "input_extensions": [".zip", ".7z"],
        "file_type_label": "Archivos comprimidos (*.zip;*.7z)",
        "output_ext": "",
        "is_verify": False,
        "options_schema": [],
    },
}


CONSOLES: list[dict[str, Any]] = [
    # Discos
    {
        "id": "ps1",
        "name": "PlayStation 1",
        "short_name": "PS1",
        "category": "disc",
        "accent": "#38bdf8",
        "accent_rgb": "56, 189, 248",
        "subtitle": "CD-ROM · chdman",
        "icon": "disc-3",
        "conversions": ["cd_to_chd", "chd_to_bincue", "chd_verify"],
        "rom_extensions": [".cue", ".gdi", ".iso", ".toc", ".chd"],
    },
    {
        "id": "saturn",
        "name": "Sega Saturn",
        "short_name": "Saturn",
        "category": "disc",
        "accent": "#60a5fa",
        "accent_rgb": "96, 165, 250",
        "subtitle": "CD-ROM · chdman",
        "icon": "disc-3",
        "conversions": ["cd_to_chd", "chd_to_bincue", "chd_verify"],
        "rom_extensions": [".cue", ".gdi", ".iso", ".toc", ".chd"],
    },
    {
        "id": "dreamcast",
        "name": "Dreamcast",
        "short_name": "DC",
        "category": "disc",
        "accent": "#fb923c",
        "accent_rgb": "251, 146, 60",
        "subtitle": "GD-ROM / CD · chdman",
        "icon": "disc-3",
        "conversions": ["cd_to_chd", "chd_to_gdi", "chd_to_bincue", "chd_verify"],
        "rom_extensions": [".gdi", ".cue", ".iso", ".chd"],
    },
    {
        "id": "segacd",
        "name": "Sega CD / Mega CD",
        "short_name": "Sega CD",
        "category": "disc",
        "accent": "#f43f5e",
        "accent_rgb": "244, 63, 94",
        "subtitle": "CD-ROM · chdman",
        "icon": "disc-3",
        "conversions": ["cd_to_chd", "chd_to_bincue", "chd_verify"],
        "rom_extensions": [".cue", ".iso", ".toc", ".chd"],
    },
    {
        "id": "ps2",
        "name": "PlayStation 2",
        "short_name": "PS2",
        "category": "disc",
        "accent": "#3b82f6",
        "accent_rgb": "59, 130, 246",
        "subtitle": "DVD / CD · chdman, maxcso",
        "icon": "disc",
        "conversions": [
            "dvd_to_chd",
            "chd_to_dvd",
            "iso_to_zso",
            "iso_to_cso",
            "cso_zso_to_iso",
            "cd_to_chd",
            "chd_verify",
        ],
        "rom_extensions": [".iso", ".chd", ".cso", ".zso", ".cue"],
    },
    {
        "id": "psp",
        "name": "PlayStation Portable",
        "short_name": "PSP",
        "category": "disc",
        "accent": "#22d3ee",
        "accent_rgb": "34, 211, 238",
        "subtitle": "UMD · chdman, maxcso",
        "icon": "gamepad-2",
        "conversions": [
            "dvd_to_chd",
            "chd_to_dvd",
            "iso_to_cso",
            "iso_to_zso",
            "cso_zso_to_iso",
            "chd_verify",
        ],
        "rom_extensions": [".iso", ".chd", ".cso", ".zso"],
    },
    {
        "id": "gc",
        "name": "GameCube",
        "short_name": "GC",
        "category": "disc",
        "accent": "#818cf8",
        "accent_rgb": "129, 140, 248",
        "subtitle": "MiniDVD · DolphinTool",
        "icon": "box",
        "conversions": ["gcwii_to_rvz", "rvz_to_iso", "rvz_verify"],
        "rom_extensions": [".iso", ".gcm", ".wbfs", ".rvz"],
    },
    {
        "id": "wii",
        "name": "Nintendo Wii",
        "short_name": "Wii",
        "category": "disc",
        "accent": "#7dd3fc",
        "accent_rgb": "125, 211, 252",
        "subtitle": "DVD / WBFS · DolphinTool",
        "icon": "disc",
        "conversions": ["gcwii_to_rvz", "rvz_to_iso", "rvz_verify"],
        "rom_extensions": [".iso", ".wbfs", ".gcm", ".rvz"],
    },
    {
        "id": "xbox",
        "name": "Xbox Clásica",
        "short_name": "Xbox",
        "category": "disc",
        "accent": "#22c55e",
        "accent_rgb": "34, 197, 94",
        "subtitle": "XISO · extract-xiso",
        "icon": "hard-drive",
        "conversions": [
            "xbox_redump_to_xiso",
            "xbox_iso_to_folder",
            "xbox_folder_to_xiso",
        ],
        "rom_extensions": [".iso", ".xiso"],
    },
    # Cartuchos
    {
        "id": "snes",
        "name": "SNES",
        "short_name": "SNES",
        "category": "cart",
        "accent": "#a855f7",
        "accent_rgb": "168, 85, 247",
        "subtitle": "Cartucho · 7-Zip",
        "icon": "cpu",
        "conversions": ["cart_to_zip", "cart_to_7z", "cart_extract"],
        "rom_extensions": [".sfc", ".smc", ".swc", ".fig"],
    },
    {
        "id": "n64",
        "name": "Nintendo 64",
        "short_name": "N64",
        "category": "cart",
        "accent": "#ef4444",
        "accent_rgb": "239, 68, 68",
        "subtitle": "Cartucho · 7-Zip",
        "icon": "cpu",
        "conversions": ["cart_to_zip", "cart_to_7z", "cart_extract"],
        "rom_extensions": [".z64", ".n64", ".v64"],
    },
    {
        "id": "gba",
        "name": "Game Boy Advance",
        "short_name": "GBA",
        "category": "cart",
        "accent": "#6366f1",
        "accent_rgb": "99, 102, 241",
        "subtitle": "Cartucho · 7-Zip",
        "icon": "gamepad-2",
        "conversions": ["cart_to_zip", "cart_to_7z", "cart_extract"],
        "rom_extensions": [".gba"],
    },
    {
        "id": "nds",
        "name": "Nintendo DS",
        "short_name": "NDS",
        "category": "cart",
        "accent": "#ec4899",
        "accent_rgb": "236, 72, 153",
        "subtitle": "Cartucho · 7-Zip",
        "icon": "layers",
        "conversions": ["cart_to_zip", "cart_to_7z", "cart_extract"],
        "rom_extensions": [".nds", ".dsi"],
    },
    {
        "id": "megadrive",
        "name": "Mega Drive / Genesis",
        "short_name": "MD",
        "category": "cart",
        "accent": "#f59e0b",
        "accent_rgb": "245, 158, 11",
        "subtitle": "Cartucho · 7-Zip",
        "icon": "cpu",
        "conversions": ["cart_to_zip", "cart_to_7z", "cart_extract"],
        "rom_extensions": [".md", ".gen", ".bin", ".smd"],
    },
]

CONSOLES_BY_ID: dict[str, dict[str, Any]] = {c["id"]: c for c in CONSOLES}


def get_extensions_for(console_id: str, conversion_id: str) -> list[str]:
    conv = CONVERSIONS[conversion_id]
    exts = list(conv.get("input_extensions", []))
    if exts:
        return exts
    if conv.get("input_mode") == "folder":
        return []
    console = CONSOLES_BY_ID.get(console_id)
    if console:
        return list(console.get("rom_extensions", []))
    return []


def get_catalog_payload() -> dict[str, Any]:
    return {
        "consoles": CONSOLES,
        "conversions": CONVERSIONS,
    }


def _clamp_int(val: Any, minimum: int, maximum: int, fallback: int) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        return fallback
    return max(minimum, min(maximum, num))


def parse_cue_tracks(cue_path: Path) -> list[Path]:
    tracks: list[Path] = []
    seen: set[str] = set()
    try:
        text = cue_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return tracks
    for line in text.splitlines():
        match = _CUE_FILE_RE.match(line)
        if not match:
            continue
        name = (match.group(1) or match.group(2) or "").strip()
        if not name:
            continue
        candidate = (cue_path.parent / name).resolve()
        key = str(candidate).lower()
        if key not in seen and candidate.is_file():
            seen.add(key)
            tracks.append(candidate)
    return tracks


def parse_gdi_tracks(gdi_path: Path) -> list[Path]:
    tracks: list[Path] = []
    seen: set[str] = set()
    try:
        text = gdi_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return tracks
    for line in text.splitlines():
        match = _GDI_LINE_RE.match(line)
        if not match:
            continue
        name = (match.group(1) or match.group(2) or "").strip()
        if not name:
            continue
        candidate = (gdi_path.parent / name).resolve()
        key = str(candidate).lower()
        if key not in seen and candidate.is_file():
            seen.add(key)
            tracks.append(candidate)
    return tracks


def dir_size_bytes(directory: Path) -> int:
    total = 0
    if not directory.is_dir():
        return 0
    for root, _dirs, files in os.walk(directory):
        for fname in files:
            fpath = Path(root) / fname
            try:
                total += fpath.stat().st_size
            except OSError:
                pass
    return total


def calculate_input_size(input_path: Path) -> tuple[int, list[Path]]:
    """Calcula el tamaño real de entrada y lista los archivos asociados."""
    path = Path(input_path)
    if path.is_dir():
        return dir_size_bytes(path), [path]
    if not path.is_file():
        return 0, []

    suffix = path.suffix.lower()
    related: list[Path] = [path]
    if suffix == ".cue":
        related.extend(parse_cue_tracks(path))
    elif suffix == ".gdi":
        related.extend(parse_gdi_tracks(path))

    total = 0
    seen: set[str] = set()
    unique_related: list[Path] = []
    for item in related:
        key = str(item.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        unique_related.append(item)
        try:
            total += item.stat().st_size
        except OSError:
            pass
    return total, unique_related


def scan_folder_for_conversion(
    folder: Path, console_id: str, conversion_id: str
) -> list[Path]:
    """Escanea una carpeta buscando archivos válidos para la conversión."""
    conv = CONVERSIONS[conversion_id]
    if conv.get("input_mode") == "folder":
        return [folder] if folder.is_dir() else []

    exts = {e.lower() for e in get_extensions_for(console_id, conversion_id)}
    if not folder.is_dir():
        return []

    found_files: list[Path] = []
    for entry in sorted(folder.rglob("*")):
        if not entry.is_file():
            continue
        if entry.suffix.lower() in exts:
            found_files.append(entry)

    # Para cd_to_chd no añadir pistas .bin huérfanas que ya están en un .cue
    if conversion_id == "cd_to_chd":
        referenced_tracks: set[str] = set()
        for f in found_files:
            if f.suffix.lower() == ".cue":
                for t in parse_cue_tracks(f):
                    referenced_tracks.add(str(t.resolve()).lower())
            elif f.suffix.lower() == ".gdi":
                for t in parse_gdi_tracks(f):
                    referenced_tracks.add(str(t.resolve()).lower())
        found_files = [
            f
            for f in found_files
            if str(f.resolve()).lower() not in referenced_tracks
        ]

    return found_files


def build_command(
    conversion_id: str,
    tool_path: str,
    input_path: Path,
    output_dir: Path | None = None,
    options: dict[str, Any] | None = None,
) -> CommandSpec:
    """Construye la lista exacta de argumentos para subprocess.Popen (sin shell=True)."""
    if conversion_id not in CONVERSIONS:
        raise ValueError(f"Conversión no soportada: {conversion_id}")

    opts = options or {}
    in_path = Path(input_path)
    out_dir = Path(output_dir) if output_dir else (
        in_path.parent if in_path.is_file() or in_path.suffix else in_path.parent
    )
    in_str = str(in_path)
    stem = in_path.stem if in_path.suffix else in_path.name
    force = bool(opts.get("force", False))

    # --- CD-ROM (chdman) ---
    if conversion_id == "cd_to_chd":
        out_chd = out_dir / f"{stem}.chd"
        args = [tool_path, "createcd"]
        codec = str(opts.get("codec", "auto") or "auto")
        if codec in ("zstd", "zstd,flac"):
            args.extend(["-c", codec])
        if force:
            args.append("-f")
        args.extend(["-i", in_str, "-o", str(out_chd)])
        return CommandSpec(args=args, output_paths=[out_chd], output_mode="file")

    if conversion_id == "chd_to_bincue":
        out_cue = out_dir / f"{stem}.cue"
        out_bin = out_dir / f"{stem}.bin"
        args = [tool_path, "extractcd"]
        if force:
            args.append("-f")
        args.extend(["-i", in_str, "-o", str(out_cue), "-ob", str(out_bin)])
        return CommandSpec(
            args=args,
            output_paths=[out_cue, out_bin],
            output_mode="multi_file",
        )

    if conversion_id == "chd_to_gdi":
        out_gdi = out_dir / f"{stem}.gdi"
        args = [tool_path, "extractcd"]
        if force:
            args.append("-f")
        args.extend(["-i", in_str, "-o", str(out_gdi)])
        return CommandSpec(args=args, output_paths=[out_gdi], output_mode="gdi")

    if conversion_id == "chd_verify":
        args = [tool_path, "verify", "-i", in_str]
        return CommandSpec(
            args=args, output_paths=[], output_mode="verify", is_verify=True
        )

    # --- DVD / UMD (chdman & maxcso) ---
    if conversion_id == "dvd_to_chd":
        out_chd = out_dir / f"{stem}.chd"
        args = [tool_path, "createdvd"]
        if bool(opts.get("hs_2048", True)):
            args.extend(["-hs", "2048"])
        codec = str(opts.get("codec", "auto") or "auto")
        if codec in ("zstd", "zlib", "lzma"):
            args.extend(["-c", codec])
        if force:
            args.append("-f")
        args.extend(["-i", in_str, "-o", str(out_chd)])
        return CommandSpec(args=args, output_paths=[out_chd], output_mode="file")

    if conversion_id == "chd_to_dvd":
        out_iso = out_dir / f"{stem}.iso"
        args = [tool_path, "extractdvd"]
        if force:
            args.append("-f")
        args.extend(["-i", in_str, "-o", str(out_iso)])
        return CommandSpec(args=args, output_paths=[out_iso], output_mode="file")

    if conversion_id == "iso_to_zso":
        out_zso = out_dir / f"{stem}.zso"
        threads = _clamp_int(opts.get("threads"), 1, 64, default_threads())
        args = [
            tool_path,
            f"--threads={threads}",
            "--block=2048",
            "--format=zso",
            in_str,
            "-o",
            str(out_zso),
        ]
        return CommandSpec(args=args, output_paths=[out_zso], output_mode="file")

    if conversion_id == "iso_to_cso":
        out_cso = out_dir / f"{stem}.cso"
        threads = _clamp_int(opts.get("threads"), 1, 64, default_threads())
        args = [
            tool_path,
            f"--threads={threads}",
            "--format=cso1",
            in_str,
            "-o",
            str(out_cso),
        ]
        return CommandSpec(args=args, output_paths=[out_cso], output_mode="file")

    if conversion_id == "cso_zso_to_iso":
        out_iso = out_dir / f"{stem}.iso"
        args = [tool_path, "--decompress", in_str, "-o", str(out_iso)]
        return CommandSpec(args=args, output_paths=[out_iso], output_mode="file")

    # --- GameCube / Wii (DolphinTool) ---
    if conversion_id == "gcwii_to_rvz":
        out_rvz = out_dir / f"{stem}.rvz"
        level = _clamp_int(opts.get("level"), 1, 22, 5)
        args = [
            tool_path,
            "convert",
            "-f",
            "rvz",
            "-c",
            "zstd",
            "-l",
            str(level),
            "-i",
            in_str,
            "-o",
            str(out_rvz),
        ]
        return CommandSpec(args=args, output_paths=[out_rvz], output_mode="file")

    if conversion_id == "rvz_to_iso":
        out_iso = out_dir / f"{stem}.iso"
        args = [
            tool_path,
            "convert",
            "-f",
            "iso",
            "-i",
            in_str,
            "-o",
            str(out_iso),
        ]
        return CommandSpec(args=args, output_paths=[out_iso], output_mode="file")

    if conversion_id == "rvz_verify":
        args = [tool_path, "verify", "-i", in_str]
        return CommandSpec(
            args=args, output_paths=[], output_mode="verify", is_verify=True
        )

    # --- Xbox Clásica (extract-xiso) ---
    if conversion_id == "xbox_redump_to_xiso":
        skip_sys = bool(opts.get("skip_sysupdate", False))
        # -D solo permitido si el usuario lo activó explícitamente y confirmó
        delete_old = bool(opts.get("delete_old", False)) and bool(
            opts.get("delete_old_confirmed", False)
        )
        same_dir = out_dir.resolve() == in_path.parent.resolve()
        args = [tool_path, "-r"]
        if skip_sys:
            args.append("-s")
        if delete_old:
            args.append("-D")
        if same_dir:
            args.append(in_str)
            return CommandSpec(
                args=args,
                output_paths=[in_path],
                output_mode="file",
                cwd=str(in_path.parent),
                same_path_overwrite=True,
            )
        out_iso = out_dir / in_path.name
        args.extend(["-d", str(out_dir), in_str])
        return CommandSpec(
            args=args,
            output_paths=[out_iso],
            output_mode="file",
            same_path_overwrite=False,
        )

    if conversion_id == "xbox_iso_to_folder":
        skip_sys = bool(opts.get("skip_sysupdate", False))
        target_folder = out_dir / stem
        args = [tool_path, "-x"]
        if skip_sys:
            args.append("-s")
        args.extend([in_str, "-d", str(target_folder)])
        return CommandSpec(
            args=args, output_paths=[target_folder], output_mode="dir"
        )

    if conversion_id == "xbox_folder_to_xiso":
        folder_name = in_path.name
        out_iso = out_dir / f"{folder_name}.iso"
        args = [tool_path, "-c", in_str, str(out_iso)]
        return CommandSpec(args=args, output_paths=[out_iso], output_mode="file")

    # --- Cartuchos (7z) ---
    if conversion_id == "cart_to_zip":
        out_zip = out_dir / f"{stem}.zip"
        level = _clamp_int(opts.get("level"), 1, 9, 5)
        args = [tool_path, "a", "-tzip", f"-mx={level}", str(out_zip), in_str]
        return CommandSpec(args=args, output_paths=[out_zip], output_mode="file")

    if conversion_id == "cart_to_7z":
        out_7z = out_dir / f"{stem}.7z"
        level = _clamp_int(opts.get("level"), 1, 9, 7)
        args = [tool_path, "a", "-t7z", f"-mx={level}", str(out_7z), in_str]
        return CommandSpec(args=args, output_paths=[out_7z], output_mode="file")

    if conversion_id == "cart_extract":
        args = [tool_path, "x", in_str, f"-o{out_dir}", "-y"]
        return CommandSpec(
            args=args,
            output_paths=[out_dir],
            output_mode="extract_dir",
            extract_dir=out_dir,
        )

    raise ValueError(f"Conversión no implementada: {conversion_id}")
