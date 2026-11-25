from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).resolve().parents[1] / "dev.py"
SPEC = importlib.util.spec_from_file_location("spxn_dev", MODULE_PATH)
assert SPEC and SPEC.loader
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


def fusex_rom(*, autoboot=None, index=True) -> bytes:
    rom = bytearray(b"\xff" * dev.SPECTRANET_ROM_LENGTH)
    if index:
        rom[0xD438 : 0xD441] = dev.SPECTRANET_INDEX_HANDLER
    section_data = bytearray(b"\x00xfs://ram/\0")
    if autoboot is not None:
        section_data.extend((dev.SPECTRANET_AUTO_BOOT_ITEM, autoboot))
    section = (
        dev.SPECTRANET_AUTO_MOUNT_SECTION.to_bytes(2, "little")
        + len(section_data).to_bytes(2, "little")
        + section_data
    )
    config = (2 + len(section)).to_bytes(2, "little") + section + b"\xff\xff"
    start = dev.SPECTRANET_CONFIG_OFFSET
    rom[start : start + len(config)] = config
    return bytes(rom)


class PlatformTests(unittest.TestCase):
    def test_windows_arch_falls_back_when_machine_is_empty(self) -> None:
        with mock.patch.object(dev.platform, "machine", return_value=""):
            with mock.patch.object(dev, "host_system", return_value="win"):
                self.assertEqual(dev.host_arch(), "x64")

    def test_release_assets(self) -> None:
        self.assertEqual(
            dev.tnfs_asset("macos", "arm64"),
            "tnfsd-v24.0522.1_macos-arm64.zip",
        )
        self.assertEqual(dev.tnfs_asset("win", "x64"), "tnfsd-v24.0522.1_win-x64.zip")
        self.assertEqual(
            dev.tnfs_asset("linux", "x64"),
            "tnfsd-v24.0522.1_linux-x64.zip",
        )

    def test_unsupported_release_asset_is_explicit(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "no prebuilt tnfsd"):
            dev.tnfs_asset("linux", "arm64")

    def test_lan_override_is_validated(self) -> None:
        with mock.patch.dict(os.environ, {"SPXN_LAN_IP": "192.168.7.9"}):
            self.assertEqual(dev.lan_ip(), "192.168.7.9")
        with mock.patch.dict(os.environ, {"SPXN_LAN_IP": "not-an-ip"}):
            with self.assertRaises(ValueError):
                dev.lan_ip()

    def test_explicit_ramfs_does_not_depend_on_platform(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = dev.find_ramfs(temp_dir)
            self.assertEqual(path, Path(temp_dir).resolve())

    def test_fusex_launcher_pins_realtime_speed(self) -> None:
        with mock.patch.object(dev, "find_fusex", return_value=Path("fusex")):
            with mock.patch.object(dev, "find_ramfs", return_value=None):
                with mock.patch.object(dev, "prepare_fusex_profile") as profile:
                    with mock.patch.object(dev.subprocess, "Popen") as popen:
                        profile.return_value = Path("profile")
                        dev.launch_fusex(None, "48", 1337, None)
        argv = popen.call_args.args[0]
        self.assertEqual(argv[argv.index("--speed") + 1], "100")

    def test_fusex_profile_is_pristine_menu_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            binary = root / "distribution/fuse.exe"
            source = binary.parent / "roms/spectranet.rom"
            source.parent.mkdir(parents=True)
            source.write_bytes(fusex_rom())
            profile_dir = root / "profile"
            profile_dir.mkdir()
            (profile_dir / "fuse.cfg").write_text(
                "speed=80\nautoload=1\ntapefile=C:\\stale.tap\nautosavesettings=1\n",
                encoding="utf-8",
            )
            profile = dev.prepare_fusex_profile(binary, profile_dir)
            local = (profile / "spectranet.rom").read_bytes()
            config = (profile / "fuse.cfg").read_text(encoding="utf-8")
        self.assertEqual(local[:8], b"FSNROM01")
        self.assertEqual(
            int.from_bytes(local[12:16], "big"), dev.SPECTRANET_ROM_LENGTH
        )
        expected = bytearray(fusex_rom())
        expected[0xD438] = 0xC9
        self.assertEqual(local[16:], expected)
        self.assertIn("speed=80\n", config)
        self.assertIn("autoload=0\n", config)
        self.assertIn("autosavesettings=0\n", config)
        self.assertNotIn("tapefile=", config)

    def test_fusex_profile_keeps_rom_without_index_module(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            binary = root / "distribution/fuse.exe"
            source = binary.parent / "roms/spectranet.rom"
            source.parent.mkdir(parents=True)
            source.write_bytes(fusex_rom(index=False))
            profile = dev.prepare_fusex_profile(binary, root / "profile")
            local = (profile / "spectranet.rom").read_bytes()
        self.assertEqual(local[16:], fusex_rom(index=False))

    def test_fusex_xml_config_preserves_options_and_removes_stale_tape(self) -> None:
        for original in (
            "speed=80\nautoload=1\nautosavesettings=1\ntapefile=stale.tap\n",
            "<settings><speed>80</speed><autoload>1</autoload>"
            "<tapefile>stale.tap</tapefile><autosavesettings>1</autosavesettings></settings>",
        ):
            with self.subTest(original=original), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                binary = root / "distribution/fuse.exe"
                source = binary.parent / "roms/spectranet.rom"
                source.parent.mkdir(parents=True)
                source.write_bytes(fusex_rom(index=False))
                (binary.parent / "libxml2.dll").write_bytes(b"XML build marker")
                profile = root / "profile"
                profile.mkdir()
                (profile / "fuse.cfg").write_text(original, encoding="utf-8")
                dev.prepare_fusex_profile(binary, profile)
                settings = dev.ET.parse(profile / "fuse.cfg").getroot()
                self.assertEqual(settings.tag, "settings")
                self.assertEqual(settings.findtext("speed"), "80")
                self.assertEqual(settings.findtext("autoload"), "0")
                self.assertEqual(settings.findtext("autosavesettings"), "0")
                self.assertIsNone(settings.find("tapefile"))

    def test_fusex_profile_rejects_index_autoboot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            binary = root / "distribution/fuse.exe"
            source = binary.parent / "roms/spectranet.rom"
            source.parent.mkdir(parents=True)
            source.write_bytes(fusex_rom(autoboot=1))
            with self.assertRaisesRegex(RuntimeError, "autoboot disabled"):
                dev.prepare_fusex_profile(binary, root / "profile")

    def test_windows_fusex_discovery_does_not_use_global_install(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                mock.patch.object(dev, "FUSEX_INSTALL", Path(temp_dir) / "missing"),
                mock.patch.object(dev, "host_system", return_value="win"),
                mock.patch.dict(os.environ, {"FUSEX_EXE": ""}),
                mock.patch.object(dev, "executable") as executable,
            ):
                self.assertIsNone(dev.find_fusex())
        executable.assert_not_called()

    def test_posix_fusex_discovery_rejects_generic_fuse_command(self) -> None:
        with (
            mock.patch.object(dev, "FUSEX_INSTALL", Path("missing")),
            mock.patch.object(dev, "host_system", return_value="linux"),
            mock.patch.dict(os.environ, {"FUSEX_EXE": ""}),
            mock.patch.object(dev, "executable", return_value=None) as executable,
        ):
            self.assertIsNone(dev.find_fusex())
        executable.assert_called_once_with(("fusex",))

    def test_ramfs_discovery_does_not_use_global_fuse_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            global_xfs = root / ".fuse/xfs"
            global_xfs.mkdir(parents=True)
            with (
                mock.patch.object(dev, "FUSEX_PROFILE", root / "repo-profile"),
                mock.patch.object(dev.Path, "home", return_value=root),
                mock.patch.dict(os.environ, {"FUSEX_RAMFS": ""}),
            ):
                self.assertIsNone(dev.find_ramfs())

    def test_fusex_requirement_bootstraps_the_local_copy(self) -> None:
        binary = Path("local/fuse.exe")
        with (
            mock.patch.object(dev, "find_fusex", return_value=None),
            mock.patch.object(dev, "install_fusex", return_value=binary) as install,
            mock.patch.dict(os.environ, {"FUSEX_EXE": ""}),
        ):
            self.assertEqual(dev.require_fusex(), binary)
        install.assert_called_once_with()

    def test_fusex_portable_bootstrap_checks_hash_and_archive_paths(self) -> None:
        for unsafe in (None, "../escape", "/escape", "C:\\escape", "..\\escape"):
            with self.subTest(unsafe=unsafe), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                payload = io.BytesIO()
                with zipfile.ZipFile(payload, "w") as bundle:
                    bundle.writestr("fuse.exe", b"portable executable")
                    bundle.writestr("roms/spectranet.rom", fusex_rom(index=False))
                    if unsafe:
                        bundle.writestr(unsafe, b"rejected")
                data = payload.getvalue()
                install = root / "fusex/win32"
                with (
                    mock.patch.object(dev, "host_system", return_value="win"),
                    mock.patch.object(dev, "host_arch", return_value="x64"),
                    mock.patch.object(dev, "FUSEX_INSTALL", install),
                    mock.patch.object(dev, "FUSEX_WINDOWS_SHA256", hashlib.sha256(data).hexdigest()),
                    mock.patch.object(dev.urllib.request, "urlopen", return_value=io.BytesIO(data)),
                    mock.patch.object(dev, "prepare_fusex_profile") as profile,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    if unsafe:
                        with self.assertRaisesRegex(RuntimeError, "unsafe path"):
                            dev.install_fusex()
                        self.assertFalse(install.exists())
                        profile.assert_not_called()
                    else:
                        self.assertEqual(dev.install_fusex(), (install / "fuse.exe").resolve())
                        self.assertEqual((install / "fuse.exe").read_bytes(), b"portable executable")
                        profile.assert_called_once_with(install / "fuse.exe")
                self.assertFalse((root / "fusex/escape").exists())

    def test_fusex_portable_bootstrap_rejects_hash_mismatch(self) -> None:
        with (
            tempfile.TemporaryDirectory() as temp_dir,
            mock.patch.object(dev, "host_system", return_value="win"),
            mock.patch.object(dev, "host_arch", return_value="x64"),
            mock.patch.object(dev, "FUSEX_INSTALL", Path(temp_dir) / "win32"),
            mock.patch.object(dev.urllib.request, "urlopen", return_value=io.BytesIO(b"wrong archive")),
            mock.patch.object(dev.zipfile, "ZipFile") as extract,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                dev.install_fusex()
            extract.assert_not_called()

    def test_fusex_test_is_stdout_driven_and_uses_isolated_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            binary = root / "distribution/fuse.exe"
            source = binary.parent / "roms/spectranet.rom"
            source.parent.mkdir(parents=True)
            binary.write_bytes(b"")
            source.write_bytes(fusex_rom())
            tap = root / "test.tap"
            tap.write_bytes(b"TAP")
            process = mock.Mock()
            process.communicate.return_value = ("PASS\n", "")
            process.returncode = 0
            with (
                mock.patch.object(dev, "find_fusex", return_value=binary),
                mock.patch.object(dev, "host_system", return_value="win"),
                mock.patch.object(dev.subprocess, "Popen", return_value=process) as popen,
            ):
                dev.run_fusex_test(tap.as_posix(), 5, ["PASS"], ["FAIL"], "48", None)
        argv = popen.call_args.args[0]
        self.assertNotIn("--auto-load", argv)
        self.assertNotIn("--tape", argv)
        self.assertEqual(argv[argv.index("--speed") + 1], "100")
        self.assertIn("USERPROFILE", popen.call_args.kwargs["env"])

    def test_fusex_reboots_require_each_verdict_in_the_same_private_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tap = root / "test.tap"
            tap.write_bytes(b"TAP")
            for outputs, expected_count in ((("FIRST", "SECOND", "THIRD"), 3),
                                             (("FIRST", "FIRST"), 2)):
                with self.subTest(outputs=outputs):
                    processes = [mock.Mock(returncode=0) for _ in outputs]
                    for process, output in zip(processes, outputs):
                        process.communicate.return_value = (output, "")
                    with (
                        mock.patch.object(dev, "require_fusex", return_value=root / "fuse.exe"),
                        mock.patch.object(dev, "host_system", return_value="win"),
                        mock.patch.object(dev, "prepare_fusex_profile", return_value=root) as prepare,
                        mock.patch.object(dev.subprocess, "Popen", side_effect=processes) as popen,
                        contextlib.redirect_stdout(io.StringIO()),
                    ):
                        args = (str(tap), 5, ["FIRST"], ["FAIL"], "48", None, ["SECOND", "THIRD"])
                        if expected_count == 3:
                            dev.run_fusex_test(*args)
                        else:
                            with self.assertRaisesRegex(RuntimeError, "expected text: SECOND"):
                                dev.run_fusex_test(*args)
                    prepare.assert_called_once()
                    self.assertEqual(popen.call_count, expected_count)
                    self.assertTrue(all(call.kwargs["env"]["USERPROFILE"] == str(root)
                                        for call in popen.call_args_list))

    def test_fusex_test_accepts_resident_timeout_only_after_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            binary = root / "fuse.exe"
            binary.write_bytes(b"")
            source = binary.parent / "roms/spectranet.rom"
            source.parent.mkdir(parents=True)
            source.write_bytes(fusex_rom())
            tap = root / "test.tap"
            tap.write_bytes(b"TAP")
            process = mock.Mock()
            process.communicate.side_effect = [
                subprocess.TimeoutExpired([str(binary)], 5),
                ("PASS\n", ""),
            ]
            process.returncode = -9
            with (
                mock.patch.object(dev, "host_system", return_value="win"),
                mock.patch.object(dev, "find_fusex", return_value=binary),
                mock.patch.object(dev.subprocess, "Popen", return_value=process),
                mock.patch("builtins.print") as printed,
            ):
                dev.run_fusex_test(tap.as_posix(), 5, ["PASS"], ["FAIL"], "48", None)
        process.kill.assert_called_once_with()
        printed.assert_any_call(
            "PASS FuseX stdout verdict (resident TAP stopped after verdict)"
        )

    def test_fusex_test_fails_closed_outside_windows(self) -> None:
        with (
            mock.patch.object(dev, "host_system", return_value="macos"),
            mock.patch.object(dev, "require_fusex") as require,
            self.assertRaisesRegex(RuntimeError, "currently requires Windows"),
        ):
            dev.run_fusex_test("test.tap", 5, ["PASS"], ["FAIL"], "48", None)
        require.assert_not_called()

    def test_fusex_test_profile_autoboots_an_xfs_tap_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            binary = root / "distribution/fuse.exe"
            source = binary.parent / "roms/spectranet.rom"
            source.parent.mkdir(parents=True)
            source.write_bytes(fusex_rom())
            tap = root / "application.tap"
            tap.write_bytes(b"TAP")
            profile = dev.prepare_fusex_profile(binary, root / "profile", tap)
            wrapped = (profile / "spectranet.rom").read_bytes()
            staged_tap = (profile / "xfs/FUSEX.tap").read_bytes()
            boot = (profile / "xfs/boot.zx").read_bytes()
        self.assertEqual(staged_tap, b"TAP")
        self.assertTrue(boot)
        self.assertEqual(
            dev._spectranet_config_items(wrapped[16:]).get(
                (dev.SPECTRANET_AUTO_MOUNT_SECTION, dev.SPECTRANET_AUTO_BOOT_ITEM)
            ),
            1,
        )
        self.assertEqual(wrapped[16 + 0xD438], 0xED)

    def test_firewall_guidance_is_selected_by_platform(self) -> None:
        with mock.patch.object(dev, "host_system", return_value="win"):
            self.assertIn(
                "New-NetFirewallRule", dev.firewall_hint("10.0.0.2", 8000, "tcp")
            )
        with mock.patch.object(dev, "host_system", return_value="linux"):
            self.assertIn("ufw allow", dev.firewall_hint("10.0.0.2", 16384, "udp"))
        with mock.patch.object(dev, "host_system", return_value="macos"):
            self.assertIn("macOS firewall", dev.firewall_hint("10.0.0.2", 16384, "udp"))

    def test_build_passes_one_platform_neutral_collector_value(self) -> None:
        with mock.patch.object(dev, "lan_ip", return_value="10.2.3.4"):
            with mock.patch.object(dev.subprocess, "run") as run:
                dev.run_build(False)
        argv = run.call_args.args[0]
        self.assertIn(dev.MAKE_PYTHON, argv)
        self.assertIn("COLLECTOR=10.2.3.4", argv)
        self.assertIn("PROOF_LISTEN_PORT=2000", argv)
        self.assertEqual(argv[-1], "proof")

    def test_build_can_separate_listener_from_collector(self) -> None:
        with mock.patch.object(dev.subprocess, "run") as run:
            dev.run_build(False, "127.0.0.1", 2002)
        argv = run.call_args.args[0]
        self.assertIn("COLLECTOR=127.0.0.1", argv)
        self.assertIn("PROOF_LISTEN_PORT=2002", argv)

    def test_build_rejects_invalid_listener_port(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "listen port"):
            dev.run_build(False, "127.0.0.1", 0)

    def test_test_only_build_needs_no_collector(self) -> None:
        with mock.patch.object(dev, "lan_ip") as lan_ip:
            with mock.patch.object(dev.subprocess, "run") as run:
                dev.run_build(True)
        lan_ip.assert_not_called()
        argv = run.call_args.args[0]
        self.assertNotIn("COLLECTOR=", " ".join(argv))
        self.assertEqual(argv[-1], "test")

    def test_installer_command_routes_manifest_and_tools(self) -> None:
        args = dev.parser().parse_args(
            [
                "installer",
                "product.json",
                "public",
                "--zx0",
                "zx0-tool",
                "--assembler",
                "asm-tool",
                "--preview",
                "preview.png",
            ]
        )
        self.assertEqual(args.manifest, "product.json")
        self.assertEqual(args.output, "public")
        self.assertEqual(args.zx0, "zx0-tool")
        self.assertEqual(args.assembler, "asm-tool")
        self.assertEqual(args.preview, "preview.png")

    def test_installer_template_exposes_geometry_and_title(self) -> None:
        args = dev.parser().parse_args(
            [
                "installer-template",
                "template.scr",
                "--preview",
                "template.png",
                "--title",
                "DEMO",
                "--placement",
                "top",
            ]
        )
        self.assertEqual(args.output, "template.scr")
        self.assertEqual(args.preview, "template.png")
        self.assertEqual(args.title, "DEMO")
        self.assertEqual(args.placement, "top")

    def test_tnfs_mount_slot_is_explicit_and_defaults_to_development(self) -> None:
        self.assertEqual(dev.parser().parse_args(["tnfs"]).slot, 3)
        self.assertEqual(
            dev.parser().parse_args(["tnfs", "--slot", "2"]).slot, 2
        )

    def test_tnfs_prints_selected_slot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                mock.patch.object(dev, "find_tnfsd", return_value=Path("tnfsd")),
                mock.patch.object(dev, "lan_ip", return_value="192.0.2.4"),
                mock.patch.object(dev, "firewall_hint", return_value="firewall"),
                mock.patch.object(dev.subprocess, "run"),
                mock.patch("builtins.print") as output,
            ):
                dev.serve_tnfs(temp_dir, 16384, None, None, 2)
        rendered = "\n".join(
            " ".join(map(str, call.args)) for call in output.call_args_list
        )
        self.assertIn('%mount 2, "tnfs://192.0.2.4/"', rendered)
        self.assertIn("%fs 2", rendered)

    def test_port_commands_require_explicit_evidence_paths(self) -> None:
        request = dev.parser().parse_args(["port", "request"])
        self.assertEqual(request.manifest, "packaging/spectranext/port.json")
        check = dev.parser().parse_args(["port", "check", "port.json"])
        self.assertEqual(check.port_command, "check")
        run = dev.parser().parse_args(["port", "run", "port.json", "gate.json"])
        self.assertEqual(run.report, "gate.json")
        local = dev.parser().parse_args(["port", "local-test", "port.json", "local.json"])
        self.assertEqual(local.report, "local.json")
        hardware = dev.parser().parse_args(
            ["port", "hardware-template", "port.json", "gate.json", "hardware.json"]
        )
        self.assertEqual(hardware.output, "hardware.json")
        handoff = dev.parser().parse_args(
            [
                "port",
                "handoff",
                "port.json",
                "gate.json",
                "hardware.json",
                "handoff.json",
            ]
        )
        self.assertEqual(handoff.output, "handoff.json")

    def test_port_request_routes_missing_manifest_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            consumer = Path(temp_dir)
            subprocess.run(
                ("git", "init", "-b", "main"),
                cwd=consumer,
                check=True,
                capture_output=True,
            )
            previous = Path.cwd()
            os.chdir(consumer)
            try:
                with mock.patch.object(
                    dev, "require_clean_port_authority", return_value="a" * 40
                ):
                    with mock.patch("builtins.print") as output:
                        dev.port_request("packaging/spectranext/port.json")
            finally:
                os.chdir(previous)
            rendered = "\n".join(
                " ".join(map(str, call.args)) for call in output.call_args_list
            )
            self.assertIn("state     : INTAKE", rendered)
            self.assertIn("generic repairs are pre-authorized", rendered)
            self.assertIn("port-manifest.example.json", rendered)
            self.assertFalse((consumer / "packaging").exists())

    def test_all_port_entrypoints_require_clean_platform_authority(self) -> None:
        calls = (
            lambda: dev.port_check("missing.json"),
            lambda: dev.port_run("missing.json", "gate.json", "zx0", "z80asm"),
            lambda: dev.port_local_test("missing.json", "local.json", "zx0", "z80asm"),
            lambda: dev.port_hardware_template(
                "missing.json", "gate.json", "hardware.json"
            ),
            lambda: dev.port_handoff(
                "missing.json", "gate.json", "hardware.json", "handoff.json"
            ),
        )
        for call in calls:
            with self.subTest(call=call):
                with mock.patch.object(
                    dev,
                    "require_clean_port_authority",
                    side_effect=RuntimeError("PLATFORM_AUTHORITY_DIRTY"),
                ):
                    with self.assertRaisesRegex(
                        RuntimeError, "PLATFORM_AUTHORITY_DIRTY"
                    ):
                        call()

    def test_port_request_requires_clean_platform_authority(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            consumer = Path(temp_dir)
            subprocess.run(
                ("git", "init", "-b", "main"),
                cwd=consumer,
                check=True,
                capture_output=True,
            )
            previous = Path.cwd()
            os.chdir(consumer)
            try:
                with mock.patch.object(
                    dev,
                    "require_clean_port_authority",
                    side_effect=RuntimeError("PLATFORM_AUTHORITY_DIRTY"),
                ):
                    with self.assertRaisesRegex(
                        RuntimeError, "PLATFORM_AUTHORITY_DIRTY"
                    ):
                        dev.port_request("packaging/spectranext/port.json")
            finally:
                os.chdir(previous)

    def test_accept_build_selects_explicit_unsafe_target(self) -> None:
        with mock.patch.object(dev, "lan_ip", return_value="10.2.3.4"):
            with mock.patch.object(dev.subprocess, "run") as run:
                dev.run_accept_build()
        argv = run.call_args.args[0]
        self.assertIn(dev.MAKE_PYTHON, argv)
        self.assertIn("COLLECTOR=10.2.3.4", argv)
        self.assertEqual(argv[-1], "accept-proof")

    def test_accept_collector_does_not_expire_during_operator_setup(self) -> None:
        args = dev.parser().parse_args(["accept-proof"])
        self.assertEqual(args.timeout, 86400)

    def test_accept_data_build_selects_bounded_target(self) -> None:
        with mock.patch.object(dev, "lan_ip", return_value="10.2.3.4"):
            with mock.patch.object(dev.subprocess, "run") as run:
                dev.run_accept_data_build()
        argv = run.call_args.args[0]
        self.assertIn(dev.MAKE_PYTHON, argv)
        self.assertIn("COLLECTOR=10.2.3.4", argv)
        self.assertEqual(argv[-1], "accept-data-proof")

    @unittest.skipUnless(os.name == "nt", "Windows launcher only")
    def test_windows_launcher_propagates_failure(self) -> None:
        result = subprocess.run(
            [
                "cmd.exe",
                "/d",
                "/c",
                str(MODULE_PATH.with_suffix(".cmd")),
                "definitely-not-a-command",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        self.assertEqual(result.returncode, 2)

    def test_accept_data_collector_waits_for_operator(self) -> None:
        args = dev.parser().parse_args(["accept-data-proof"])
        self.assertEqual(args.timeout, 86400)

    def test_tnfs_discovery_does_not_reuse_another_platform_binary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            tools = Path(temp_dir)
            linux = tools / "tnfsd" / dev.TNFSD_VERSION / "linux-x64"
            macos = tools / "tnfsd" / dev.TNFSD_VERSION / "macos-arm64"
            linux.mkdir(parents=True)
            (linux / "tnfsd").write_bytes(b"linux")
            with mock.patch.object(dev, "TOOLS", tools):
                with mock.patch.object(dev, "host_system", return_value="macos"):
                    with mock.patch.object(dev, "host_arch", return_value="arm64"):
                        with mock.patch.object(dev, "executable", return_value=None):
                            self.assertIsNone(dev.find_tnfsd())
                            macos.mkdir(parents=True)
                            expected = macos / "tnfsd"
                            expected.write_bytes(b"macos")
                            self.assertEqual(dev.find_tnfsd(), expected.resolve())


class DeployTests(unittest.TestCase):
    def test_deploy_can_isolate_a_consumer_serve_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            source = base / "proof.tap"
            default_serve = base / "serve"
            consumer_serve = base / "consumer-serve"
            source.write_bytes(b"consumer")
            consumer_serve.mkdir()
            with (
                mock.patch.object(dev, "SERVE", default_serve),
                mock.patch.object(dev, "find_ramfs", return_value=None),
            ):
                dev.deploy(str(source), "game.tap", None, str(consumer_serve))
            self.assertFalse(default_serve.exists())
            self.assertEqual(
                (consumer_serve / "game.tap").read_bytes(), b"consumer"
            )
            self.assertIn(
                "name=game.tap",
                (consumer_serve / "index.txt").read_text(encoding="ascii"),
            )

    def test_deploy_copies_serve_and_ramfs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            source = base / "proof.tap"
            serve = base / "serve"
            ramfs = base / "ramfs"
            source.write_bytes(b"tap-data")
            serve.mkdir()
            ramfs.mkdir()
            with mock.patch.object(dev, "SERVE", serve):
                dev.deploy(str(source), "app.tap", str(ramfs))
            self.assertEqual((serve / "app.tap").read_bytes(), b"tap-data")
            self.assertEqual((ramfs / "app.tap").read_bytes(), b"tap-data")
            self.assertEqual(
                (serve / "index.txt").read_text(encoding="ascii"),
                "type=file name=app.tap size=8\n",
            )

    def test_deploy_rejects_paths_and_preserves_outside_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            source = base / "proof.tap"
            serve = base / "serve"
            victim = base / "victim.tap"
            source.write_bytes(b"new-data")
            victim.write_bytes(b"keep-me")

            unsafe_names = (
                "../victim.tap",
                str(victim),
                "nested/app.tap",
                r"nested\app.tap",
                r"C:\escape.tap",
            )
            with mock.patch.object(dev, "SERVE", serve):
                for name in unsafe_names:
                    with self.subTest(name=name):
                        with self.assertRaisesRegex(RuntimeError, "single filename"):
                            dev.deploy(str(source), name)

            self.assertEqual(victim.read_bytes(), b"keep-me")
            self.assertFalse(serve.exists())

    @unittest.skipIf(os.name == "nt", "symlink creation may require privileges")
    def test_deploy_replaces_target_symlink_without_following_it(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            source = base / "proof.tap"
            serve = base / "serve"
            victim = base / "victim.tap"
            index_victim = base / "index-victim.txt"
            source.write_bytes(b"new-data")
            victim.write_bytes(b"keep-me")
            index_victim.write_text("keep-index", encoding="ascii")
            serve.mkdir()
            (serve / "app.tap").symlink_to(victim)
            (serve / "index.txt").symlink_to(index_victim)

            with mock.patch.object(dev, "SERVE", serve):
                with mock.patch.object(dev, "find_ramfs", return_value=None):
                    dev.deploy(str(source), "app.tap")

            self.assertEqual(victim.read_bytes(), b"keep-me")
            self.assertEqual(index_victim.read_text(encoding="ascii"), "keep-index")
            self.assertFalse((serve / "app.tap").is_symlink())
            self.assertFalse((serve / "index.txt").is_symlink())
            self.assertEqual((serve / "app.tap").read_bytes(), b"new-data")

    def test_http_index_is_regenerated_from_current_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "z.tap").write_bytes(b"123")
            (root / "a.txt").write_bytes(b"x")
            (root / "index.txt").write_text("stale", encoding="ascii")

            dev.write_http_index(root)

            self.assertEqual(
                (root / "index.txt").read_text(encoding="ascii"),
                "type=file name=a.txt size=1\ntype=file name=z.tap size=3\n",
            )

    def test_http_index_skips_names_the_listing_cannot_carry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "APP.tap").write_bytes(b"123")
            (root / ".DS_Store").write_bytes(b"x")
            (root / ".nojekyll").write_bytes(b"")
            (root / "index.html").write_text("<html></html>", encoding="ascii")
            (root / "my app.tap").write_bytes(b"x")
            (root / "a=b.tap").write_bytes(b"x")

            dev.write_http_index(root)

            self.assertEqual(
                (root / "index.txt").read_text(encoding="ascii"),
                "type=file name=APP.tap size=3\n",
            )

    def test_packaged_resource_index_is_kept_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "boot.zx").write_bytes(b"ZX")
            (root / "package.json").write_text("{}", encoding="ascii")
            listing = "type=file name=boot.zx size=2\ntype=file name=package.json size=2\n"
            (root / "index.txt").write_text(listing, encoding="ascii")

            index = dev.refresh_http_index(root)

            self.assertEqual(index, root / "index.txt")
            self.assertEqual(index.read_text(encoding="ascii"), listing)
            (root / "package.json").unlink()
            dev.refresh_http_index(root)
            self.assertEqual(
                index.read_text(encoding="ascii"), "type=file name=boot.zx size=2\n"
            )

    def test_direct_command_stages_and_verifies_the_resource(self) -> None:
        fixture_spec = importlib.util.spec_from_file_location(
            "spxn_test_direct_resource",
            Path(__file__).resolve().parent / "test_direct_resource.py",
        )
        fixture = importlib.util.module_from_spec(fixture_spec)
        fixture_spec.loader.exec_module(fixture)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir).resolve()
            (root / "packaging/spectranext").mkdir(parents=True)
            (root / "release").mkdir()
            (root / "packaging/spectranext/loading.scr").write_bytes(bytes(6912))
            (root / "release/APP.tap").write_bytes(fixture.program_tap(fixture.VAL_LOADER))
            (root / "release/APP.OVL").write_bytes(b"OVL")
            manifest = root / "packaging/spectranext/installer.json"
            manifest.write_text(json.dumps({
                "resource": "Sample", "stem": "APP", "version": "1.0.0",
                "minimum_firmware": "0.9-6fc153a3",
                "screen": {"source": "loading.scr"},
                "launch": {"tap": "APP.tap", "mode": "tape-compact"},
                "files": [
                    {"source": "../../release/APP.tap", "name": "APP.tap", "role": "TAPE"},
                    {"source": "../../release/APP.OVL", "name": "APP.OVL", "role": "OVLY"},
                ],
            }), encoding="utf-8")
            output = root / "build/spectranext-direct"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = dev.main(["direct", str(manifest), "--output", str(output)])
            self.assertEqual(code, 0, stdout.getvalue())
            self.assertTrue((output / "boot.zx").is_file())
            self.assertTrue((output / "package.json").is_file())
            self.assertIn("dev http --root", stdout.getvalue())
            # The packaged listing survives a development HTTP serve/deploy.
            listing = (output / "index.txt").read_bytes()
            dev.refresh_http_index(output)
            self.assertEqual((output / "index.txt").read_bytes(), listing)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    dev.main(["direct", str(manifest), "--output", str(output)]), 1
                )

    def test_deploy_name_must_be_listable(self) -> None:
        self.assertEqual(dev.safe_deploy_name("APP.tap"), "APP.tap")
        for value in ("my app.tap", "a=b.tap", ".hidden.tap"):
            with self.assertRaisesRegex(RuntimeError, "listed|single filename"):
                dev.safe_deploy_name(value)


if __name__ == "__main__":
    unittest.main()
