"""Pruebas unitarias para romforge/tool_installer.py y rutas frozen."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from romforge import config as rf_config
from romforge.config import ConfigManager, ToolDetector
from romforge.tool_installer import (
    ToolInstaller,
    _is_unsafe_archive_path,
    resolve_dolphin_release,
    safe_extract_from_zip,
    select_github_asset,
)


class TestFrozenPaths(unittest.TestCase):
    def test_source_vs_frozen_resolution(self) -> None:
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertFalse(rf_config.is_frozen())
            self.assertEqual(rf_config.get_app_dir(), rf_config.get_resource_dir())

        with tempfile.TemporaryDirectory() as td:
            fake_exe = Path(td) / "dist" / "ROMForge" / "ROMForge.exe"
            fake_meipass = Path(td) / "meipass"
            with (
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "executable", str(fake_exe)),
                mock.patch.object(sys, "_MEIPASS", str(fake_meipass), create=True),
            ):
                self.assertTrue(rf_config.is_frozen())
                self.assertEqual(rf_config.get_app_dir(), fake_exe.resolve().parent)
                self.assertEqual(rf_config.get_resource_dir(), fake_meipass.resolve())


class TestAssetSelection(unittest.TestCase):
    def test_extract_xiso_prefers_win64_release(self) -> None:
        assets = [
            {
                "name": "extract-xiso-Win32_Release.zip",
                "browser_download_url": "https://github.com/XboxDev/extract-xiso/releases/download/b1/extract-xiso-Win32_Release.zip",
            },
            {
                "name": "extract-xiso-Win64_Debug.zip",
                "browser_download_url": "https://github.com/XboxDev/extract-xiso/releases/download/b1/extract-xiso-Win64_Debug.zip",
            },
            {
                "name": "extract-xiso-Win64_Release.zip",
                "browser_download_url": "https://github.com/XboxDev/extract-xiso/releases/download/b1/extract-xiso-Win64_Release.zip",
            },
            {
                "name": "extract-xiso_ubuntu-latest.zip",
                "browser_download_url": "https://github.com/XboxDev/extract-xiso/releases/download/b1/extract-xiso_ubuntu-latest.zip",
            },
        ]
        chosen = select_github_asset("extract-xiso", assets)
        self.assertEqual(chosen["name"], "extract-xiso-Win64_Release.zip")

    def test_maxcso_prefers_64bit_over_32bit(self) -> None:
        assets = [
            {
                "name": "maxcso_v1.13.0_windows-32bit.7z",
                "browser_download_url": "https://github.com/unknownbrackets/maxcso/releases/download/v1.13.0/maxcso_v1.13.0_windows-32bit.7z",
            },
            {
                "name": "maxcso_v1.13.0_windows.7z",
                "browser_download_url": "https://github.com/unknownbrackets/maxcso/releases/download/v1.13.0/maxcso_v1.13.0_windows.7z",
            },
        ]
        chosen = select_github_asset("maxcso", assets)
        self.assertEqual(chosen["name"], "maxcso_v1.13.0_windows.7z")

    def test_chdman_picks_mame_x64_sfx(self) -> None:
        assets = [
            {
                "name": "mame0289s.exe",
                "browser_download_url": "https://github.com/mamedev/mame/releases/download/mame0289/mame0289s.exe",
            },
            {
                "name": "mame0289b_x64.exe",
                "browser_download_url": "https://github.com/mamedev/mame/releases/download/mame0289/mame0289b_x64.exe",
            },
        ]
        chosen = select_github_asset("chdman", assets)
        self.assertEqual(chosen["name"], "mame0289b_x64.exe")

    def test_7z_picks_extra_7z(self) -> None:
        assets = [
            {
                "name": "7z2607-x64.exe",
                "browser_download_url": "https://github.com/ip7z/7zip/releases/download/26.07/7z2607-x64.exe",
            },
            {
                "name": "7z2607-extra.7z",
                "browser_download_url": "https://github.com/ip7z/7zip/releases/download/26.07/7z2607-extra.7z",
            },
        ]
        chosen = select_github_asset("7z", assets)
        self.assertEqual(chosen["name"], "7z2607-extra.7z")

    def test_dolphin_release_resolver(self) -> None:
        def fake_fetch(_url: str) -> dict[str, object]:
            return {
                "shortrev": "2509",
                "artifacts": [
                    {
                        "system": "Windows x64",
                        "url": "https://dl.dolphin-emu.org/releases/2509/dolphin-2509-x64.7z",
                    }
                ],
            }

        info = resolve_dolphin_release(fetch_json_fn=fake_fetch)
        self.assertEqual(info["name"], "dolphin-2509-x64.7z")
        self.assertTrue(info["url"].startswith("https://"))


class TestSafeExtraction(unittest.TestCase):
    def test_unsafe_archive_paths_detected(self) -> None:
        for bad in (
            "../evil.exe",
            "sub/../../evil.exe",
            "/etc/passwd",
            "\\windows\\system32\\cmd.exe",
            "C:\\evil.exe",
            "C:/evil.exe",
            "",
        ):
            self.assertTrue(_is_unsafe_archive_path(bad), f"Debía rechazar: {bad}")
        self.assertFalse(_is_unsafe_archive_path("Release/extract-xiso.exe"))

    def test_zip_slip_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            zpath = root / "evil.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../escape.exe", b"MZ_BAD")
                zf.writestr("extract-xiso.exe", b"MZ_OK")
            with self.assertRaises(ValueError):
                safe_extract_from_zip(zpath, {"extract-xiso.exe"}, root / "tools")

    def test_zip_extracts_only_requested_binary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            zpath = root / "good.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("nested/dir/extract-xiso.exe", b"MZ_OK")
                zf.writestr("nested/dir/README.txt", b"ignored")
                zf.writestr("nested/dir/extra.pdb", b"ignored")
            tools = root / "tools"
            extracted = safe_extract_from_zip(zpath, {"extract-xiso.exe"}, tools)
            self.assertEqual(len(extracted), 1)
            self.assertEqual(extracted[0].name, "extract-xiso.exe")
            self.assertTrue((tools / "extract-xiso.exe").is_file())
            self.assertFalse((tools / "README.txt").exists())
            self.assertFalse((tools / "extra.pdb").exists())


class TestToolInstallerFlow(unittest.TestCase):
    def test_install_extract_xiso_mock_pass_and_fail_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tools_dir = root / "tools"
            cfg = ConfigManager(root / "cfg.json")
            det = ToolDetector(cfg, tools_dir)

            def fake_fetch(_url: str) -> dict[str, object]:
                return {
                    "tag_name": "build-test",
                    "assets": [
                        {
                            "name": "extract-xiso-Win64_Release.zip",
                            "browser_download_url": "https://github.com/XboxDev/extract-xiso/releases/download/build-test/extract-xiso-Win64_Release.zip",
                            "size": 100,
                        }
                    ],
                }

            def fake_download(_url: str, dest: Path, on_progress=None, timeout=60) -> Path:
                with zipfile.ZipFile(dest, "w") as zf:
                    zf.writestr("Release/extract-xiso.exe", b"MZ_FAKE")
                    zf.writestr("Release/LICENSE.txt", b"MIT")
                if on_progress:
                    on_progress({"pct": 100, "downloaded_bytes": 100, "total_bytes": 100})
                return dest

            installer = ToolInstaller(det, tools_dir)

            # Caso 1: verificación OK -> queda únicamente extract-xiso.exe
            with mock.patch(
                "romforge.tool_installer.verify_tool_binary", return_value=(True, "OK")
            ):
                ok, msg = installer.install_tool_sync(
                    "extract-xiso",
                    fetch_json_fn=fake_fetch,
                    download_fn=fake_download,
                )
            self.assertTrue(ok, msg)
            self.assertTrue((tools_dir / "extract-xiso.exe").is_file())
            self.assertFalse((tools_dir / "LICENSE.txt").exists())

            # Caso 2: verificación falla -> elimina binario recién extraído
            (tools_dir / "extract-xiso.exe").unlink()
            with mock.patch(
                "romforge.tool_installer.verify_tool_binary",
                return_value=(False, "binario corrupto"),
            ):
                ok, msg = installer.install_tool_sync(
                    "extract-xiso",
                    fetch_json_fn=fake_fetch,
                    download_fn=fake_download,
                )
            self.assertFalse(ok)
            self.assertIn("corrupto", msg)
            self.assertFalse((tools_dir / "extract-xiso.exe").exists())


if __name__ == "__main__":
    unittest.main()
