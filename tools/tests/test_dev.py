from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).resolve().parents[1] / "dev.py"
SPEC = importlib.util.spec_from_file_location("spxn_dev", MODULE_PATH)
assert SPEC and SPEC.loader
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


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
                with mock.patch.object(dev.subprocess, "Popen") as popen:
                    dev.launch_fusex(None, "48", 1337, None)
        argv = popen.call_args.args[0]
        self.assertEqual(argv[argv.index("--speed") + 1], "100")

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

    def test_port_commands_require_explicit_evidence_paths(self) -> None:
        request = dev.parser().parse_args(["port", "request"])
        self.assertEqual(request.manifest, "packaging/spectranext/port.json")
        check = dev.parser().parse_args(["port", "check", "port.json"])
        self.assertEqual(check.port_command, "check")
        run = dev.parser().parse_args(["port", "run", "port.json", "gate.json"])
        self.assertEqual(run.report, "gate.json")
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
                with mock.patch("builtins.print") as output:
                    dev.port_request("packaging/spectranext/port.json")
            finally:
                os.chdir(previous)
            rendered = "\n".join(
                " ".join(map(str, call.args)) for call in output.call_args_list
            )
            self.assertIn("state     : INTAKE", rendered)
            self.assertIn("port-manifest.example.json", rendered)
            self.assertFalse((consumer / "packaging").exists())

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


if __name__ == "__main__":
    unittest.main()
