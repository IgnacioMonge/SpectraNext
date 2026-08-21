from __future__ import annotations

import importlib.util
import os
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
        self.assertIn("COLLECTOR=10.2.3.4", argv)
        self.assertEqual(argv[-1], "proof")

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

    def test_accept_build_selects_explicit_unsafe_target(self) -> None:
        with mock.patch.object(dev, "lan_ip", return_value="10.2.3.4"):
            with mock.patch.object(dev.subprocess, "run") as run:
                dev.run_accept_build()
        argv = run.call_args.args[0]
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
        self.assertIn("COLLECTOR=10.2.3.4", argv)
        self.assertEqual(argv[-1], "accept-data-proof")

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


if __name__ == "__main__":
    unittest.main()
