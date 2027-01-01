"""Punto de entrada de ROMForge (ventana de escritorio pywebview)."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

import webview

from romforge.bridge import RomForgeApi
from romforge.config import TOOLS_DIR, UI_DIR, ConfigManager, ToolDetector
from romforge.engine import ConversionEngine
from romforge.tool_installer import ToolInstaller


def main() -> int:
    parser = argparse.ArgumentParser(description="ROMForge Desktop Converter")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Arranca la UI, valida el puente JS/Python y cierra automáticamente.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Activa herramientas de depuración de WebView.",
    )
    args = parser.parse_args()

    TOOLS_DIR.mkdir(parents=True, exist_ok=True)

    config = ConfigManager()
    detector = ToolDetector(config, TOOLS_DIR)

    smoke_state: dict[str, object] = {"ok": False, "info": "timeout", "done": False}
    smoke_event = threading.Event()

    api_holder: list[RomForgeApi] = []

    def on_engine_event(evt: dict[str, object]) -> None:
        if api_holder:
            api_holder[0].push_event(evt)

    engine = ConversionEngine(config=config, detector=detector, on_event=on_engine_event)
    installer = ToolInstaller(detector=detector, tools_dir=TOOLS_DIR, on_event=on_engine_event)

    window_ref: list[webview.Window] = []

    def on_smoke_ready(ok: bool, info: str) -> None:
        smoke_state["ok"] = ok
        smoke_state["info"] = info
        smoke_state["done"] = True
        smoke_event.set()
        # Pequeña pausa para que la respuesta JS->Python retorne antes de cerrar WebView2
        import time
        time.sleep(0.25)
        if window_ref:
            try:
                window_ref[0].destroy()
            except Exception:
                pass

    api = RomForgeApi(
        config=config,
        detector=detector,
        engine=engine,
        installer=installer,
        on_smoke_ready=on_smoke_ready if args.smoke_test else None,
    )
    api_holder.append(api)

    index_file = UI_DIR / "index.html"
    window = webview.create_window(
        "ROMForge",
        url=str(index_file),
        js_api=api,
        width=1360,
        height=860,
        min_size=(1060, 680),
        background_color="#0b0e14",
    )
    window_ref.append(window)
    api.attach_window(window)

    def on_closing() -> None:
        api.mark_closing()
        engine.cancel()

    window.events.closing += on_closing

    if args.smoke_test:
        def watchdog() -> None:
            if not smoke_event.wait(timeout=15.0):
                smoke_state["ok"] = False
                smoke_state["info"] = "Timeout esperando inicialización de la UI"
                try:
                    window.destroy()
                except Exception:
                    pass

        threading.Thread(target=watchdog, daemon=True).start()

    icon_file = UI_DIR / "icon.ico"
    icon_arg = str(icon_file) if icon_file.is_file() else None
    webview.start(http_server=True, debug=args.debug, icon=icon_arg)

    if args.smoke_test:
        if smoke_state["ok"]:
            print(f"SMOKE_OK: {smoke_state['info']}")
            return 0
        print(f"SMOKE_FAIL: {smoke_state['info']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
