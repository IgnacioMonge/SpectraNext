#!/usr/bin/env python3
"""Fail-closed orchestration for porting one ZX application to Spectranext."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

try:
    from tools import build_installer
except ImportError:  # Direct execution from tools/.
    import build_installer  # type: ignore[no-redef]


SCHEMA = 1
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FIRMWARE_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?(?:[-+][0-9A-Za-z.-]+)?$")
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
DEFAULT_FORBIDDEN_TEXT = (
    "CLOCK WAIT",
    "CLOCK OK",
    "CLOCK FAIL",
    "TIME OK",
    "TIME FAIL",
)
BASE_HARDWARE_CASES = (
    "resource-install",
    "launch",
    "startup-without-diagnostics",
)
BASE_CHECK_STAGES = ("host", "classic", "spectranext")
CAPABILITY_CHECK_STAGES = (
    "configuration",
    "mutable_storage",
    "network",
    "clock",
)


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


def _firmware_version(value: object, name: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        raise PortError(f"{name} must be a firmware version")
    match = FIRMWARE_RE.fullmatch(value)
    if match is None:
        raise PortError(f"{name} must start with MAJOR.MINOR[.PATCH]")
    return tuple(int(part or 0) for part in match.groups())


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
        "forbidden_new_text",
        "checks",
        "artifacts",
    }
    if not isinstance(raw, dict) or set(raw) != required:
        raise PortError(f"port manifest needs exactly {sorted(required)!r}")
    if raw["schema"] != SCHEMA:
        raise PortError(f"unsupported port manifest schema: {raw['schema']!r}")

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
        {"network", "configuration", "mutable_storage", "clock"},
    )
    if not all(type(value) is bool for value in capabilities.values()):
        raise PortError("capabilities values must be booleans")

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
        installer_inputs = build_installer.validate_inputs(installer_manifest)
    except build_installer.BuildError as error:
        raise PortError(str(error)) from error
    if installer_inputs.manifest["stem"] != product["stem"]:
        raise PortError("port and installer stems differ")
    _firmware_version(
        installer_inputs.manifest["minimum_firmware"],
        "installer.minimum_firmware",
    )
    allowed = _strings(raw["allowed_changes"], "allowed_changes", nonempty=True)
    protected = _strings(raw["protected_changes"], "protected_changes", nonempty=True)
    _strings(raw["forbidden_new_text"], "forbidden_new_text")
    normalized_allowed = [pattern.replace("\\", "/") for pattern in allowed]
    if any(pattern in {"*", "**", "**/*"} for pattern in normalized_allowed):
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

    for index, item in enumerate(installer_inputs.manifest["files"]):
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
        installer_inputs.manifest["minimum_firmware"],
    )


def _git(spec: PortSpec, *args: str) -> str:
    try:
        result = subprocess.run(
            ("git", *args),
            cwd=spec.repo,
            capture_output=True,
            text=True,
            errors="replace",
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        raise PortError(f"git {' '.join(args)} failed: {detail.strip()}") from error
    return result.stdout.strip()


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


def _added_payload(spec: PortSpec, path: str, untracked: set[str]) -> bytes:
    if path in untracked:
        try:
            return (spec.repo / path).read_bytes()
        except OSError as error:
            raise PortError(f"cannot scan untracked file {path}: {error}") from error
    numstat = _git(
        spec,
        "diff",
        "--numstat",
        spec.repository["base"],
        "--",
        path,
    )
    if numstat.startswith("-\t-\t"):
        if not (spec.repo / path).is_file():
            return b""
        try:
            return (spec.repo / path).read_bytes()
        except OSError as error:
            raise PortError(f"cannot scan changed binary {path}: {error}") from error
    diff = _git(
        spec,
        "diff",
        "--unified=0",
        "--no-ext-diff",
        spec.repository["base"],
        "--",
        path,
    )
    return "\n".join(
        line[1:]
        for line in diff.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ).encode("utf-8")


def _contains_token(payload: bytes, token: str) -> bool:
    expression = re.compile(
        rb"(?<![A-Z0-9_])"
        + re.escape(token.upper().encode("utf-8"))
        + rb"(?![A-Z0-9_])"
    )
    return expression.search(payload.upper()) is not None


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
    untracked = set(
        _git(spec, "ls-files", "--others", "--exclude-standard").splitlines()
    )
    forbidden = DEFAULT_FORBIDDEN_TEXT + tuple(spec.raw["forbidden_new_text"])
    leaks: list[str] = []
    for path in paths:
        added = _added_payload(spec, path, untracked)
        for token in forbidden:
            if _contains_token(added, token):
                leaks.append(f"{path}: {token}")
    if leaks:
        raise PortError("new proof/debug text enters the product: " + ", ".join(leaks))
    return paths


def required_hardware_cases(spec: PortSpec) -> list[str]:
    cases = list(BASE_HARDWARE_CASES)
    capabilities = spec.raw["capabilities"]
    if capabilities["configuration"]:
        cases.extend(
            (
                "configuration-save",
                "configuration-power-cycle",
                "update-preserves-configuration",
            )
        )
    if capabilities["mutable_storage"]:
        cases.extend(("storage-save-load", "storage-power-cycle"))
    if capabilities["network"]:
        cases.append("two-instance-session")
    if capabilities["clock"]:
        cases.append("clock-source")
    return cases


def _expand(spec: PortSpec, value: str) -> str:
    return value.replace("{repo}", str(spec.repo)).replace(
        "{spectranext}", str(Path(__file__).resolve().parents[1])
    )


def run_gates(spec: PortSpec) -> list[dict[str, object]]:
    validate_seam(spec)
    if _git(spec, "status", "--porcelain"):
        raise PortError("port run requires a committed, clean product worktree")
    results: list[dict[str, object]] = []
    stages = list(BASE_CHECK_STAGES)
    stages.extend(
        stage for stage in CAPABILITY_CHECK_STAGES if spec.raw["capabilities"][stage]
    )
    for stage in stages:
        for command in spec.raw["checks"][stage]:
            argv = [_expand(spec, arg) for arg in command]
            try:
                subprocess.run(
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
            results.append({"stage": stage, "argv": argv, "status": "PASS"})
    return results


def build_resource(spec: PortSpec, *, zx0: str, assembler: str) -> list[Path]:
    validate_seam(spec)
    return build_installer.build(
        spec.installer_manifest,
        spec.installer_output,
        zx0=zx0,
        assembler=assembler,
        preview=spec.installer_preview,
    )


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
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def write_gate_report(
    spec: PortSpec, output: Path, commands: list[dict[str, object]]
) -> None:
    output = _inside(spec.repo, output.resolve(), "gate report output")
    validate_seam(spec)
    if _git(spec, "status", "--porcelain"):
        raise PortError("gate report requires a clean product worktree after build")
    records = artifact_records(spec)
    report = {
        "schema": SCHEMA,
        "product": spec.product["name"],
        "base_commit": _git(spec, "rev-parse", spec.repository["base"]),
        "commit": _git(spec, "rev-parse", "HEAD"),
        "artifact_bundle_sha256": artifact_bundle_sha256(records),
        "commands": commands,
    }
    _write_json(output, report)


def write_hardware_template(spec: PortSpec, gate_report: Path, output: Path) -> None:
    gate_report = _inside(spec.repo, gate_report.resolve(), "gate report")
    output = _inside(spec.repo, output.resolve(), "hardware report output")
    gate = _read_report(gate_report, "gate report")
    _validate_gate_identity(spec, gate)
    report = {
        "schema": SCHEMA,
        "product": spec.product["name"],
        "base_commit": gate["base_commit"],
        "commit": gate["commit"],
        "artifact_bundle_sha256": gate["artifact_bundle_sha256"],
        "minimum_firmware": spec.minimum_firmware,
        "firmware": "",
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
    if gate.get("commit") != expected_commit:
        raise PortError("gate report does not match the current commit")
    if gate.get("base_commit") != expected_base:
        raise PortError("gate report does not match the current base ref")
    if gate.get("artifact_bundle_sha256") != expected_bundle:
        raise PortError("gate report does not match the current artifacts")
    commands = gate.get("commands")
    required_stages = set(BASE_CHECK_STAGES)
    required_stages.update(
        stage for stage in CAPABILITY_CHECK_STAGES if spec.raw["capabilities"][stage]
    )
    if (
        not isinstance(commands, list)
        or not commands
        or any(
            not isinstance(item, dict) or item.get("status") != "PASS"
            for item in commands
        )
    ):
        raise PortError("gate report does not contain only passing commands")
    if {item.get("stage") for item in commands} != required_stages:
        raise PortError("gate report stages do not match the manifest capabilities")


def write_handoff(
    spec: PortSpec, gate_report: Path, hardware_report: Path, output: Path
) -> None:
    gate_report = _inside(spec.repo, gate_report.resolve(), "gate report")
    hardware_report = _inside(spec.repo, hardware_report.resolve(), "hardware report")
    output = _inside(spec.repo, output.resolve(), "handoff output")
    validate_seam(spec)
    if _git(spec, "status", "--porcelain"):
        raise PortError("handoff requires a clean product worktree")
    gate = _read_report(gate_report, "gate report")
    _validate_gate_identity(spec, gate)
    hardware = _read_report(hardware_report, "hardware report")
    for key in (
        "schema",
        "product",
        "base_commit",
        "commit",
        "artifact_bundle_sha256",
    ):
        if hardware.get(key) != gate.get(key):
            raise PortError(f"hardware report {key} does not match the gate report")
    if hardware.get("minimum_firmware") != spec.minimum_firmware:
        raise PortError("hardware report minimum_firmware does not match the installer")
    actual_firmware = _firmware_version(
        hardware.get("firmware"), "hardware report firmware"
    )
    minimum_firmware = _firmware_version(
        spec.minimum_firmware, "installer.minimum_firmware"
    )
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
        "repository": {
            "origin": _git(spec, "remote", "get-url", "origin"),
            "branch": spec.repository["branch"],
            "upstream": upstream,
            "base": spec.repository["base"],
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
