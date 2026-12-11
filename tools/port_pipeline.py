#!/usr/bin/env python3
"""Fail-closed orchestration for porting one ZX application to Spectranext."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

try:
    from tools import build_installer, installer_package
except ImportError:  # Direct execution from tools/.
    import build_installer  # type: ignore[no-redef]
    import installer_package  # type: ignore[no-redef]


SCHEMA = 2
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
COMMAND_TIMEOUT_SECONDS = 600
ARTIFACT_ROLES = {
    "TAPE",
    "OVLY",
    "DATA",
    "BOOT",
    "MANIFEST",
    "PKG",
    "SCR",
    "ZX",
}
BASE_HARDWARE_CASES = (
    "resource-install",
    "launch",
)
BASE_CHECK_STAGES = ("host", "classic", "spectranext")
NETWORK_HARDWARE_CASES = {
    "session": ("two-instance-session",),
    "wifi-management": ("wifi-scan", "wifi-join", "wifi-disconnect"),
}
CAPABILITY_HARDWARE_CASES = {
    "configuration": (
        "configuration-save",
        "configuration-power-cycle",
        "update-preserves-configuration",
    ),
    "mutable_storage": ("storage-save-load", "storage-power-cycle"),
    "network": NETWORK_HARDWARE_CASES["session"],
    "clock": ("clock-source",),
}
CAPABILITY_CHECK_STAGES = tuple(CAPABILITY_HARDWARE_CASES)
SCRIPT_SUFFIXES = {".bat", ".cmd", ".mk", ".ps1", ".py", ".sh"}
SCRIPT_NAMES = {"makefile", "gnumakefile"}
AUTHORITY_ROOT = Path(__file__).resolve().parents[1]


class PortError(RuntimeError):
    """Invalid port manifest, violated gate, or failed pipeline operation."""


@dataclass(frozen=True)
class PortSpec:
    manifest: Path
    raw: dict[str, Any]
    repo: Path
    installer_manifest: Path
    installer_output: Path
    installer_preview: Path
    minimum_firmware: str

    @property
    def product(self) -> dict[str, str]:
        return self.raw["product"]

    @property
    def repository(self) -> dict[str, str]:
        return self.raw["repository"]


@dataclass(frozen=True)
class GateRun:
    commands: list[dict[str, object]]
    authority_commit: str | None
    commit: str | None
    base_commit: str | None
    artifacts: list[dict[str, object]] | None
    _token: object


_GATE_RUN_TOKEN = object()


def _launches_fusex(argv: list[str]) -> bool:
    if not argv:
        return False
    executable = argv[0].strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
    executable = executable.removesuffix(".exe").lstrip("@-")
    if executable in {"fuse", "fusex"}:
        return True
    if executable in {"call", "exec", "start-process"}:
        rest = argv[1:]
        if rest and rest[0].lower() == "-filepath":
            rest = rest[1:]
        return _launches_fusex(rest)
    if executable in {"sh", "bash", "cmd", "pwsh", "powershell", "python", "python3"}:
        for index, arg in enumerate(argv[1:], 1):
            if arg.lower() in {"-c", "/c", "-command"} and index + 1 < len(argv):
                script = argv[index + 1].strip("\"'")
                return bool(_fusex_calls(script, python=executable.startswith("python")))
    return False


def _fusex_calls(text: str, *, python: bool = False) -> set[str]:
    """Find literal process invocations; comments and ordinary strings are not calls."""
    calls: set[str] = set()
    if python:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return calls  # Syntax validation belongs to the consumer's host gate.
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name not in {"run", "Popen", "call", "check_call", "check_output", "system", "popen"}:
                continue
            argument = node.args[0] if node.args else next(
                (kw.value for kw in node.keywords if kw.arg == "args"), None
            )
            try:
                value = ast.literal_eval(argument)
            except (ValueError, TypeError):
                continue
            if isinstance(value, str):
                detected = bool(_fusex_calls(value))
            else:
                detected = isinstance(value, (list, tuple)) and all(
                    isinstance(arg, str) for arg in value
                ) and _launches_fusex(list(value))
            if detected:
                calls.add(ast.dump(node))
        return calls
    text = re.sub(r"[\\`^]\r?\n", " ", text)
    for line in text.splitlines():
        lexer = shlex.shlex(line, posix=False, punctuation_chars=";&|")
        lexer.whitespace_split = True
        command: list[str] = []
        try:
            tokens = list(lexer)
        except ValueError:
            continue
        for token in [*tokens, ";"]:
            if set(token) <= set(";&|"):
                if _launches_fusex(command):
                    calls.add(repr(command))
                command = []
            else:
                command.append(token)
    return calls


def _object(value: object, name: str, keys: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        raise PortError(f"{name} needs exactly {sorted(keys)!r}")
    return value


def _strings(value: object, name: str, *, nonempty: bool = False) -> list[str]:
    if not isinstance(value, list) or (nonempty and not value):
        raise PortError(f"{name} must be a{' non-empty' if nonempty else ''} list")
    if not all(isinstance(item, str) and item for item in value):
        raise PortError(f"{name} entries must be non-empty strings")
    return value


def _relative(base: Path, value: object, name: str) -> Path:
    if not isinstance(value, str) or not value:
        raise PortError(f"{name} must be a non-empty path")
    return (base / value).resolve()


def _inside(root: Path, path: Path, name: str, *, allow_root: bool = False) -> Path:
    if path != root and root not in path.parents:
        raise PortError(f"{name} must stay inside the consumer repository: {path}")
    if path == root and not allow_root:
        raise PortError(f"{name} may not be the consumer repository root")
    return path


def _installer_source_paths(
    manifest_path: Path, manifest: dict[str, Any]
) -> list[Path]:
    values: list[str] = []
    screen = manifest.get("screen")
    if isinstance(screen, dict) and isinstance(screen.get("source"), str):
        values.append(screen["source"])
    version = manifest.get("version")
    if isinstance(version, dict) and isinstance(version.get("source"), str):
        values.append(version["source"])
    files = manifest.get("files")
    if isinstance(files, list):
        values.extend(
            item["source"]
            for item in files
            if isinstance(item, dict) and isinstance(item.get("source"), str)
        )
    return [
        _relative(manifest_path.parent, value, "installer source") for value in values
    ]


def _consumer_path(repo: Path, value: str, name: str) -> tuple[str, Path]:
    if Path(value).is_absolute():
        raise PortError(f"{name} must be relative to the consumer repository")
    normalized = _normalize_git_path(value, name)
    return normalized, _inside(repo, (repo / normalized).resolve(), name)


def load_manifest(path: Path) -> PortSpec:
    path = path.resolve()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PortError(f"cannot read port manifest {path}: {error}") from error
    required = {
        "schema",
        "product",
        "repository",
        "capabilities",
        "installer",
        "allowed_changes",
        "protected_changes",
        "checks",
        "artifacts",
    }
    if not isinstance(raw, dict):
        raise PortError("port manifest must be a JSON object")
    if raw.get("schema") != SCHEMA:
        raise PortError(f"unsupported port manifest schema: {raw.get('schema')!r}")
    if set(raw) not in (required, required | {"network_mode"}):
        raise PortError(
            f"port manifest needs {sorted(required)!r} and optional network_mode"
        )

    product = _object(raw["product"], "product", {"name", "slug", "stem"})
    if not isinstance(product["name"], str) or not product["name"].strip():
        raise PortError("product.name must be non-empty")
    if (
        not isinstance(product["slug"], str)
        or SLUG_RE.fullmatch(product["slug"]) is None
    ):
        raise PortError("product.slug must be lowercase words separated by hyphens")
    if (
        not isinstance(product["stem"], str)
        or build_installer.STEM_RE.fullmatch(product["stem"]) is None
    ):
        raise PortError("product.stem must be 1..8 uppercase filesystem characters")

    repository = _object(
        raw["repository"],
        "repository",
        {"path", "base", "branch", "worktree"},
    )
    for key in repository:
        if not isinstance(repository[key], str) or not repository[key]:
            raise PortError(f"repository.{key} must be a non-empty string")
    if any(char.isspace() for char in repository["branch"]):
        raise PortError("repository.branch may not contain whitespace")
    if Path(repository["worktree"]).name != repository["worktree"]:
        raise PortError("repository.worktree must be one directory name")

    capabilities = _object(
        raw["capabilities"],
        "capabilities",
        set(CAPABILITY_CHECK_STAGES),
    )
    if not all(type(value) is bool for value in capabilities.values()):
        raise PortError("capabilities values must be booleans")
    network_mode = raw.get("network_mode", "session")
    if not isinstance(network_mode, str) or network_mode not in NETWORK_HARDWARE_CASES:
        raise PortError("network_mode must be session or wifi-management")
    if "network_mode" in raw and not capabilities["network"]:
        raise PortError("network_mode requires capabilities.network")

    installer = _object(
        raw["installer"], "installer", {"manifest", "output", "preview"}
    )
    base = path.parent
    repo = _relative(base, repository["path"], "repository.path")
    if not (repo / ".git").exists():
        raise PortError(f"repository.path is not a Git worktree: {repo}")
    if Path.cwd().resolve() != repo:
        raise PortError(
            f"run the port pipeline from the consumer repository root: {repo}"
        )
    installer_manifest = _relative(base, installer["manifest"], "installer.manifest")
    installer_output = _relative(base, installer["output"], "installer.output")
    installer_preview = _relative(base, installer["preview"], "installer.preview")
    _inside(repo, path, "port manifest")
    _inside(repo, installer_manifest, "installer.manifest")
    _inside(repo, installer_output, "installer.output")
    _inside(repo, installer_preview, "installer.preview")
    try:
        installer_raw = build_installer.load_manifest(installer_manifest)
    except build_installer.BuildError as error:
        raise PortError(str(error)) from error
    for source in _installer_source_paths(installer_manifest, installer_raw):
        _inside(repo, source, "installer source")
    try:
        installer_metadata = build_installer.validate_metadata(installer_manifest)
    except build_installer.BuildError as error:
        raise PortError(str(error)) from error
    if installer_metadata.manifest["stem"] != product["stem"]:
        raise PortError("port and installer stems differ")
    allowed = _strings(raw["allowed_changes"], "allowed_changes", nonempty=True)
    protected = _strings(raw["protected_changes"], "protected_changes", nonempty=True)
    normalized_allowed = [pattern.replace("\\", "/") for pattern in allowed]
    for pattern in normalized_allowed:
        parts = pattern.split("/")
        if pattern in {"*", "**", "**/*"} or (
            "**" in parts and set(parts) <= {"*", "**"}
        ):
            raise PortError("allowed_changes may not allow the whole repository")
    for pattern in allowed + protected:
        _glob_regex(pattern)
    required_stages = set(BASE_CHECK_STAGES)
    required_stages.update(
        stage for stage in CAPABILITY_CHECK_STAGES if capabilities[stage]
    )
    checks = _object(raw["checks"], "checks", required_stages)
    for stage, commands in checks.items():
        if not isinstance(commands, list) or not commands:
            raise PortError(f"checks.{stage} must contain at least one command")
        for command in commands:
            if (
                not isinstance(command, list)
                or not command
                or not all(isinstance(arg, str) and arg for arg in command)
            ):
                raise PortError(f"checks.{stage} commands must be non-empty argv lists")
            if _launches_fusex(command):
                raise PortError(
                    "consumer checks may not launch FuseX directly; use "
                    "{spectranext}/tools/dev.py fusex-test"
                )

    artifacts = raw["artifacts"]
    if not isinstance(artifacts, list) or not artifacts:
        raise PortError("artifacts must be a non-empty list")
    seen_paths: set[str] = set()
    artifact_roles: dict[str, str] = {}
    for index, item in enumerate(artifacts):
        entry = _object(item, f"artifacts[{index}]", {"path", "role"})
        if not all(isinstance(entry[key], str) and entry[key] for key in entry):
            raise PortError(f"artifacts[{index}] values must be non-empty strings")
        normalized, _ = _consumer_path(repo, entry["path"], f"artifacts[{index}].path")
        path_key = normalized.casefold()
        if path_key in seen_paths:
            raise PortError(f"duplicate artifact path: {entry['path']}")
        if entry["role"] not in ARTIFACT_ROLES:
            raise PortError(
                f"artifacts[{index}].role must be one of {sorted(ARTIFACT_ROLES)!r}"
            )
        seen_paths.add(path_key)
        artifact_roles[path_key] = entry["role"]

    for index, item in enumerate(installer_metadata.manifest["files"]):
        source = _relative(
            installer_manifest.parent,
            item["source"],
            f"installer.files[{index}].source",
        )
        source_key = source.relative_to(repo).as_posix().casefold()
        if artifact_roles.get(source_key) != item["role"]:
            raise PortError(
                "each installer input must be a declared artifact with the same role: "
                f"{source.relative_to(repo).as_posix()} ({item['role']})"
            )

    return PortSpec(
        path,
        raw,
        repo,
        installer_manifest,
        installer_output,
        installer_preview,
        installer_metadata.manifest["minimum_firmware"],
    )


def _run_git(root: Path, label: str, *args: str) -> str:
    try:
        result = subprocess.run(
            ("git", *args),
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        raise PortError(
            f"{label}git {' '.join(args)} failed: {detail.strip()}"
        ) from error
    return result.stdout.strip()


def _git(spec: PortSpec, *args: str) -> str:
    return _run_git(spec.repo, "", *args)


def _authority_git(*args: str) -> str:
    return _run_git(AUTHORITY_ROOT, "SpectraNext ", *args)


def authority_commit(*, require_clean: bool = False) -> str:
    if require_clean and _authority_git(
        "status",
        "--porcelain",
        "--untracked-files=all",
        "--",
        "AGENTS.md",
        "docs",
        "driver",
        "tools",
    ):
        raise PortError(
            "PLATFORM_AUTHORITY_DIRTY: consumer port requires a committed, "
            "clean SpectraNext authority; consumer work may not modify the "
            "backend or canon. Finish and commit the current platform change, "
            "or use a clean authority checkout."
        )
    return _authority_git("rev-parse", "HEAD")


def _normalize_git_path(value: str, name: str) -> str:
    normalized = value.replace("\\", "/")
    parts = normalized.split("/")
    if normalized.startswith("/") or any(part in {"", ".", ".."} for part in parts):
        raise PortError(f"{name} must be a relative normalized path: {value!r}")
    return normalized


def _glob_regex(pattern: str) -> re.Pattern[str]:
    pattern = _normalize_git_path(pattern, "path pattern")
    output = ["^"]
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "*":
            if index + 1 < len(pattern) and pattern[index + 1] == "*":
                output.append(".*")
                index += 2
            else:
                output.append("[^/]*")
                index += 1
        elif char == "?":
            output.append("[^/]")
            index += 1
        else:
            output.append(re.escape(char))
            index += 1
    output.append("$")
    return re.compile("".join(output))


def _matches(path: str, patterns: Iterable[str]) -> bool:
    normalized = _normalize_git_path(path, "Git path")
    return any(_glob_regex(pattern).fullmatch(normalized) for pattern in patterns)


def changed_paths(spec: PortSpec) -> list[str]:
    base = spec.repository["base"]
    _git(spec, "rev-parse", "--verify", f"{base}^{{commit}}")
    tracked = _git(spec, "diff", "--name-only", base, "--").splitlines()
    untracked = _git(spec, "ls-files", "--others", "--exclude-standard").splitlines()
    return sorted(set(filter(None, tracked + untracked)))


def validate_manifest_authority(spec: PortSpec) -> None:
    """Bind the complete port contract to the copy committed on the base branch."""
    try:
        relative = spec.manifest.relative_to(spec.repo).as_posix()
    except ValueError as error:
        raise PortError("port manifest must stay inside the consumer") from error
    base = spec.repository["base"]
    try:
        raw = json.loads(_git(spec, "show", f"{base}:{relative}"))
    except (PortError, json.JSONDecodeError) as error:
        raise PortError(
            "port manifest must be committed unchanged on the integration "
            "base before creating the port branch"
        ) from error
    if raw != spec.raw:
        raise PortError(
            "port manifest differs from the integration-base authority; "
            "change the intake contract on the base before port work"
        )


def validate_integration_base(spec: PortSpec) -> str:
    """Bind the port to the live local branch it will eventually join."""
    base = spec.repository["base"]
    symbolic = _git(spec, "rev-parse", "--symbolic-full-name", "--verify", base)
    if not symbolic.startswith("refs/heads/"):
        raise PortError(
            "repository.base must name the local integration branch, not a "
            "commit or remote-tracking ref"
        )
    if symbolic == f"refs/heads/{spec.repository['branch']}":
        raise PortError("repository.base and repository.branch must differ")
    base_commit = _git(spec, "rev-parse", base)
    if _git(spec, "merge-base", base, "HEAD") != base_commit:
        raise PortError(
            f"integration branch {base!r} advanced outside the port; "
            "incorporate it before continuing"
        )
    return base_commit


def validate_seam(spec: PortSpec) -> list[str]:
    branch = _git(spec, "branch", "--show-current")
    if branch != spec.repository["branch"]:
        raise PortError(
            f"current branch {branch!r} is not {spec.repository['branch']!r}"
        )
    if spec.repo.name != spec.repository["worktree"]:
        raise PortError(
            f"worktree directory must be {spec.repository['worktree']!r}, got {spec.repo.name!r}"
        )
    validate_integration_base(spec)
    validate_manifest_authority(spec)
    paths = changed_paths(spec)
    protected = [
        path for path in paths if _matches(path, spec.raw["protected_changes"])
    ]
    if protected:
        raise PortError("port changes protected product code: " + ", ".join(protected))
    outside = [
        path for path in paths if not _matches(path, spec.raw["allowed_changes"])
    ]
    if outside:
        raise PortError(
            "port changes paths outside the declared seam: " + ", ".join(outside)
        )
    _validate_consumer_runners(spec, paths)
    return paths


def _validate_consumer_runners(spec: PortSpec, paths: list[str]) -> None:
    for path in paths:
        candidate = spec.repo / path
        if (
            candidate.suffix.casefold() not in SCRIPT_SUFFIXES
            and candidate.name.casefold() not in SCRIPT_NAMES
        ) or not candidate.is_file():
            continue
        text = candidate.read_text(encoding="utf-8", errors="replace")
        try:
            previous = _git(spec, "show", f"{spec.repository['base']}:{path}")
        except PortError:  # New file, including an untracked intake script.
            previous = ""
        python = candidate.suffix.casefold() == ".py"
        if _fusex_calls(text, python=python) - _fusex_calls(previous, python=python):
            raise PortError(
                "consumer port contains a direct FuseX runner: "
                f"{path}; delegate emulator execution to SpectraNext tools/dev.py"
            )


def _require_clean_seam(spec: PortSpec, error: str) -> None:
    validate_seam(spec)
    if _git(spec, "status", "--porcelain"):
        raise PortError(error)


def _package_entries(package: bytes) -> tuple[tuple[str, str, bytes, int], ...]:
    try:
        return tuple(
            (entry.role, entry.name, entry.data, entry.flags)
            for entry in installer_package.decode_package(package)
        )
    except installer_package.PackageError as error:
        raise PortError(f"invalid generated installer package: {error}") from error


def validate_resource_identity(spec: PortSpec, output: Path | None = None) -> None:
    """Bind an existing generated resource to the current consumer inputs."""
    output = (output or spec.installer_output).resolve()
    if not output.exists():
        return
    if not output.is_dir():
        raise PortError(f"installer.output is not a directory: {output}")

    stem = spec.product["stem"]
    names = {
        "boot.zx",
        f"{stem}.INS",
        f"{stem}.PKG",
        f"{stem}.SCR",
        "package.json",
        "index.txt",
        "index.html",
        ".nojekyll",
    }
    actual_names = {path.name for path in output.iterdir() if path.is_file()}
    if actual_names != names:
        raise PortError(
            "generated resource file set does not match the current installer: "
            f"{sorted(actual_names)!r}"
        )

    try:
        inputs = build_installer.validate_inputs(spec.installer_manifest)
        public = json.loads((output / "package.json").read_text(encoding="utf-8"))
    except (build_installer.BuildError, OSError, json.JSONDecodeError) as error:
        raise PortError(f"cannot validate generated resource: {error}") from error
    if (
        not isinstance(public, dict)
        or public.get("resource") != inputs.manifest["resource"]
        or public.get("version") != inputs.version_text
        or public.get("minimum_firmware") != inputs.manifest["minimum_firmware"]
        or not isinstance(public.get("files"), list)
    ):
        raise PortError(
            "generated package.json does not match current installer metadata"
        )

    expected_public_names = names - {
        "package.json",
        "index.txt",
        "index.html",
        ".nojekyll",
    }
    listed: set[str] = set()
    for item in public["files"]:
        if not isinstance(item, dict) or set(item) != {"name", "size", "sha256"}:
            raise PortError("generated package.json has an invalid file record")
        name = item["name"]
        if (
            not isinstance(name, str)
            or name not in expected_public_names
            or name in listed
        ):
            raise PortError("generated package.json has an unexpected file name")
        data = (output / name).read_bytes()
        if (
            item["size"] != len(data)
            or item["sha256"] != hashlib.sha256(data).hexdigest()
        ):
            raise PortError(f"generated resource hash mismatch: {name}")
        listed.add(name)
    if listed != expected_public_names:
        raise PortError("generated package.json does not list the complete resource")

    if (output / f"{stem}.SCR").read_bytes() != inputs.screen:
        raise PortError("generated loading screen is stale")
    expected_boot = build_installer.build_remote_boot(
        stem,
        f"{stem}.INS",
        f"{stem}.SCR",
    )
    if (output / "boot.zx").read_bytes() != expected_boot:
        raise PortError("generated boot.zx is stale")

    package = (output / f"{stem}.PKG").read_bytes()
    actual_entries = _package_entries(package)
    expected_entries = tuple(
        (entry.role, entry.name, entry.data, entry.flags) for entry in inputs.entries
    )
    if actual_entries != expected_entries or package[8:11] != bytes(inputs.version):
        raise PortError(
            "generated installer package does not contain current artifacts"
        )

    expected_index = "".join(
        f"type=file name={item['name']} size={item['size']}\n"
        for item in public["files"]
    ) + (
        f"type=file name=package.json size={(output / 'package.json').stat().st_size}\n"
    )
    try:
        current_index = (output / "index.txt").read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError) as error:
        raise PortError(f"generated index.txt is unreadable: {error}") from error
    if current_index != expected_index:
        raise PortError("generated index.txt is stale")


def required_hardware_cases(spec: PortSpec) -> list[str]:
    cases = list(BASE_HARDWARE_CASES)
    capabilities = spec.raw["capabilities"]
    for capability, extra_cases in CAPABILITY_HARDWARE_CASES.items():
        if capabilities[capability]:
            if capability == "network":
                extra_cases = NETWORK_HARDWARE_CASES[spec.raw.get("network_mode", "session")]
            cases.extend(extra_cases)
    return cases


def resource_install(spec: PortSpec) -> dict[str, object]:
    resource_root = spec.installer_output.relative_to(spec.repo).as_posix()
    return {
        "purpose": "local TNFS emulates the Resource Index slot-2 context",
        "serve": f"SPXN_DEV tnfs --root {resource_root} --slot 2",
        "source_slot": 2,
        "destination_slot": 0,
        "spectrum": [
            "%umount 2",
            '%mount 2, "tnfs://<host-ip>/"',
            "%fs 2",
            '%load "boot.zx"',
        ],
        "warning": "boot.zx is a BASIC .zx file; do not use %tapein",
    }


def _expand(spec: PortSpec, value: str) -> str:
    return (
        value.replace("{repo}", str(spec.repo))
        .replace("{spectranext}", str(AUTHORITY_ROOT))
        .replace("{python}", str(Path(sys.executable).resolve()))
    )


def _expected_gate_commands(spec: PortSpec) -> list[dict[str, object]]:
    """Return the exact ordered command evidence required by the manifest."""
    records: list[dict[str, object]] = []
    passed_commands: dict[tuple[str, ...], str] = {}
    stages = list(BASE_CHECK_STAGES)
    stages.extend(
        stage for stage in CAPABILITY_CHECK_STAGES if spec.raw["capabilities"][stage]
    )
    for stage in stages:
        for command in spec.raw["checks"][stage]:
            argv = [_expand(spec, arg) for arg in command]
            key = tuple(argv)
            record: dict[str, object] = {
                "stage": stage,
                "argv": argv,
                "status": "PASS",
                "exit_code": 0,
                "duration_ms": 0,
            }
            reused_from = passed_commands.get(key)
            if reused_from is None:
                passed_commands[key] = stage
            else:
                record["reused_from"] = reused_from
            records.append(record)
    return records


def _validate_gate_commands(
    spec: PortSpec, commands: object
) -> list[dict[str, object]]:
    if not isinstance(commands, list):
        raise PortError("gate commands do not contain execution evidence")
    expected = _expected_gate_commands(spec)
    if len(commands) != len(expected):
        raise PortError("gate commands do not match the manifest")
    for actual, wanted in zip(commands, expected):
        if not isinstance(actual, dict):
            raise PortError("gate commands do not contain execution evidence")
        for key in ("stage", "argv", "status", "exit_code", "reused_from"):
            if actual.get(key) != wanted.get(key):
                raise PortError("gate commands do not match the manifest")
        duration = actual.get("duration_ms")
        if type(duration) is not int or duration < 0:
            raise PortError("gate commands do not contain execution duration")
    return commands


def run_gates(
    spec: PortSpec, build: Callable[[], object] | None = None
) -> GateRun:
    """Execute the declared gates and bind the evidence to the artifacts.

    ``build`` runs after the gates and before the artifacts are hashed, so
    installer outputs declared as artifacts (``boot.zx``, ``package.json``)
    are produced by this very candidate instead of a previous run. Hashing
    before the build rejected a fresh checkout outright and made every
    changed input need two full gate runs.
    """
    _require_clean_seam(spec, "port run requires a committed, clean product worktree")
    authority = authority_commit()
    commit = _git(spec, "rev-parse", "HEAD")
    base_commit = _git(spec, "rev-parse", spec.repository["base"])
    run = _execute_gate_commands(spec)
    if build is not None:
        build()
        _require_clean_seam(spec, "the resource build left the product worktree dirty")
    artifacts = artifact_records(spec)
    if (
        authority_commit() != authority
        or _git(spec, "rev-parse", "HEAD") != commit
        or _git(spec, "rev-parse", spec.repository["base"]) != base_commit
    ):
        raise PortError("port inputs changed while gates were running; rerun the gates")
    return GateRun(
        run.commands, authority, commit, base_commit, artifacts, _GATE_RUN_TOKEN
    )


def _execute_gate_commands(spec: PortSpec) -> GateRun:
    results = _expected_gate_commands(spec)
    for record in results:
        if "reused_from" in record:
            continue
        stage = str(record["stage"])
        argv = list(record["argv"])
        started = time.monotonic_ns()
        try:
            completed = subprocess.run(
                argv,
                cwd=spec.repo,
                check=True,
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as error:
            raise PortError(
                f"{stage} gate exceeded {COMMAND_TIMEOUT_SECONDS}s: {argv!r}"
            ) from error
        except subprocess.CalledProcessError as error:
            raise PortError(
                f"{stage} gate failed with exit {error.returncode}: {argv!r}"
            ) from error
        record["exit_code"] = completed.returncode
        record["duration_ms"] = max(0, (time.monotonic_ns() - started) // 1_000_000)
    return GateRun(results, None, None, None, None, _GATE_RUN_TOKEN)


def build_resource(spec: PortSpec, *, zx0: str, assembler: str) -> list[Path]:
    validate_seam(spec)
    return _build_resource(spec, zx0=zx0, assembler=assembler)


def _build_resource(spec: PortSpec, *, zx0: str, assembler: str) -> list[Path]:
    output = spec.installer_output
    output.parent.mkdir(parents=True, exist_ok=True)
    backup = output.parent / f".{output.name}.previous"
    if backup.exists():
        raise PortError(f"stale installer output backup requires review: {backup}")

    with tempfile.TemporaryDirectory(
        prefix=f".{output.name}-", dir=output.parent
    ) as raw_staging:
        staging = Path(raw_staging)
        written = build_installer.build(
            spec.installer_manifest,
            staging,
            zx0=zx0,
            assembler=assembler,
            preview=spec.installer_preview,
        )
        validate_resource_identity(spec, staging)

        had_output = output.exists()
        if had_output:
            if not output.is_dir():
                raise PortError(f"installer.output is not a directory: {output}")
            output.replace(backup)
        try:
            staging.replace(output)
        except OSError:
            if had_output and backup.exists() and not output.exists():
                backup.replace(output)
            raise
        if had_output:
            shutil.rmtree(backup)
        return [output / path.name for path in written]


def artifact_records(spec: PortSpec) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for item in spec.raw["artifacts"]:
        normalized, path = _consumer_path(spec.repo, item["path"], "artifact path")
        if not path.is_file():
            raise PortError(f"missing port artifact: {path}")
        data = path.read_bytes()
        records.append(
            {
                "path": normalized,
                "role": item["role"],
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest().upper(),
            }
        )
    return records


def artifact_bundle_sha256(records: list[dict[str, object]]) -> str:
    digest = hashlib.sha256()
    for record in sorted(records, key=lambda item: str(item["path"])):
        digest.update(str(record["path"]).encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(record["size"]).encode("ascii"))
        digest.update(b"\0")
        digest.update(str(record["sha256"]).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest().upper()


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(json.dumps(value, indent=2) + "\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _validate_report_output(
    spec: PortSpec, output: Path, name: str, *, inputs: Iterable[Path] = ()
) -> Path:
    output = _inside(spec.repo, output.resolve(), name)
    relative = output.relative_to(spec.repo).as_posix()
    if _matches(relative, spec.raw["protected_changes"]):
        raise PortError(f"{name} must not overwrite protected product code")
    try:
        _git(spec, "ls-files", "--error-unmatch", "--", relative)
    except PortError:
        pass
    else:
        raise PortError(f"{name} must not overwrite a tracked file")

    installer = build_installer.load_manifest(spec.installer_manifest)
    reserved = {
        spec.manifest,
        spec.installer_manifest,
        spec.installer_preview,
        *(_installer_source_paths(spec.installer_manifest, installer)),
        *(spec.repo / item["path"] for item in spec.raw["artifacts"]),
        *(path.resolve() for path in inputs),
    }
    if output in reserved or output.is_relative_to(spec.installer_output):
        raise PortError(f"{name} must not overwrite a source, input, or artifact")
    return output


def validate_local_checkout(spec: PortSpec) -> None:
    """Maintenance testing is not a new port or a publishable handoff."""
    if _git(spec, "branch", "--show-current") != spec.repository["base"]:
        raise PortError("local-test requires the declared integration branch")
    validate_integration_base(spec)
    validate_manifest_authority(spec)
    _validate_consumer_runners(spec, changed_paths(spec))


def _local_sources(spec: PortSpec) -> list[dict[str, object]]:
    # Build outputs are bound separately after the gates; never hash them as input.
    outputs = {spec.installer_preview}
    outputs.update(_consumer_path(spec.repo, item["path"], "artifact path")[1]
                   for item in spec.raw["artifacts"])
    names = _git(spec, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    names = set(filter(None, names.split("\0")))
    # Bind the gitlink and the actual checkout bytes, including local line endings.
    links = {}
    for entry in _git(spec, "ls-tree", "-rz", "HEAD").split("\0"):
        if not entry.startswith("160000 "):
            continue
        metadata, name = entry.split("\t", 1)
        commit = metadata.split()[2]
        path = spec.repo / name
        _inside(spec.repo, path.resolve(), "local-test submodule")
        if path.is_symlink() or not (path / ".git").exists():
            raise PortError(f"local-test requires an initialized submodule: {name}")
        label = f"submodule {name}: "
        if _run_git(path, label, "rev-parse", "HEAD") != commit:
            raise PortError(f"local-test submodule differs from the pinned commit: {name}")
        if _run_git(path, label, "status", "--porcelain", "--untracked-files=all",
                    "--ignore-submodules=none"):
            raise PortError(f"local-test requires a clean submodule: {name}")
        links[name] = commit
        names.add(name)
        for child in _run_git(path, label, "ls-files", "--stage", "-z").split("\0"):
            if not child:
                continue
            mode, relative = child.split("\t", 1)
            if not mode.startswith("100") or not (path / relative).is_file():
                raise PortError(f"local-test requires ordinary submodule files: {name}/{relative}")
            names.add(f"{name}/{relative}")
    installer = build_installer.load_manifest(spec.installer_manifest)
    names.update(path.relative_to(spec.repo).as_posix()
                 for path in _installer_source_paths(spec.installer_manifest, installer))
    records = []
    for name in sorted(names):
        path = spec.repo / name
        resolved = _inside(spec.repo, path.resolve(), "local-test input")
        if path.is_symlink():
            raise PortError(f"local-test does not support symlink inputs: {name}")
        if resolved in outputs or resolved.is_relative_to(spec.installer_output):
            continue
        if name in links:
            records.append({"path": name, "gitlink": links[name]})
            continue
        if path.exists() and not path.is_file():
            raise PortError(f"local-test requires ordinary file inputs: {name}")
        records.append({
            "path": name,
            "sha256": (hashlib.sha256(path.read_bytes()).hexdigest()
                       if path.exists() else None),
            "executable": bool(path.stat().st_mode & 0o111) if path.exists() else False,
        })
    return records


def local_test(spec: PortSpec, output: Path, *, zx0: str, assembler: str) -> None:
    """Run all technical gates on dirty integration sources, without Git mutation."""
    validate_local_checkout(spec)
    output = _validate_report_output(spec, output, "local-test report output")
    relative = output.relative_to(spec.repo).as_posix()
    # An ignored report cannot enter its own source fingerprint on the next run.
    try:
        _git(spec, "check-ignore", "--", relative)
    except PortError as error:
        raise PortError(
            f"local-test report must be a Git-ignored path inside the consumer: {relative}"
        ) from error
    authority = authority_commit(require_clean=True)
    head = _git(spec, "rev-parse", "HEAD")
    sources = _local_sources(spec)
    run = _execute_gate_commands(spec)
    _build_resource(spec, zx0=zx0, assembler=assembler)
    validate_local_checkout(spec)
    if (authority_commit(require_clean=True) != authority
            or _git(spec, "rev-parse", "HEAD") != head or _local_sources(spec) != sources):
        raise PortError("local-test inputs changed during validation; rerun the test")
    validate_resource_identity(spec)
    records = artifact_records(spec)
    _write_json(output, {
        "schema": "spectranext-local-test-1",
        "purpose": "local hardware testing only; not valid for port handoff",
        "product": spec.product["name"],
        "authority_commit": authority,
        "commit": head,
        "source_files": sources,
        "source_sha256": hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest(),
        "artifacts": records,
        "artifact_bundle_sha256": artifact_bundle_sha256(records),
        "commands": _validate_gate_commands(spec, run.commands),
        "minimum_firmware": spec.minimum_firmware,
        "firmware": "",
        "resource_install": resource_install(spec),
        "results": {case: "PENDING" for case in required_hardware_cases(spec)},
    })


def write_gate_report(spec: PortSpec, output: Path, run: GateRun) -> None:
    output = _validate_report_output(spec, output, "gate report output")
    _require_clean_seam(
        spec, "gate report requires a clean product worktree after build"
    )
    if not isinstance(run, GateRun) or run._token is not _GATE_RUN_TOKEN:
        raise PortError("gate report requires evidence returned by run_gates")
    authority = authority_commit()
    commit = _git(spec, "rev-parse", "HEAD")
    base_commit = _git(spec, "rev-parse", spec.repository["base"])
    if (
        run.authority_commit != authority
        or run.commit != commit
        or run.base_commit != base_commit
    ):
        raise PortError("gate evidence does not match the current inputs; rerun the gates")
    commands = _validate_gate_commands(spec, run.commands)
    validate_resource_identity(spec)
    records = artifact_records(spec)
    if run.artifacts != records:
        raise PortError("gate evidence does not match the current artifacts; rerun the gates")
    report = {
        "schema": SCHEMA,
        "product": spec.product["name"],
        "authority_commit": authority,
        "base_commit": base_commit,
        "commit": commit,
        "artifact_bundle_sha256": artifact_bundle_sha256(records),
        "commands": commands,
    }
    _write_json(output, report)


def write_hardware_template(spec: PortSpec, gate_report: Path, output: Path) -> None:
    gate_report = _inside(spec.repo, gate_report.resolve(), "gate report")
    output = _validate_report_output(
        spec, output, "hardware report output", inputs=(gate_report,)
    )
    gate = _read_report(gate_report, "gate report")
    _validate_gate_identity(spec, gate)
    _require_clean_seam(spec, "hardware template requires a clean product worktree")
    report = {
        "schema": SCHEMA,
        "product": spec.product["name"],
        "authority_commit": gate["authority_commit"],
        "base_commit": gate["base_commit"],
        "commit": gate["commit"],
        "artifact_bundle_sha256": gate["artifact_bundle_sha256"],
        "minimum_firmware": spec.minimum_firmware,
        "firmware": "",
        "resource_install": resource_install(spec),
        "results": {case: "PENDING" for case in required_hardware_cases(spec)},
    }
    _write_json(output, report)


def _read_report(path: Path, name: str) -> dict[str, Any]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PortError(f"cannot read {name} {path}: {error}") from error
    if not isinstance(result, dict):
        raise PortError(f"{name} must be a JSON object")
    return result


def _validate_gate_identity(spec: PortSpec, gate: dict[str, Any]) -> None:
    records = artifact_records(spec)
    expected_bundle = artifact_bundle_sha256(records)
    expected_base = _git(spec, "rev-parse", spec.repository["base"])
    expected_commit = _git(spec, "rev-parse", "HEAD")
    if gate.get("schema") != SCHEMA or gate.get("product") != spec.product["name"]:
        raise PortError("gate report belongs to another schema or product")
    if gate.get("authority_commit") != authority_commit():
        raise PortError("gate report does not match the current SpectraNext authority")
    if gate.get("commit") != expected_commit:
        raise PortError("gate report does not match the current commit")
    if gate.get("base_commit") != expected_base:
        raise PortError("gate report does not match the current base ref")
    if gate.get("artifact_bundle_sha256") != expected_bundle:
        raise PortError("gate report does not match the current artifacts")
    _validate_gate_commands(spec, gate.get("commands"))


def write_handoff(
    spec: PortSpec, gate_report: Path, hardware_report: Path, output: Path
) -> None:
    gate_report = _inside(spec.repo, gate_report.resolve(), "gate report")
    hardware_report = _inside(spec.repo, hardware_report.resolve(), "hardware report")
    output = _validate_report_output(
        spec, output, "handoff output", inputs=(gate_report, hardware_report)
    )
    _require_clean_seam(spec, "handoff requires a clean product worktree")
    gate = _read_report(gate_report, "gate report")
    _validate_gate_identity(spec, gate)
    hardware = _read_report(hardware_report, "hardware report")
    for key in (
        "schema",
        "product",
        "authority_commit",
        "base_commit",
        "commit",
        "artifact_bundle_sha256",
    ):
        if hardware.get(key) != gate.get(key):
            raise PortError(f"hardware report {key} does not match the gate report")
    if hardware.get("minimum_firmware") != spec.minimum_firmware:
        raise PortError("hardware report minimum_firmware does not match the installer")
    try:
        actual_firmware = build_installer.firmware_version(
            hardware.get("firmware"), "hardware report firmware"
        )
        minimum_firmware = build_installer.firmware_version(
            spec.minimum_firmware, "installer.minimum_firmware"
        )
    except build_installer.BuildError as error:
        raise PortError(str(error)) from error
    if actual_firmware < minimum_firmware:
        raise PortError(
            "hardware firmware is older than installer.minimum_firmware: "
            f"{hardware['firmware']} < {spec.minimum_firmware}"
        )
    results = hardware.get("results")
    required = required_hardware_cases(spec)
    if not isinstance(results, dict) or set(results) != set(required):
        raise PortError("hardware report cases do not match the manifest capabilities")
    failed = [case for case in required if results[case] != "PASS"]
    if failed:
        raise PortError("hardware cases are not PASS: " + ", ".join(failed))
    base = spec.repository["base"]
    try:
        base_upstream = _git(spec, "rev-parse", "--abbrev-ref", f"{base}@{{upstream}}")
    except PortError as error:
        raise PortError(
            f"handoff requires integration branch {base!r} to have an upstream"
        ) from error
    if _git(spec, "rev-parse", base_upstream) != _git(spec, "rev-parse", base):
        raise PortError(f"integration branch {base!r} does not match {base_upstream!r}")
    upstream = _git(spec, "rev-parse", "--abbrev-ref", "@{upstream}")
    expected_upstream = f"origin/{spec.repository['branch']}"
    if upstream != expected_upstream:
        raise PortError(f"handoff upstream must be {expected_upstream!r}")
    head = _git(spec, "rev-parse", "HEAD")
    if _git(spec, "rev-parse", "@{upstream}") != head:
        raise PortError("handoff requires HEAD to match its configured upstream")
    report = {
        "schema": SCHEMA,
        "status": "PASS",
        "product": spec.product,
        "authority": {
            "path": str(AUTHORITY_ROOT),
            "commit": gate["authority_commit"],
        },
        "repository": {
            "origin": _git(spec, "remote", "get-url", "origin"),
            "branch": spec.repository["branch"],
            "upstream": upstream,
            "base": base,
            "base_upstream": base_upstream,
            "base_commit": gate["base_commit"],
            "commit": head,
        },
        "artifacts": artifact_records(spec),
        "artifact_bundle_sha256": gate["artifact_bundle_sha256"],
        "minimum_firmware": spec.minimum_firmware,
        "firmware": hardware["firmware"],
        "hardware": results,
    }
    _write_json(output, report)
