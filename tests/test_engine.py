"""Pruebas unitarias e integración para ROMForge (sin GUI)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from romforge.catalog import (
    CONVERSIONS,
    build_command,
    calculate_input_size,
    scan_folder_for_conversion,
)
from romforge.config import ConfigManager, ToolDetector
from romforge.engine import ConversionEngine


def _make_mock_tool_bat(directory: Path, name: str, python_body: str) -> Path:
    """Crea un script .py y un wrapper .bat en Windows para emular un binario CLI."""
    py_script = directory / f"{name}.py"
    py_script.write_text(textwrap.dedent(python_body), encoding="utf-8")
    bat_path = directory / f"{name}.bat"
    bat_path.write_text(
        f'@echo off\r\n"{sys.executable}" "{py_script}" %*\r\n',
        encoding="utf-8",
    )
    return bat_path


class TestCatalogCommands(unittest.TestCase):
    def test_all_18_conversions_handle_spaces_and_parens(self) -> None:
        self.assertEqual(len(CONVERSIONS), 18)
        with tempfile.TemporaryDirectory() as td:
            in_dir = Path(td) / "Games (USA)"
            out_dir = Path(td) / "Output [CHD]"
            in_dir.mkdir()
            out_dir.mkdir()

            sample_cue = in_dir / "Final Fantasy VII (USA) (Disc 1) [!].cue"
            sample_iso = in_dir / "God of War (USA) (v2.00).iso"
            sample_chd = in_dir / "Metal Gear Solid (USA) (Disc 1).chd"
            sample_rvz = in_dir / "Super Smash Bros. Melee (USA).rvz"
            sample_cso = in_dir / "Crisis Core (USA).cso"
            sample_rom = in_dir / "Chrono Trigger (USA) [!].sfc"
            sample_zip = in_dir / "Chrono Trigger (USA) [!].zip"
            sample_folder = in_dir / "Halo - Combat Evolved (USA)"
            sample_folder.mkdir()

            # 1. cd_to_chd
            spec = build_command(
                "cd_to_chd",
                "chdman.exe",
                sample_cue,
                out_dir,
                {"codec": "zstd,flac", "force": True},
            )
            self.assertEqual(
                spec.args,
                [
                    "chdman.exe",
                    "createcd",
                    "-c",
                    "zstd,flac",
                    "-f",
                    "-i",
                    str(sample_cue),
                    "-o",
                    str(out_dir / "Final Fantasy VII (USA) (Disc 1) [!].chd"),
                ],
            )

            # 2. chd_to_bincue
            spec = build_command("chd_to_bincue", "chdman.exe", sample_chd, out_dir)
            self.assertEqual(
                spec.args,
                [
                    "chdman.exe",
                    "extractcd",
                    "-i",
                    str(sample_chd),
                    "-o",
                    str(out_dir / "Metal Gear Solid (USA) (Disc 1).cue"),
                    "-ob",
                    str(out_dir / "Metal Gear Solid (USA) (Disc 1).bin"),
                ],
            )

            # 3. chd_to_gdi
            spec = build_command("chd_to_gdi", "chdman.exe", sample_chd, out_dir)
            self.assertEqual(
                spec.args,
                [
                    "chdman.exe",
                    "extractcd",
                    "-i",
                    str(sample_chd),
                    "-o",
                    str(out_dir / "Metal Gear Solid (USA) (Disc 1).gdi"),
                ],
            )

            # 4. chd_verify
            spec = build_command("chd_verify", "chdman.exe", sample_chd, out_dir)
            self.assertEqual(spec.args, ["chdman.exe", "verify", "-i", str(sample_chd)])
            self.assertTrue(spec.is_verify)

            # 5. dvd_to_chd
            spec = build_command(
                "dvd_to_chd",
                "chdman.exe",
                sample_iso,
                out_dir,
                {"hs_2048": True, "codec": "zstd"},
            )
            self.assertEqual(
                spec.args,
                [
                    "chdman.exe",
                    "createdvd",
                    "-hs",
                    "2048",
                    "-c",
                    "zstd",
                    "-i",
                    str(sample_iso),
                    "-o",
                    str(out_dir / "God of War (USA) (v2.00).chd"),
                ],
            )

            # 6. chd_to_dvd
            spec = build_command("chd_to_dvd", "chdman.exe", sample_chd, out_dir)
            self.assertEqual(
                spec.args,
                [
                    "chdman.exe",
                    "extractdvd",
                    "-i",
                    str(sample_chd),
                    "-o",
                    str(out_dir / "Metal Gear Solid (USA) (Disc 1).iso"),
                ],
            )

            # 7. iso_to_zso
            spec = build_command(
                "iso_to_zso", "maxcso.exe", sample_iso, out_dir, {"threads": 8}
            )
            self.assertEqual(
                spec.args,
                [
                    "maxcso.exe",
                    "--threads=8",
                    "--block=2048",
                    "--format=zso",
                    str(sample_iso),
                    "-o",
                    str(out_dir / "God of War (USA) (v2.00).zso"),
                ],
            )

            # 8. iso_to_cso
            spec = build_command(
                "iso_to_cso", "maxcso.exe", sample_iso, out_dir, {"threads": 4}
            )
            self.assertEqual(
                spec.args,
                [
                    "maxcso.exe",
                    "--threads=4",
                    "--format=cso1",
                    str(sample_iso),
                    "-o",
                    str(out_dir / "God of War (USA) (v2.00).cso"),
                ],
            )

            # 9. cso_zso_to_iso
            spec = build_command("cso_zso_to_iso", "maxcso.exe", sample_cso, out_dir)
            self.assertEqual(
                spec.args,
                [
                    "maxcso.exe",
                    "--decompress",
                    str(sample_cso),
                    "-o",
                    str(out_dir / "Crisis Core (USA).iso"),
                ],
            )

            # 10. gcwii_to_rvz
            spec = build_command(
                "gcwii_to_rvz", "DolphinTool.exe", sample_iso, out_dir, {"level": 12}
            )
            self.assertEqual(
                spec.args,
                [
                    "DolphinTool.exe",
                    "convert",
                    "-f",
                    "rvz",
                    "-c",
                    "zstd",
                    "-l",
                    "12",
                    "-i",
                    str(sample_iso),
                    "-o",
                    str(out_dir / "God of War (USA) (v2.00).rvz"),
                ],
            )

            # 11. rvz_to_iso
            spec = build_command("rvz_to_iso", "DolphinTool.exe", sample_rvz, out_dir)
            self.assertEqual(
                spec.args,
                [
                    "DolphinTool.exe",
                    "convert",
                    "-f",
                    "iso",
                    "-i",
                    str(sample_rvz),
                    "-o",
                    str(out_dir / "Super Smash Bros. Melee (USA).iso"),
                ],
            )

            # 12. rvz_verify
            spec = build_command("rvz_verify", "DolphinTool.exe", sample_rvz, out_dir)
            self.assertEqual(
                spec.args, ["DolphinTool.exe", "verify", "-i", str(sample_rvz)]
            )
            self.assertTrue(spec.is_verify)

            # 13a. xbox_redump_to_xiso (different dir -> safe copy, -D requires confirm)
            spec = build_command(
                "xbox_redump_to_xiso",
                "extract-xiso.exe",
                sample_iso,
                out_dir,
                {"skip_sysupdate": True, "delete_old": True, "delete_old_confirmed": False},
            )
            self.assertEqual(
                spec.args,
                ["extract-xiso.exe", "-r", "-s", "-d", str(out_dir), str(sample_iso)],
            )
            self.assertFalse(spec.same_path_overwrite)

            # 13b. xbox_redump_to_xiso (same dir -> in-place rewrite flagged)
            spec = build_command(
                "xbox_redump_to_xiso",
                "extract-xiso.exe",
                sample_iso,
                in_dir,
                {"skip_sysupdate": True, "delete_old": True, "delete_old_confirmed": True},
            )
            self.assertEqual(
                spec.args, ["extract-xiso.exe", "-r", "-s", "-D", str(sample_iso)]
            )
            self.assertTrue(spec.same_path_overwrite)

            # 14. xbox_iso_to_folder
            spec = build_command(
                "xbox_iso_to_folder",
                "extract-xiso.exe",
                sample_iso,
                out_dir,
                {"skip_sysupdate": True},
            )
            self.assertEqual(
                spec.args,
                [
                    "extract-xiso.exe",
                    "-x",
                    "-s",
                    str(sample_iso),
                    "-d",
                    str(out_dir / "God of War (USA) (v2.00)"),
                ],
            )

            # 15. xbox_folder_to_xiso
            spec = build_command(
                "xbox_folder_to_xiso", "extract-xiso.exe", sample_folder, out_dir
            )
            self.assertEqual(
                spec.args,
                [
                    "extract-xiso.exe",
                    "-c",
                    str(sample_folder),
                    str(out_dir / "Halo - Combat Evolved (USA).iso"),
                ],
            )

            # 16. cart_to_zip
            spec = build_command(
                "cart_to_zip", "7z.exe", sample_rom, out_dir, {"level": 5}
            )
            self.assertEqual(
                spec.args,
                [
                    "7z.exe",
                    "a",
                    "-tzip",
                    "-mx=5",
                    str(out_dir / "Chrono Trigger (USA) [!].zip"),
                    str(sample_rom),
                ],
            )

            # 17. cart_to_7z
            spec = build_command(
                "cart_to_7z", "7z.exe", sample_rom, out_dir, {"level": 9}
            )
            self.assertEqual(
                spec.args,
                [
                    "7z.exe",
                    "a",
                    "-t7z",
                    "-mx=9",
                    str(out_dir / "Chrono Trigger (USA) [!].7z"),
                    str(sample_rom),
                ],
            )

            # 18. cart_extract (no space after -o!)
            spec = build_command("cart_extract", "7z.exe", sample_zip, out_dir)
            self.assertEqual(
                spec.args,
                ["7z.exe", "x", str(sample_zip), f"-o{out_dir}", "-y"],
            )

    def test_no_shell_true_in_engine(self) -> None:
        engine_src = Path("romforge/engine.py").read_text(encoding="utf-8")
        self.assertNotIn("shell=True", engine_src)

    def test_cue_and_gdi_size_calculation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            t1 = d / "track01.bin"
            t2 = d / "track02.bin"
            t1.write_bytes(b"A" * 1000)
            t2.write_bytes(b"B" * 500)
            cue = d / "game.cue"
            cue.write_text(
                'FILE "track01.bin" BINARY\n  TRACK 01 MODE2/2352\n'
                'FILE "track02.bin" BINARY\n  TRACK 02 AUDIO\n',
                encoding="utf-8",
            )
            size, related = calculate_input_size(cue)
            self.assertEqual(size, cue.stat().st_size + 1500)
            self.assertEqual(len(related), 3)

            gdi = d / "dc.gdi"
            gdi.write_text(
                '2\n1 0 4 2352 "track01.bin" 0\n2 450 0 2352 track02.bin 0\n',
                encoding="utf-8",
            )
            gsize, grelated = calculate_input_size(gdi)
            self.assertEqual(gsize, gdi.stat().st_size + 1500)
            self.assertEqual(len(grelated), 3)

            scanned = scan_folder_for_conversion(d, "ps1", "cd_to_chd")
            self.assertIn(cue, scanned)
            self.assertNotIn(t1, scanned)
            self.assertNotIn(t2, scanned)


class TestToolDetection(unittest.TestCase):
    def test_precedence_manual_over_tools_over_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tools_dir = root / "tools"
            tools_dir.mkdir()
            manual_exe = root / "custom_chdman.exe"
            manual_exe.write_bytes(b"MZ")
            local_exe = tools_dir / "chdman.exe"
            local_exe.write_bytes(b"MZ")

            cfg = ConfigManager(root / "config.json")
            det = ToolDetector(cfg, tools_dir)

            # Sin manual -> detecta /tools/
            info = det.detect_tool("chdman")
            self.assertTrue(info["found"])
            self.assertEqual(info["source"], "tools")
            self.assertEqual(Path(info["path"]).resolve(), local_exe.resolve())

            # Con manual -> manual gana
            cfg.set_tool_override("chdman", str(manual_exe))
            info = det.detect_tool("chdman")
            self.assertEqual(info["source"], "manual")
            self.assertEqual(Path(info["path"]).resolve(), manual_exe.resolve())

            # Al limpiar manual y borrar /tools/ -> cae a PATH
            cfg.set_tool_override("chdman", "")
            local_exe.unlink()
            with mock.patch("romforge.config.shutil.which", return_value=r"C:\bin\chdman.exe"):
                info = det.detect_tool("chdman")
                self.assertEqual(info["source"], "path")
                self.assertEqual(info["path"], r"C:\bin\chdman.exe")


class TestConversionEngine(unittest.TestCase):
    def test_mock_conversion_logs_progress_and_savings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tools_dir = root / "tools"
            tools_dir.mkdir()
            mock_bin = _make_mock_tool_bat(
                root,
                "mock_chdman",
                """
                import sys, pathlib
                args = sys.argv[1:]
                out_path = pathlib.Path(args[args.index("-o") + 1])
                print("Compressing track 1... 25.0%", flush=True)
                print("Compressing track 1... 75.0%", flush=True)
                out_path.write_bytes(b"Z" * 400)
                print("Compression complete! 100.0%", flush=True)
                """,
            )
            cfg = ConfigManager(root / "config.json")
            cfg.set_tool_override("chdman", str(mock_bin))
            det = ToolDetector(cfg, tools_dir)

            events: list[dict[str, object]] = []
            engine = ConversionEngine(cfg, det, on_event=events.append)

            in_file = root / "Game (USA) (Disc 1).iso"
            in_file.write_bytes(b"X" * 1000)
            out_dir = root / "out"

            engine.add_paths([in_file], "ps2", "dvd_to_chd", str(out_dir))
            res = engine.start(output_dir=str(out_dir))
            self.assertTrue(res["ok"])
            engine.wait(timeout=10)

            q = engine.get_queue()
            self.assertEqual(len(q), 1)
            item = q[0]
            self.assertEqual(item["status"], "ok")
            self.assertEqual(item["input_size"], 1000)
            self.assertEqual(item["output_size"], 400)
            self.assertEqual(item["savings_pct"], 60.0)
            self.assertFalse(item["deleted_source"])
            self.assertTrue(in_file.is_file())
            self.assertTrue(any(e["type"] == "log" for e in events))

    def test_delete_safety_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tools_dir = root / "tools"
            tools_dir.mkdir()
            cfg = ConfigManager(root / "config.json")
            det = ToolDetector(cfg, tools_dir)

            # Caso 1: delete_original=True sin confirmacion -> rechazado
            in_file = root / "A.iso"
            in_file.write_bytes(b"A" * 500)
            eng = ConversionEngine(cfg, det)
            eng.add_paths([in_file], "ps2", "dvd_to_chd", str(root / "out1"))
            res = eng.start(delete_original=True, delete_confirmed=False)
            self.assertFalse(res["ok"])
            self.assertTrue(in_file.is_file())

            # Caso 2: salida de 0 bytes -> error y NO borra original
            zero_bin = _make_mock_tool_bat(
                root,
                "mock_zero",
                """
                import sys, pathlib
                args = sys.argv[1:]
                out_path = pathlib.Path(args[args.index("-o") + 1])
                out_path.write_bytes(b"")
                """,
            )
            cfg.set_tool_override("chdman", str(zero_bin))
            res = eng.start(
                output_dir=str(root / "out2"),
                delete_original=True,
                delete_confirmed=True,
            )
            self.assertTrue(res["ok"])
            eng.wait(timeout=10)
            self.assertEqual(eng.get_queue()[0]["status"], "error")
            self.assertTrue(in_file.is_file())

            # Caso 3: codigo != 0 -> error y NO borra original
            fail_bin = _make_mock_tool_bat(
                root,
                "mock_fail",
                """
                import sys, pathlib
                args = sys.argv[1:]
                out_path = pathlib.Path(args[args.index("-o") + 1])
                out_path.write_bytes(b"partial")
                sys.exit(2)
                """,
            )
            cfg.set_tool_override("chdman", str(fail_bin))
            eng2 = ConversionEngine(cfg, det)
            eng2.add_paths([in_file], "ps2", "dvd_to_chd", str(root / "out3"))
            eng2.start(delete_original=True, delete_confirmed=True)
            eng2.wait(timeout=10)
            self.assertEqual(eng2.get_queue()[0]["status"], "error")
            self.assertTrue(in_file.is_file())

            # Caso 4: codigo == 0, salida > 0, confirmado -> SI borra original
            ok_bin = _make_mock_tool_bat(
                root,
                "mock_ok",
                """
                import sys, pathlib
                args = sys.argv[1:]
                out_path = pathlib.Path(args[args.index("-o") + 1])
                out_path.write_bytes(b"OK" * 100)
                """,
            )
            cfg.set_tool_override("chdman", str(ok_bin))
            eng3 = ConversionEngine(cfg, det)
            eng3.add_paths([in_file], "ps2", "dvd_to_chd", str(root / "out4"))
            eng3.start(delete_original=True, delete_confirmed=True)
            eng3.wait(timeout=10)
            self.assertEqual(eng3.get_queue()[0]["status"], "ok")
            self.assertTrue(eng3.get_queue()[0]["deleted_source"])
            self.assertFalse(in_file.is_file())

    def test_cancel_kills_running_subprocess(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tools_dir = root / "tools"
            tools_dir.mkdir()
            slow_bin = _make_mock_tool_bat(
                root,
                "mock_slow",
                """
                import time
                print("Working 10%", flush=True)
                time.sleep(15)
                """,
            )
            cfg = ConfigManager(root / "config.json")
            cfg.set_tool_override("chdman", str(slow_bin))
            det = ToolDetector(cfg, tools_dir)

            eng = ConversionEngine(cfg, det)
            in_file = root / "Slow.iso"
            in_file.write_bytes(b"S" * 100)
            eng.add_paths([in_file], "ps2", "dvd_to_chd", str(root / "out"))
            eng.start()

            # Esperar a que arranque
            import time
            for _ in range(40):
                q = eng.get_queue()
                if q and q[0]["status"] == "running":
                    break
                time.sleep(0.05)

            eng.cancel()
            eng.wait(timeout=5)
            self.assertFalse(eng.is_running())
            self.assertEqual(eng.get_queue()[0]["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
