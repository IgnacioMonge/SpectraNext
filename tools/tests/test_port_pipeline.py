from __future__ import annotations

import json
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import dev, port_pipeline


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ("git", *args),
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


class PortPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="spxn-port-")
        # The pipeline canonicalises the repository, so compare against the
        # resolved root: on macOS the temporary directory lives behind the
        # /var -> /private/var symlink.
        self.root = Path(self.temp.name).resolve()
        self.repo = self.root / "sample-app-spectranext"
        self.repo.mkdir()
        self.previous_cwd = Path.cwd()
        os.chdir(self.repo)
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.email", "test@example.invalid")
        git(self.repo, "config", "user.name", "Port Test")
        (self.repo / "platform").mkdir()
        (self.repo / "ui").mkdir()
        (self.repo / "assets").mkdir()
        (self.repo / "release").mkdir()
        (self.repo / "packaging/spectranext").mkdir(parents=True)
        (self.repo / "platform/backend.c").write_text(
            "int backend;\n", encoding="utf-8"
        )
        (self.repo / "ui/menu.c").write_text("int menu;\n", encoding="utf-8")
        (self.repo / ".gitignore").write_text("build/\n", encoding="utf-8")
        (self.repo / "assets/screen.scr").write_bytes(bytes(6912))
        (self.repo / "release/SAMPLE.tap").write_bytes(b"TAP")
        self.installer = self.repo / "packaging/spectranext/installer.json"
        self.installer.write_text(
            json.dumps(
                {
                    "resource": "Sample application",
                    "stem": "SAMPLE",
                    "version": "1.0.0",
                    "minimum_firmware": "0.9-6fc153a3",
                    "screen": {
                        "source": "../../assets/screen.scr",
                        "placement": "bottom",
                    },
                    "launch": {"tap": "SAMPLE.tap"},
                    "files": [
                        {
                            "source": "../../release/SAMPLE.tap",
                            "name": "SAMPLE.tap",
                            "role": "TAPE",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        self.manifest = self.repo / "packaging/spectranext/port.json"
        self.raw = {
            "schema": 2,
            "product": {
                "name": "Sample application",
                "slug": "sample-app",
                "stem": "SAMPLE",
            },
            "repository": {
                "path": "../..",
                "base": "main",
                "branch": "port/sample-app-spectranext",
                "worktree": "sample-app-spectranext",
            },
            "capabilities": {
                "network": True,
                "configuration": True,
                "mutable_storage": False,
                "clock": False,
            },
            "installer": {
                "manifest": "installer.json",
                "output": "../../build/public",
                "preview": "../../build/preview.png",
            },
            "allowed_changes": [
                "platform/**",
                "packaging/spectranext/**",
                "ui/**",
            ],
            "protected_changes": ["ui/**", "session/**", "protocol/**", "game/**"],
            "checks": {
                "host": [["tool", "host"]],
                "classic": [["tool", "classic"]],
                "spectranext": [["tool", "{spectranext}"]],
                "configuration": [["tool", "configuration"]],
                "network": [["tool", "network"]],
            },
            "artifacts": [{"path": "release/SAMPLE.tap", "role": "TAPE"}],
        }
        self.write_manifest()
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "baseline")
        git(self.repo, "switch", "-c", "port/sample-app-spectranext")

    def tearDown(self) -> None:
        os.chdir(self.previous_cwd)
        self.temp.cleanup()

    def write_manifest(self) -> None:
        self.manifest.write_text(json.dumps(self.raw), encoding="utf-8")

    def run_gate_evidence(self, spec):
        return port_pipeline.GateRun(
            port_pipeline._expected_gate_commands(spec),
            port_pipeline.authority_commit(),
            git(self.repo, "rev-parse", "HEAD"),
            git(self.repo, "rev-parse", spec.repository["base"]),
            port_pipeline.artifact_records(spec),
            port_pipeline._GATE_RUN_TOKEN,
        )

    def test_declared_seam_and_hardware_cases(self) -> None:
        (self.repo / "platform/backend.c").write_text(
            "int backend = 1;\n", encoding="utf-8"
        )
        spec = port_pipeline.load_manifest(self.manifest)
        self.assertEqual(port_pipeline.validate_seam(spec), ["platform/backend.c"])
        self.assertEqual(
            port_pipeline.required_hardware_cases(spec),
            [
                "resource-install",
                "launch",
                "configuration-save",
                "configuration-power-cycle",
                "update-preserves-configuration",
                "two-instance-session",
            ],
        )

    def test_explicit_session_preserves_default_hardware_cases(self):
        self.raw["network_mode"] = "session"
        self.write_manifest()
        cases = port_pipeline.required_hardware_cases(
            port_pipeline.load_manifest(self.manifest)
        )
        self.assertEqual(cases[-1], "two-instance-session")
        self.assertIn("configuration-power-cycle", cases)

    def test_network_mode_rejects_unknown_values_and_disabled_network(self):
        for value in (None, "", "other", False, [], {}):
            with self.subTest(value=value):
                self.raw["network_mode"] = value
                self.write_manifest()
                with self.assertRaisesRegex(port_pipeline.PortError, "network_mode"):
                    port_pipeline.load_manifest(self.manifest)
        for value in ("session", "wifi-management"):
            with self.subTest(disabled=value):
                self.raw["network_mode"] = value
                self.raw["capabilities"]["network"] = False
                self.write_manifest()
                with self.assertRaisesRegex(port_pipeline.PortError, "requires capabilities.network"):
                    port_pipeline.load_manifest(self.manifest)

    def test_network_mode_does_not_admit_other_manifest_fields(self):
        self.raw["network_mode"] = "wifi-management"
        self.raw["unknown"] = True
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "port manifest needs"):
            port_pipeline.load_manifest(self.manifest)

    def test_wifi_management_keeps_physical_cases_in_both_report_types(self):
        git(self.repo, "switch", "main")
        self.raw["network_mode"] = "wifi-management"
        self.write_manifest()
        git(self.repo, "add", "packaging/spectranext/port.json")
        git(self.repo, "commit", "-m", "declare network mode")
        spec = port_pipeline.load_manifest(self.manifest)
        expected = [
            "resource-install", "launch", "configuration-save",
            "configuration-power-cycle", "update-preserves-configuration",
            "wifi-scan", "wifi-join", "wifi-disconnect",
        ]
        self.assertEqual(port_pipeline.required_hardware_cases(spec), expected)
        with (
            patch.object(dev, "require_clean_port_authority", return_value="a" * 40),
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            dev.port_request(str(self.manifest))
        self.assertIn("LOCAL_TEST_AVAILABLE", output.getvalue())
        local = self.run_local_test(spec)
        self.assertEqual(local["results"], dict.fromkeys(expected, "PENDING"))
        git(self.repo, "switch", self.raw["repository"]["branch"])
        git(self.repo, "merge", "--ff-only", "main")
        gate = self.repo / "build/gate.json"
        hardware = self.repo / "build/hardware.json"
        port_pipeline.write_gate_report(spec, gate, self.run_gate_evidence(spec))
        port_pipeline.write_hardware_template(spec, gate, hardware)
        self.assertEqual(json.loads(hardware.read_text())["results"], local["results"])
        (self.repo / "ui/menu.c").write_text("int changed_menu;\n")
        with self.assertRaisesRegex(port_pipeline.PortError, "protected product code"):
            port_pipeline.validate_seam(spec)

    def local_spec(self):
        git(self.repo, "switch", "main")
        return port_pipeline.load_manifest(self.manifest)

    def run_local_test(self, spec, *, mutate=None):
        evidence = self.run_gate_evidence(spec)
        report = self.repo / "build/local-test.json"
        with (
            patch.object(port_pipeline, "authority_commit", return_value="a" * 40),
            patch.object(port_pipeline, "_execute_gate_commands", return_value=evidence) as gates,
            patch.object(port_pipeline, "_build_resource", side_effect=mutate) as builder,
            patch.object(port_pipeline, "validate_resource_identity") as identity,
        ):
            port_pipeline.local_test(spec, report, zx0="zx0", assembler="asm")
        gates.assert_called_once_with(spec)
        builder.assert_called_once_with(spec, zx0="zx0", assembler="asm")
        identity.assert_called_once_with(spec)
        return json.loads(report.read_text())

    def test_local_request_on_main_routes_without_validating_stale_outputs(self):
        self.local_spec()
        with (
            patch.object(dev, "require_clean_port_authority", return_value="a" * 40),
            patch.object(port_pipeline, "validate_resource_identity") as resource,
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            dev.port_request(str(self.manifest))
        self.assertIn("LOCAL_TEST_AVAILABLE", output.getvalue())
        self.assertIn("port local-test", output.getvalue())
        resource.assert_not_called()  # The next command rebuilds and validates it.

    def test_local_test_accepts_dirty_product_and_binds_all_sources_and_artifacts(self):
        spec = self.local_spec()
        (self.repo / "ui/menu.c").write_text("int changed_menu;\n")
        (self.repo / "new.c").write_text("int untracked;\n")
        (self.repo / "platform/backend.c").unlink()
        head = git(self.repo, "rev-parse", "HEAD")
        status = git(self.repo, "status", "--porcelain")
        report = self.run_local_test(spec)
        self.assertEqual(report["schema"], "spectranext-local-test-1")
        sources = {item["path"]: item for item in report["source_files"]}
        self.assertIn("new.c", sources)
        self.assertIsNone(sources["platform/backend.c"]["sha256"])
        self.assertNotIn("release/SAMPLE.tap", sources)
        self.assertEqual(report["artifacts"], port_pipeline.artifact_records(spec))
        self.assertEqual(report["commands"], port_pipeline._expected_gate_commands(spec))
        self.assertEqual(set(report["results"].values()), {"PENDING"})
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual(git(self.repo, "status", "--porcelain"), status)
        self.assertEqual(self.run_local_test(spec)["source_sha256"], report["source_sha256"])

    def test_local_test_binds_clean_pinned_submodule_and_checks_it_after_build(self):
        spec = self.local_spec()
        dependency = self.root / "dependency"
        dependency.mkdir()
        git(dependency, "init", "-b", "main")
        identity = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
        (dependency / "driver.inc").write_text("ret\n")
        git(dependency, "add", ".")
        git(dependency, *identity, "commit", "-m", "driver")
        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add",
            str(dependency), "lib/test driver")
        git(self.repo, "commit", "-m", "pin dependency")
        module = self.repo / "lib/test driver"
        source = module / "driver.inc"
        report = self.run_local_test(spec)
        records = {record["path"]: record for record in report["source_files"]}
        self.assertEqual(records["lib/test driver"]["gitlink"], git(module, "rev-parse", "HEAD"))
        self.assertEqual(len(records["lib/test driver/driver.inc"]["sha256"]), 64)

        original = source.read_bytes()
        with self.assertRaisesRegex(port_pipeline.PortError, "clean submodule"):
            self.run_local_test(spec, mutate=lambda *a, **kw: source.write_bytes(b"nop"))
        source.write_bytes(original)
        git(module, *identity, "commit", "--allow-empty", "-m", "different revision")
        with self.assertRaisesRegex(port_pipeline.PortError, "pinned commit"):
            port_pipeline._local_sources(spec)
        module.rename(self.root / "unmounted")
        with self.assertRaisesRegex(port_pipeline.PortError, "initialized submodule"):
            port_pipeline._local_sources(spec)

    def test_local_test_rejects_wrong_branch_and_changed_manifest(self):
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "integration branch"):
            port_pipeline.validate_local_checkout(spec)
        spec = self.local_spec()
        self.raw["checks"]["host"] = [["tool", "weaker"]]
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "integration-base authority"):
            port_pipeline.validate_local_checkout(port_pipeline.load_manifest(self.manifest))

    def test_local_test_rejects_mutations_during_build(self):
        spec = self.local_spec()
        for name in ("ui/menu.c", "new.c"):
            with self.subTest(name=name):
                def mutate(*args, **kwargs):
                    (self.repo / name).write_text("changed during build")
                with self.assertRaisesRegex(port_pipeline.PortError, "inputs changed"):
                    self.run_local_test(spec, mutate=mutate)
                self.assertFalse((self.repo / "build/local-test.json").exists())

    def test_local_test_runs_real_gate_commands_without_git_changes(self):
        self.local_spec()
        command = ["{python}", "-c", "print('local gate passed')"]
        for stage in self.raw["checks"]:
            self.raw["checks"][stage] = [command]
        self.write_manifest()
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "declare executable gates")
        spec = port_pipeline.load_manifest(self.manifest)
        (self.repo / "ui/menu.c").write_text("dirty product change")
        with (
            patch.object(port_pipeline, "authority_commit", return_value="a" * 40),
            patch.object(port_pipeline, "_build_resource"),
            patch.object(port_pipeline, "validate_resource_identity"),
        ):
            report_path = self.repo / "build/local.json"
            port_pipeline.local_test(spec, report_path, zx0="zx0", assembler="asm")
        report = json.loads(report_path.read_text())
        self.assertTrue(all(item["exit_code"] == 0 for item in report["commands"]))
        self.assertEqual(len(report["commands"]), len(self.raw["checks"]))

    def test_local_test_rejects_new_direct_emulator_runner(self):
        spec = self.local_spec()
        (self.repo / "run.sh").write_text("fuse --tape game.tap\n")
        with self.assertRaisesRegex(port_pipeline.PortError, "direct FuseX runner"):
            port_pipeline.validate_local_checkout(spec)

    def test_local_test_rejects_authority_change_before_report(self):
        spec = self.local_spec()
        evidence = self.run_gate_evidence(spec)
        with (
            patch.object(port_pipeline, "authority_commit", side_effect=["a" * 40, "b" * 40]),
            patch.object(port_pipeline, "_execute_gate_commands", return_value=evidence),
            patch.object(port_pipeline, "_build_resource"),
        ):
            with self.assertRaisesRegex(port_pipeline.PortError, "inputs changed"):
                port_pipeline.local_test(spec, self.repo / "build/local.json", zx0="zx0", assembler="asm")

    def test_local_test_tracks_artifact_changes_separately_from_sources(self):
        spec = self.local_spec()
        before = self.run_local_test(spec)
        def rebuild(*args, **kwargs):
            (self.repo / "release/SAMPLE.tap").write_bytes(b"NEW TAP")
        after = self.run_local_test(spec, mutate=rebuild)
        self.assertEqual(before["source_sha256"], after["source_sha256"])
        self.assertNotEqual(before["artifact_bundle_sha256"], after["artifact_bundle_sha256"])

    def test_local_report_cannot_be_used_by_release_hardware_or_handoff(self):
        spec = self.local_spec()
        report = self.run_local_test(spec)
        git(self.repo, "switch", "port/sample-app-spectranext")
        report_path = self.repo / "build/local-test.json"
        output = self.repo / "build/hardware.json"
        with self.assertRaisesRegex(port_pipeline.PortError, "schema"):
            port_pipeline.write_hardware_template(spec, report_path, output)
        with self.assertRaisesRegex(port_pipeline.PortError, "schema"):
            port_pipeline.write_handoff(spec, report_path, report_path, output)
        self.assertFalse(output.exists())

    def test_local_test_rejects_unsafe_report_paths_before_running_gates(self):
        spec = self.local_spec()
        for path in (self.root / "outside.json", self.repo / "ui/menu.c",
                     self.repo / "report.json", spec.installer_output / "package.json",
                     spec.installer_preview):
            with self.subTest(path=path), patch.object(port_pipeline, "_execute_gate_commands") as gates:
                with self.assertRaises(port_pipeline.PortError):
                    port_pipeline.local_test(spec, path, zx0="zx0", assembler="asm")
                gates.assert_not_called()

    def test_local_test_failure_keeps_report_absent(self):
        spec = self.local_spec()
        with (
            patch.object(port_pipeline, "authority_commit", return_value="a" * 40),
            patch.object(port_pipeline, "_execute_gate_commands", side_effect=port_pipeline.PortError("gate failed")),
            patch.object(port_pipeline, "_build_resource") as builder,
        ):
            with self.assertRaisesRegex(port_pipeline.PortError, "gate failed"):
                port_pipeline.local_test(spec, self.repo / "build/local-test.json", zx0="zx0", assembler="asm")
            builder.assert_not_called()
            self.assertFalse((self.repo / "build/local-test.json").exists())

    def test_protected_product_code_fails_even_if_allowed(self) -> None:
        (self.repo / "ui/menu.c").write_text("int menu = 1;\n", encoding="utf-8")
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "protected product code"):
            port_pipeline.validate_seam(spec)

    def test_path_outside_seam_fails(self) -> None:
        (self.repo / "README.md").write_text("changed\n", encoding="utf-8")
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(
            port_pipeline.PortError, "outside the declared seam"
        ):
            port_pipeline.validate_seam(spec)

    def test_consumer_direct_fusex_runner_fails(self) -> None:
        runner = self.repo / "packaging/spectranext/run-fusex.ps1"
        runner.write_text(
            "Start-Process 'FuseX.exe' -ArgumentList '--auto-load','--tape'\n",
            encoding="utf-8",
        )
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "direct FuseX runner"):
            port_pipeline.validate_seam(spec)

    def test_consumer_posix_fuse_runner_fails(self) -> None:
        runner = self.repo / "packaging/spectranext/run-emulator.sh"
        runner.write_text("fuse game.tap\n", encoding="utf-8")
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "direct FuseX runner"):
            port_pipeline.validate_seam(spec)

    def test_consumer_makefile_fusex_runner_fails(self) -> None:
        runner = self.repo / "packaging/spectranext/Makefile"
        runner.write_text("run:\n\tfusex game.tap\n", encoding="utf-8")
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "direct FuseX runner"):
            port_pipeline.validate_seam(spec)

    def test_consumer_comments_and_messages_are_not_runners(self) -> None:
        runner = self.repo / "platform/check.py"
        runner.write_text(
            '# FuseX is delegated to SpectraNext\n'
            'print("FuseX --auto-load --tape is handled externally")\n',
            encoding="utf-8",
        )
        spec = port_pipeline.load_manifest(self.manifest)
        self.assertEqual(port_pipeline.validate_seam(spec), ["platform/check.py"])

    def test_unchanged_classic_runner_does_not_block_makefile_edit(self) -> None:
        runner = self.repo / "platform/Makefile"
        git(self.repo, "switch", "main")
        runner.write_text("classic:\n\tfuse game.tap\n", encoding="utf-8")
        git(self.repo, "add", "platform/Makefile")
        git(self.repo, "commit", "-m", "existing Classic runner")
        git(self.repo, "switch", "port/sample-app-spectranext")
        git(self.repo, "merge", "--ff-only", "main")
        with runner.open("a", encoding="utf-8") as output:
            output.write("# FuseX runs through shared tooling for the port\nspectranext:\n\techo build\n")
        spec = port_pipeline.load_manifest(self.manifest)
        self.assertEqual(port_pipeline.validate_seam(spec), ["platform/Makefile"])

    def test_installer_cannot_lower_platform_firmware_floor(self) -> None:
        installer = json.loads(self.installer.read_text(encoding="utf-8"))
        installer["minimum_firmware"] = "0.8-c66d0eaf"
        self.installer.write_text(json.dumps(installer), encoding="utf-8")
        with self.assertRaisesRegex(port_pipeline.PortError, "older than platform minimum"):
            port_pipeline.load_manifest(self.manifest)

    def test_port_manifest_policy_is_pinned_to_integration_base(self) -> None:
        self.raw["protected_changes"] = ["nothing/**"]
        self.write_manifest()
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "manifest differs"):
            port_pipeline.validate_seam(spec)

    def test_manifest_may_not_launch_fusex_directly(self) -> None:
        self.raw["checks"]["spectranext"] = [["fuse.exe", "--auto-load"]]
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "may not launch FuseX"):
            port_pipeline.load_manifest(self.manifest)

    def test_manifest_may_not_hide_fusex_behind_a_shell(self) -> None:
        self.raw["checks"]["spectranext"] = [
            ["pwsh", "-Command", "Start-Process fuse.exe --auto-load --tape app.tap"]
        ]
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "may not launch FuseX"):
            port_pipeline.load_manifest(self.manifest)

    def test_port_check_rejects_an_existing_stale_resource(self) -> None:
        output = self.repo / "build/public"
        output.mkdir(parents=True)
        (output / "package.json").write_text("{}", encoding="utf-8")
        with patch.object(
            dev, "require_clean_port_authority", return_value="a" * 40
        ):
            with self.assertRaisesRegex(port_pipeline.PortError, "generated resource"):
                dev.port_check(str(self.manifest))

    def test_port_request_rejects_an_existing_stale_resource(self) -> None:
        output = self.repo / "build/public"
        output.mkdir(parents=True)
        (output / "package.json").write_text("{}", encoding="utf-8")
        with patch.object(
            dev, "require_clean_port_authority", return_value="a" * 40
        ):
            with self.assertRaisesRegex(port_pipeline.PortError, "generated resource"):
                dev.port_request(str(self.manifest))

    def test_resource_is_validated_after_the_installer_build(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        events: list[str] = []

        def build(*args, **kwargs):
            events.append("build")
            output = args[1]
            generated = output / "fresh.bin"
            generated.write_bytes(b"fresh")
            return [generated]

        def validate(candidate, output=None):
            self.assertIs(candidate, spec)
            self.assertIsNotNone(output)
            events.append("validate")

        with (
            patch.object(port_pipeline.build_installer, "build", side_effect=build),
            patch.object(
                port_pipeline,
                "validate_resource_identity",
                side_effect=validate,
            ),
        ):
            written = port_pipeline.build_resource(
                spec, zx0="zx0", assembler="asm"
            )
        self.assertEqual(events, ["build", "validate"])
        self.assertEqual(written, [self.repo / "build/public/fresh.bin"])
        self.assertEqual(written[0].read_bytes(), b"fresh")

    def test_run_gates_builds_before_hashing_declared_artifacts(self) -> None:
        # Installer outputs live under the ignored build/ tree and only exist
        # once this candidate's build has run (docs/port-manifest.example.json).
        self.raw["artifacts"].append({"path": "build/public/boot.zx", "role": "BOOT"})
        git(self.repo, "switch", "main")
        self.write_manifest()
        git(self.repo, "commit", "-am", "declare generated launcher artifact")
        git(self.repo, "branch", "-f", "port/sample-app-spectranext", "main")
        git(self.repo, "switch", "port/sample-app-spectranext")
        spec = port_pipeline.load_manifest(self.manifest)
        events: list[str] = []
        artifact = self.repo / "build/public/boot.zx"
        with self.assertRaisesRegex(port_pipeline.PortError, "missing port artifact"):
            port_pipeline.artifact_records(spec)

        def execute(candidate):
            events.append("gates")
            return port_pipeline.GateRun(
                port_pipeline._expected_gate_commands(candidate),
                "", "", "", [], port_pipeline._GATE_RUN_TOKEN,
            )

        def build():
            events.append("build")
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b"built by this candidate")

        with patch.object(port_pipeline, "_execute_gate_commands", side_effect=execute):
            run = port_pipeline.run_gates(spec, build=build)
        self.assertEqual(events, ["gates", "build"])
        built = [r for r in run.artifacts if r["path"] == "build/public/boot.zx"]
        self.assertEqual(len(built), 1)
        self.assertEqual(built[0]["size"], len(b"built by this candidate"))

    def test_run_requires_a_committed_candidate(self) -> None:
        (self.repo / "platform/backend.c").write_text(
            "int backend = 1;\n", encoding="utf-8"
        )
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "committed, clean"):
            port_pipeline.run_gates(spec)

    def test_manifest_allows_explicit_topology_but_rejects_open_seam(self) -> None:
        self.raw["repository"]["branch"] = "feature/custom-port"
        self.write_manifest()
        spec = port_pipeline.load_manifest(self.manifest)
        self.assertEqual(spec.repository["branch"], "feature/custom-port")
        self.raw["allowed_changes"] = ["**"]
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "whole repository"):
            port_pipeline.load_manifest(self.manifest)
        self.raw["allowed_changes"] = ["**/**"]
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "whole repository"):
            port_pipeline.load_manifest(self.manifest)

    def test_seam_rejects_frozen_commit_as_integration_base(self) -> None:
        self.raw["repository"]["base"] = git(self.repo, "rev-parse", "main")
        self.write_manifest()
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "integration branch"):
            port_pipeline.validate_seam(spec)

    def test_seam_rejects_port_that_does_not_contain_current_main(self) -> None:
        port_head = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "switch", "main")
        (self.repo / "platform/backend.c").write_text(
            "int backend = 2;\n", encoding="utf-8"
        )
        git(self.repo, "add", "platform/backend.c")
        git(self.repo, "commit", "-m", "advance main")
        git(self.repo, "switch", "port/sample-app-spectranext")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), port_head)
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "advanced outside"):
            port_pipeline.validate_seam(spec)

    def test_obsolete_text_scanner_schema_fails_explicitly(self) -> None:
        self.raw["schema"] = 1
        self.raw["forbidden_new_text"] = []
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "unsupported.*schema"):
            port_pipeline.load_manifest(self.manifest)

    def test_worktree_must_be_one_directory_name(self) -> None:
        self.raw["repository"]["worktree"] = "worktrees/sample"
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "one directory name"):
            port_pipeline.load_manifest(self.manifest)

    def test_pipeline_must_run_from_consumer_root(self) -> None:
        os.chdir(self.root)
        try:
            with self.assertRaisesRegex(
                port_pipeline.PortError, "consumer repository root"
            ):
                port_pipeline.load_manifest(self.manifest)
        finally:
            os.chdir(self.repo)

    def test_posix_globs_distinguish_one_segment_from_recursive(self) -> None:
        self.assertTrue(port_pipeline._matches("platform/file.c", ["platform/*"]))
        self.assertFalse(port_pipeline._matches("platform/sub/file.c", ["platform/*"]))
        self.assertTrue(port_pipeline._matches("platform/sub/file.c", ["platform/**"]))
        self.assertTrue(
            port_pipeline._matches("platform\\sub\\file.c", ["platform/**"])
        )

    def test_artifact_path_may_not_escape_consumer(self) -> None:
        self.raw["artifacts"][0]["path"] = "../../escaped.tap"
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "normalized path"):
            port_pipeline.load_manifest(self.manifest)

    def test_artifact_role_is_closed(self) -> None:
        self.raw["artifacts"][0]["role"] = "WHATEVER"
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "role must be one of"):
            port_pipeline.load_manifest(self.manifest)

    def test_installer_inputs_must_match_declared_artifacts(self) -> None:
        self.raw["artifacts"][0]["role"] = "DATA"
        self.write_manifest()
        with self.assertRaisesRegex(port_pipeline.PortError, "same role"):
            port_pipeline.load_manifest(self.manifest)

    def test_intake_allows_a_declared_payload_before_it_is_built(self) -> None:
        (self.repo / "release/SAMPLE.tap").unlink()
        spec = port_pipeline.load_manifest(self.manifest)
        self.assertEqual(spec.raw["artifacts"], self.raw["artifacts"])

    def test_missing_payload_still_fails_build_and_final_artifact_binding(self) -> None:
        (self.repo / "release/SAMPLE.tap").unlink()
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(
            port_pipeline.build_installer.BuildError, "source file does not exist"
        ):
            port_pipeline.build_installer.validate_inputs(spec.installer_manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "missing port artifact"):
            port_pipeline.artifact_records(spec)

    def test_installer_source_may_not_escape_consumer(self) -> None:
        outside = self.root / "outside.scr"
        outside.write_bytes(bytes(6912))
        installer = json.loads(self.installer.read_text(encoding="utf-8"))
        installer["screen"]["source"] = "../../../outside.scr"
        self.installer.write_text(json.dumps(installer), encoding="utf-8")
        with self.assertRaisesRegex(port_pipeline.PortError, "consumer repository"):
            port_pipeline.load_manifest(self.manifest)

    def test_gate_timeout_is_fail_closed(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        with (
            patch.object(port_pipeline, "validate_seam"),
            patch.object(port_pipeline, "_git", return_value=""),
            patch.object(port_pipeline, "authority_commit", return_value="a" * 40),
            patch.object(
                port_pipeline.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(["tool"], 600),
            ),
        ):
            with self.assertRaisesRegex(port_pipeline.PortError, "exceeded 600s"):
                port_pipeline.run_gates(spec)

    def test_identical_gate_commands_run_once_and_cover_each_stage(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        spec.raw["checks"]["configuration"] = spec.raw["checks"]["host"]
        with (
            patch.object(port_pipeline, "validate_seam"),
            patch.object(port_pipeline, "_git", return_value=""),
            patch.object(port_pipeline, "authority_commit", return_value="a" * 40),
            patch.object(port_pipeline.subprocess, "run") as run,
        ):
            results = port_pipeline.run_gates(spec).commands
        self.assertEqual(run.call_count, 4)
        self.assertEqual(
            {item["stage"] for item in results},
            {"host", "classic", "spectranext", "configuration", "network"},
        )
        reused = [item for item in results if item["stage"] == "configuration"]
        self.assertEqual(reused[0]["reused_from"], "host")

    def test_gate_expansion_exposes_the_current_python_for_shared_tools(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        expanded = port_pipeline._expand(
            spec, "{python}|{spectranext}|{repo}"
        ).split("|")
        self.assertTrue(Path(expanded[0]).is_file())
        self.assertEqual(Path(expanded[1]), Path(port_pipeline.__file__).parents[1])
        self.assertEqual(Path(expanded[2]), self.repo)

    def test_intake_rejects_invalid_installer_placement(self) -> None:
        installer = json.loads(self.installer.read_text(encoding="utf-8"))
        installer["screen"]["placement"] = "middle"
        self.installer.write_text(json.dumps(installer), encoding="utf-8")
        with self.assertRaisesRegex(port_pipeline.PortError, "top.*bottom"):
            port_pipeline.load_manifest(self.manifest)

    def test_artifact_report_binds_bytes_and_hardware_template(self) -> None:
        artifact = self.repo / "release/SAMPLE.tap"
        spec = port_pipeline.load_manifest(self.manifest)
        records = port_pipeline.artifact_records(spec)
        commands = self.run_gate_evidence(spec)
        gate_path = self.repo / "build/gate.json"
        port_pipeline.write_gate_report(spec, gate_path, commands)
        gate = json.loads(gate_path.read_text(encoding="utf-8"))
        self.assertEqual(gate["authority_commit"], port_pipeline.authority_commit())
        hardware_path = self.repo / "build/hardware.json"
        port_pipeline.write_hardware_template(spec, gate_path, hardware_path)
        hardware = json.loads(hardware_path.read_text(encoding="utf-8"))
        self.assertEqual(hardware["authority_commit"], gate["authority_commit"])
        self.assertEqual(hardware["minimum_firmware"], "0.9-6fc153a3")
        self.assertEqual(hardware["resource_install"]["source_slot"], 2)
        self.assertEqual(hardware["resource_install"]["destination_slot"], 0)
        self.assertIn("--slot 2", hardware["resource_install"]["serve"])
        self.assertEqual(
            hardware["resource_install"]["spectrum"],
            [
                "%umount 2",
                '%mount 2, "tnfs://<host-ip>/"',
                "%fs 2",
                '%load "boot.zx"',
            ],
        )
        self.assertEqual(
            hardware["artifact_bundle_sha256"],
            port_pipeline.artifact_bundle_sha256(records),
        )
        self.assertTrue(
            all(value == "PENDING" for value in hardware["results"].values())
        )
        with patch.object(port_pipeline, "authority_commit", return_value="0" * 40):
            with self.assertRaisesRegex(port_pipeline.PortError, "authority"):
                port_pipeline.write_hardware_template(
                    spec, gate_path, hardware_path
                )
        artifact.write_bytes(b"CHANGED")
        with self.assertRaisesRegex(port_pipeline.PortError, "current artifacts"):
            port_pipeline.write_hardware_template(spec, gate_path, hardware_path)

    def test_gate_report_rejects_forged_command_evidence(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        run = self.run_gate_evidence(spec)
        run.commands[0] = {
            "stage": "host",
            "argv": ["true"],
            "status": "PASS",
            "exit_code": 0,
            "duration_ms": 0,
        }
        gate_path = self.repo / "build/gate.json"
        with self.assertRaisesRegex(port_pipeline.PortError, "do not match"):
            port_pipeline.write_gate_report(
                spec, gate_path, run
            )

    def test_gate_report_rejects_evidence_from_an_earlier_commit(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        run = self.run_gate_evidence(spec)
        (self.repo / "platform/backend.c").write_text("int backend = 2;\n")
        git(self.repo, "add", "platform/backend.c")
        git(self.repo, "commit", "-m", "advance candidate")
        with self.assertRaisesRegex(port_pipeline.PortError, "current inputs"):
            port_pipeline.write_gate_report(spec, self.repo / "build/gate.json", run)

    def test_report_outputs_cannot_overwrite_tracked_or_input_files(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        run = self.run_gate_evidence(spec)
        for output in (
            self.repo / "ui/menu.c",
            self.manifest,
            self.repo / "release/SAMPLE.tap",
            spec.installer_output / "package.json",
        ):
            with self.subTest(output=output):
                before = output.read_bytes() if output.exists() else None
                with self.assertRaisesRegex(
                    port_pipeline.PortError, "must not overwrite"
                ):
                    port_pipeline.write_gate_report(spec, output, run)
                if before is not None:
                    self.assertEqual(output.read_bytes(), before)

    def test_hardware_template_requires_clean_valid_seam(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        run = self.run_gate_evidence(spec)
        gate_path = self.repo / "build/gate.json"
        hardware_path = self.repo / "build/hardware.json"
        port_pipeline.write_gate_report(spec, gate_path, run)
        (self.repo / "platform/backend.c").write_text(
            "int backend = 2;\n", encoding="utf-8"
        )
        with self.assertRaisesRegex(port_pipeline.PortError, "clean product"):
            port_pipeline.write_hardware_template(
                spec, gate_path, hardware_path
            )

    def test_authority_must_be_clean_for_consumer_work(self) -> None:
        with patch.object(
            port_pipeline, "_authority_git", return_value=" M tools/x"
        ) as authority_git:
            with self.assertRaisesRegex(port_pipeline.PortError, "clean SpectraNext"):
                port_pipeline.authority_commit(require_clean=True)
        authority_git.assert_called_once_with(
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "AGENTS.md",
            "docs",
            "driver",
            "tools",
        )

    def test_handoff_requires_matching_passed_hardware_and_upstream(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        commands = self.run_gate_evidence(spec)
        gate_path = self.repo / "build/gate.json"
        hardware_path = self.repo / "build/hardware.json"
        handoff_path = self.repo / "build/handoff.json"
        port_pipeline.write_gate_report(spec, gate_path, commands)
        port_pipeline.write_hardware_template(spec, gate_path, hardware_path)
        hardware = json.loads(hardware_path.read_text(encoding="utf-8"))
        hardware["firmware"] = "1.5-540277fd"
        hardware["results"] = {case: "PASS" for case in hardware["results"]}
        hardware_path.write_text(json.dumps(hardware), encoding="utf-8")
        remote = self.root / "remote.git"
        subprocess.run(
            ("git", "init", "--bare", str(remote)), check=True, capture_output=True
        )
        git(self.repo, "remote", "add", "origin", str(remote))
        git(self.repo, "push", "-u", "origin", "main")
        git(self.repo, "push", "-u", "origin", "port/sample-app-spectranext")
        port_pipeline.write_handoff(spec, gate_path, hardware_path, handoff_path)
        handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
        self.assertEqual(handoff["status"], "PASS")
        self.assertEqual(
            handoff["repository"]["commit"], git(self.repo, "rev-parse", "HEAD")
        )
        self.assertEqual(
            handoff["authority"]["commit"], port_pipeline.authority_commit()
        )
        self.assertEqual(handoff["repository"]["base_upstream"], "origin/main")

    def test_handoff_rejects_integration_base_diverged_from_upstream(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        run = self.run_gate_evidence(spec)
        gate_path = self.repo / "build/gate.json"
        hardware_path = self.repo / "build/hardware.json"
        handoff_path = self.repo / "build/handoff.json"
        port_pipeline.write_gate_report(spec, gate_path, run)
        port_pipeline.write_hardware_template(spec, gate_path, hardware_path)
        hardware = json.loads(hardware_path.read_text(encoding="utf-8"))
        hardware["firmware"] = "0.9-6fc153a3"
        hardware["results"] = {case: "PASS" for case in hardware["results"]}
        hardware_path.write_text(json.dumps(hardware), encoding="utf-8")
        remote = self.root / "remote.git"
        subprocess.run(
            ("git", "init", "--bare", str(remote)), check=True, capture_output=True
        )
        git(self.repo, "remote", "add", "origin", str(remote))
        git(self.repo, "push", "-u", "origin", "main")
        git(self.repo, "push", "-u", "origin", "port/sample-app-spectranext")
        remote_main = git(
            self.repo,
            "commit-tree",
            git(self.repo, "write-tree"),
            "-p",
            git(self.repo, "rev-parse", "main"),
            "-m",
            "remote main advanced",
        )
        git(self.repo, "update-ref", "refs/remotes/origin/main", remote_main)
        with self.assertRaisesRegex(port_pipeline.PortError, "does not match"):
            port_pipeline.write_handoff(
                spec, gate_path, hardware_path, handoff_path
            )

    def test_handoff_rejects_firmware_older_than_installer_minimum(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        commands = self.run_gate_evidence(spec)
        gate_path = self.repo / "build/gate.json"
        hardware_path = self.repo / "build/hardware.json"
        handoff_path = self.repo / "build/handoff.json"
        port_pipeline.write_gate_report(spec, gate_path, commands)
        port_pipeline.write_hardware_template(spec, gate_path, hardware_path)
        hardware = json.loads(hardware_path.read_text(encoding="utf-8"))
        hardware["results"] = {case: "PASS" for case in hardware["results"]}
        for firmware, error in (
            ("0.8-c66d0eaf", "older than"),
            ("0.9-0881254b", "unverified firmware build"),
            ("0.9-deadbeef", "unverified firmware build"),
            ("1.5-deadbeef", "unverified firmware build"),
            ("0.9", "unverified firmware build"),
        ):
            with self.subTest(firmware=firmware):
                hardware["firmware"] = firmware
                hardware_path.write_text(json.dumps(hardware), encoding="utf-8")
                with self.assertRaisesRegex(port_pipeline.PortError, error):
                    port_pipeline.write_handoff(spec, gate_path, hardware_path, handoff_path)

    def test_reports_must_stay_in_consumer_repository(self) -> None:
        spec = port_pipeline.load_manifest(self.manifest)
        with self.assertRaisesRegex(port_pipeline.PortError, "consumer repository"):
            port_pipeline.write_gate_report(spec, self.root / "gate.json", [])


class FusexInvocationTests(unittest.TestCase):
    def test_commands_and_scripts_distinguish_calls_from_prose(self) -> None:
        for script in (
            "fuse game.tap", "@fuse.exe game.tap", "exec fusex game.tap",
            "Start-Process 'FuseX.exe' -ArgumentList '--auto-load','--tape'",
            '& "C:/Program Files/FuseX/fuse.exe" game.tap',
            "echo build; fusex game.tap",
        ):
            with self.subTest(script=script):
                self.assertTrue(port_pipeline._fusex_calls(script))
        for script in (
            "# FuseX is external", 'echo "FuseX --auto-load --tape"',
            'echo "example; fusex game.tap"', "REM fuse game.tap",
            "python tools/dev.py fusex-test game.tap --expect PASS",
        ):
            with self.subTest(script=script):
                self.assertFalse(port_pipeline._fusex_calls(script))
        self.assertFalse(port_pipeline._launches_fusex(["echo", "FuseX"]))
        self.assertTrue(port_pipeline._launches_fusex(["pwsh", "-Command", "Start-Process fuse.exe"]))
        for script in (
            'subprocess.run(["fusex", "game.tap"])',
            'subprocess.Popen(\n    ["fuse.exe", "game.tap"]\n)',
            'subprocess.run(args=["fuse", "game.tap"])',
            'os.system("fuse game.tap")',
        ):
            with self.subTest(script=script):
                self.assertTrue(port_pipeline._fusex_calls(script, python=True))
        self.assertFalse(port_pipeline._fusex_calls(
            '# subprocess.run(["fuse"])\nprint("FuseX")\n'
            'subprocess.run(["echo", "FuseX"])', python=True,
        ))


if __name__ == "__main__":
    unittest.main()
