<p align="center">
  <img src="docs/logo.png" alt="ROMForge Logo" width="128" />
</p>

<h1 align="center">ROMForge</h1>

<p align="center">

![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?style=flat-square&logo=windows)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)
![Tests](https://github.com/OWNER/ROMForge/actions/workflows/ci.yml/badge.svg)

</p>

App de escritorio rápida y oscura para Windows que convierte tus ROMs e ISOs usando los binarios CLI oficiales (`chdman`, `DolphinTool`, `maxcso`, `extract-xiso`, `7z`), con **instalador automático en 1 clic**, cola en vivo y cálculo real de espacio ahorrado.

> <!-- Reemplaza este archivo por una captura o GIF real de la app -->
> ![ROMForge Demo](docs/demo.gif)

---

## Inicio rápido (3 pasos)

### Opción A — Ejecutable portable (sin instalar Python)
1. Descarga `ROMForge-Windows-x64.zip` desde la sección **Releases** y descomprímelo.
2. Abre **`ROMForge.exe`**.
3. Si faltan herramientas, pulsa **Instalar todas** en el banner inicial (o desde **Configuración**).

### Opción B — Desde código fuente
1. Clona o descarga este repositorio.
2. Haz doble clic en **`Iniciar-ROMForge.bat`** (crea `.venv` e instala `pywebview` automáticamente).
3. Instala las herramientas faltantes en 1 clic desde la app o cópialas en `/tools/`.

---

## Consolas, formatos y herramientas soportadas

| Categoría | Consolas | Conversiones | Herramienta | Fuente oficial |
|---|---|---|---|---|
| **CD-ROM** | PS1, Saturn, Dreamcast, Sega CD / Mega CD | `BIN/CUE, GDI, ISO ↔ CHD`, Verificar CHD | `chdman.exe` | [mamedev/mame](https://github.com/mamedev/mame/releases/latest) |
| **DVD / UMD** | PS2, PSP | `ISO ↔ CHD`, `ISO → ZSO / CSO`, `CSO/ZSO → ISO` | `chdman.exe`, `maxcso.exe` | [unknownbrackets/maxcso](https://github.com/unknownbrackets/maxcso/releases/latest) |
| **GameCube / Wii** | GameCube, Wii | `ISO / GCM / WBFS ↔ RVZ`, Verificar RVZ | `DolphinTool.exe` | [dolphin-emu.org](https://dolphin-emu.org/download/) |
| **Xbox Clásica** | Xbox | `Redump ISO → XISO`, `ISO/XISO ↔ Carpeta` | `extract-xiso.exe` | [XboxDev/extract-xiso](https://github.com/XboxDev/extract-xiso/releases/latest) |
| **Cartuchos** | SNES, N64, GBA, NDS, Mega Drive | `ROM → ZIP / 7z`, `ZIP / 7z → Extraer` | `7z.exe` | [7-zip.org](https://www.7-zip.org/download.html) |

---

## Características clave

- **Instalador de herramientas en 1 clic:** consulta únicamente las fuentes y Releases oficiales por HTTPS, reporta el progreso `%`, extrae de forma segura en `/tools/` (protección contra *zip-slip*), borra archivos temporales y ejecuta un chequeo de salud antes de marcar cada binario en verde.
- **Detección flexible:** busca en orden **ruta manual → `/tools/` → `PATH` → instalaciones estándar (`7z`, `Dolphin`)**.
- **Ejecución segura:** usa `subprocess.Popen` con lista de argumentos (sin `shell=True`), soportando espacios, paréntesis y corchetes.
- **Protección de originales:** **nunca borra tus archivos por defecto**. Activar el toggle *Eliminar original tras éxito* requiere confirmación explícita y solo borra si `returncode == 0` y la salida existe con tamaño `> 0`.
- **Compilar tu propio `.exe`:** ejecuta **`build_release.bat`** para generar `dist/ROMForge/ROMForge.exe` (sin incluir binarios de terceros).

---

## Aviso legal

**ROMForge** no incluye ROMs, ISOs, archivos BIOS ni binarios de terceros. El instalador integrado únicamente descarga las utilidades de código abierto desde sus fuentes oficiales cuando el usuario lo solicita, y todas las conversiones se ejecutan **100% de forma local** en tu equipo.

Licenciado bajo [MIT License](LICENSE).
