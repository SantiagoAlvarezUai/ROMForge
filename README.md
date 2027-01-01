# ROMForge

App de escritorio oscura y rápida para Windows que convierte tus ROMs e ISOs ejecutando las herramientas CLI locales (`chdman`, `DolphinTool`, `maxcso`, `extract-xiso`, `7z`).

## Inicio rápido

1. Haz doble clic en **`Iniciar-ROMForge.bat`**.
   - Crea automáticamente `.venv` e instala `pywebview` si aún no existe.
2. Copia tus ejecutables en la carpeta **`/tools/`** (o déjalos en el `PATH` del sistema).
3. Si alguna herramienta está en otro disco/carpeta, haz clic en **Configuración** dentro de la app y selecciónala manualmente.

## Dónde descargar cada herramienta

Copia el `.exe` correspondiente dentro de la carpeta **`tools/`**:

| Herramienta | Consolas | Dónde descargar | Archivo a copiar en `/tools/` |
|---|---|---|---|
| **chdman** | PS1, Saturn, Dreamcast, Sega CD, PS2, PSP | [MAME Releases (mamedev.org)](https://www.mamedev.org/release.html) (incluido en el paquete de Windows) | `chdman.exe` |
| **DolphinTool** | GameCube, Wii | [Dolphin Emulator (dolphin-emu.org)](https://dolphin-emu.org/download/) (incluido en la carpeta de Dolphin) | `DolphinTool.exe` |
| **maxcso** | PS2, PSP (ZSO / CSO) | [unknownbrackets/maxcso en GitHub](https://github.com/unknownbrackets/maxcso/releases) | `maxcso.exe` |
| **extract-xiso** | Xbox Clásica (XISO) | [XboxDev/extract-xiso en GitHub](https://github.com/XboxDev/extract-xiso/releases) | `extract-xiso.exe` |
| **7-Zip** | SNES, N64, GBA, NDS, Mega Drive | [7-Zip (7-zip.org)](https://www.7-zip.org/download.html) | `7z.exe` (o instalación estándar) |

> **Nota sobre DolphinTool:** en versiones recientes de Dolphin, `DolphinTool.exe` depende de algunas DLLs/carpetas de la propia instalación de Dolphin. Si al copiar solo el `.exe` no inicia, déjalo en su carpeta de Dolphin y selecciona su ruta desde **Configuración**.

## Seguridad y características

- Ejecución segura mediante `subprocess.Popen` con lista de argumentos (sin `shell=True`), soportando espacios, paréntesis y corchetes en nombres de archivo.
- Detección automática en orden: **ruta manual → `/tools/` → `PATH` → ruta estándar del sistema (`7z`)**.
- Cola en segundo plano con progreso y logs en vivo, cancelación inmediata del subproceso activo y cálculo de `% de espacio ahorrado`.
- **Nunca borra los archivos originales por defecto.** Si activas el toggle *Eliminar original tras éxito*, pide confirmación explícita y solo borra cuando `returncode == 0` y la salida existe con tamaño `> 0`.
