"""Executable gate: run a compiled SPXI installer against the emulated ROM.

`test_installer_artifact.py` is static. This one runs the real Z80 image and
asserts on the journalled jump-table calls: that the package is opened on the
Resource Index slot with the documented flags, that every destination lookup
pins slot 0, that a new local file is created with `$0302` and committed once,
that an existing one is truncated in place and not committed again, and that a
failed write or commit removes what the installer created.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
REPOSITORY = ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY))
sys.path.insert(0, str(ROOT))

from tools import build_installer, installer_package  # noqa: E402
from installer_harness import MockFile, run_installer  # noqa: E402

STEM = "DEMO"
PACKAGE_NAME = f"{STEM}.PKG"
TEMP_NAME = f"{STEM}.$$$"
LAUNCHER = f"{STEM}.ZX"
DATA_NAME = f"{STEM}.DAT"
MARKER = f"{STEM}.VER"
VERSION = (1, 2, 3)
OLDER = (1, 2, 2)

O_RDONLY = 0x0001
O_WRONLY_TRUNC = 0x0202
O_WRONLY_CREATE_TRUNC = 0x0302
XFS_COMMIT = 0x8000
SOURCE_SLOT = 2


class GateError(SystemExit):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise GateError(f"installer harness gate: {message}")


def build_fixture() -> tuple[bytes, bytes, bytes, bytes]:
    launcher = build_installer.build_local_launcher(STEM, "DEMO.tap")
    payload = bytes(range(64)) * 2
    entries = (
        installer_package.InputEntry(
            "LOAD", LAUNCHER, launcher, installer_package.FLAG_LAUNCHER
        ),
        installer_package.InputEntry("DATA", DATA_NAME, payload),
        installer_package.InputEntry(
            "VERS",
            MARKER,
            b"SPXV" + bytes(VERSION),
            installer_package.FLAG_VERSION,
        ),
    )
    package, _ = installer_package.build_package(entries, VERSION)
    installer = build_installer.assemble_installer(
        build_installer._config_text(package, PACKAGE_NAME, TEMP_NAME, (10, 21, 13)),
        build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
    )
    return installer, package, launcher, payload


def source(package: bytes) -> MockFile:
    return MockFile(PACKAGE_NAME, SOURCE_SLOT, package)


def assert_slot_discipline(result) -> None:
    """Source lookups run on slot 2, everything the installer writes on slot 0."""
    for call in result.calls:
        if call.name == "SETMOUNTPOINT":
            check(
                call.a in (0, SOURCE_SLOT),
                f"unexpected mount slot {call.a}",
            )
            continue
        if call.name in ("OPEN", "UNLINK", "CHMOD", "MKDIR", "OPENDIR"):
            expected = SOURCE_SLOT if call.path == PACKAGE_NAME else 0
            check(
                call.slot == expected,
                f"{call.name} {call.path!r} ran on slot {call.slot}, wanted {expected}",
            )


def assert_write_descriptors(result) -> None:
    """Every WRITE must use the fd returned by the live successful OPEN."""
    live_fd = None
    for call in result.calls:
        if call.name == "OPEN" and not call.failed:
            live_fd = call.out_a
        elif call.name == "WRITE":
            check(live_fd is not None, "WRITE ran without a successful OPEN")
            check(
                call.a == live_fd,
                f"WRITE used fd ${call.a:02X}, OPEN returned ${live_fd:02X}",
            )
        elif call.name == "VCLOSE":
            live_fd = None


def case_fresh_install(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    result = run_installer(installer, [source(package)], start_slot=SOURCE_SLOT)
    opened = result.first("OPEN")
    check(opened is not None, "no OPEN reached the ROM")
    check(
        opened.path == PACKAGE_NAME
        and opened.de == O_RDONLY
        and opened.bc == 0
        and opened.slot == SOURCE_SLOT
        and not opened.failed,
        f"first OPEN is not a slot-{SOURCE_SLOT} read of {PACKAGE_NAME}: {opened}",
    )
    check(result.result_bc == 0, f"installer reported failure BC={result.result_bc}")
    assert_slot_discipline(result)
    assert_write_descriptors(result)

    creates = [c for c in result.named("OPEN") if c.de == O_WRONLY_CREATE_TRUNC]
    check(
        all(c.bc == 0x01B6 for c in creates),
        "creating OPEN must carry mode 0666 in BC",
    )
    created = {c.path for c in creates}
    check(
        created == {TEMP_NAME, LAUNCHER, DATA_NAME, MARKER},
        f"unexpected set of created files: {sorted(created)}",
    )
    for name in (LAUNCHER, DATA_NAME, MARKER):
        check(
            any(
                c.path == name and c.de == O_WRONLY_TRUNC for c in result.named("OPEN")
            ),
            f"{name} was created without first trying the in-place truncate",
        )

    committed = {c.path for c in result.named("CHMOD") if c.de == XFS_COMMIT}
    check(
        committed == {LAUNCHER, DATA_NAME, MARKER},
        f"committed set is {sorted(committed)}",
    )
    check(
        TEMP_NAME not in committed,
        "the staging temporary must never be committed",
    )

    check(
        result.file(TEMP_NAME) is None
        or result.file(TEMP_NAME).name.startswith("(unlinked)"),
        "the staging temporary survived a successful install",
    )
    installed = result.file(LAUNCHER)
    check(installed is not None and installed.data == launcher, "launcher payload was not restored")
    data = result.file(DATA_NAME)
    check(data is not None and data.data == payload, "data payload was not restored")
    marker = result.file(MARKER)
    check(
        marker is not None and marker.data == b"SPXV" + bytes(VERSION),
        "version marker was not installed",
    )
    check(
        all(f.committed for f in (installed, data, marker)),
        "installed files were left uncommitted in the RAM layer",
    )
    # Two strict phases: the network source is closed before the first XFS write.
    names = [c.name for c in result.calls]
    first_write = names.index("WRITE")
    remote = [
        index
        for index, call in enumerate(result.calls)
        if call.slot == SOURCE_SLOT and call.name in ("OPEN", "READ")
    ]
    check(
        max(remote) < first_write,
        "the installer went back to the source slot after its first XFS write",
    )


def case_already_current(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    files = [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION)),
        MockFile(LAUNCHER, 0, launcher),
        MockFile(DATA_NAME, 0, payload),
    ]
    result = run_installer(installer, files, start_slot=SOURCE_SLOT)
    check(result.result_bc == 0, "up-to-date run reported failure")
    check(not result.named("WRITE"), "up-to-date run wrote to XFS")
    check(not result.named("CHMOD"), "up-to-date run committed something")


def case_update_in_place(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    files = [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(OLDER), capacity=0x0020),
        MockFile(LAUNCHER, 0, b"stale", capacity=0x0200),
        MockFile(DATA_NAME, 0, b"stale", capacity=0x0200),
        MockFile("APPBOARD.CFG", 0, b"config state"),
    ]
    result = run_installer(installer, files, start_slot=SOURCE_SLOT)
    check(result.result_bc == 0, "update run reported failure")
    assert_write_descriptors(result)
    for name in (LAUNCHER, DATA_NAME, MARKER):
        opened = [
            c
            for c in result.named("OPEN")
            if c.path == name and c.de in (O_WRONLY_TRUNC, O_WRONLY_CREATE_TRUNC)
        ]
        check(
            opened and opened[0].de == O_WRONLY_TRUNC and not opened[0].failed,
            f"{name} was not truncated in place",
        )
        check(
            not any(c.de == O_WRONLY_CREATE_TRUNC for c in opened),
            f"{name} was re-created although it already existed",
        )
    check(
        not [c for c in result.named("CHMOD") if c.de == XFS_COMMIT],
        "an update must not commit an existing flash path a second time",
    )
    preserved = result.file("APPBOARD.CFG")
    check(
        preserved is not None and preserved.data == b"config state",
        "the update touched unrelated mutable state",
    )
    check(result.file(DATA_NAME).data == payload, "update did not refresh the payload")


def case_write_failure(installer: bytes, package: bytes) -> None:
    result = run_installer(
        installer, [source(package)], start_slot=SOURCE_SLOT, faults={"write": 1}
    )
    assert_write_descriptors(result)
    check(result.result_bc == 1, "a failed write must fail the installer")
    check(
        result.file(TEMP_NAME) is None
        or result.file(TEMP_NAME).name.startswith("(unlinked)"),
        "a failed write left the staging temporary behind",
    )


def case_commit_failure(installer: bytes, package: bytes) -> None:
    result = run_installer(
        installer, [source(package)], start_slot=SOURCE_SLOT, faults={"chmod": 1}
    )
    check(result.result_bc == 1, "a failed commit must fail the installer")
    for name in (LAUNCHER, DATA_NAME, MARKER):
        entry = result.file(name)
        check(
            entry is None or entry.name.startswith("(unlinked)"),
            f"{name} survived a failed commit as an uncommitted RAM-layer file",
        )


def case_late_commit_failure_has_no_current_marker(
    installer: bytes, package: bytes
) -> None:
    result = run_installer(
        installer, [source(package)], start_slot=SOURCE_SLOT, faults={"chmod": 2}
    )
    check(result.result_bc == 1, "a later entry commit failure must fail the installer")
    launcher = result.file(LAUNCHER)
    check(
        launcher is not None and launcher.committed,
        "the harness did not reach a later entry after committing the launcher",
    )
    marker = result.file(MARKER)
    check(
        marker is None or marker.name.startswith("(unlinked)"),
        "a partial installation published its current-version marker",
    )


def case_wrong_current_slot(installer: bytes, package: bytes) -> None:
    """The launcher's global mount point must not decide where the source is."""
    for stale in (0, 1, 3, 7):
        result = run_installer(
            installer, [source(package)], start_slot=stale, mounted=(0, 1, 2, 3)
        )
        check(
            result.result_bc == 0,
            f"installer failed when the current slot was {stale}",
        )
        opened = result.first("OPEN")
        check(
            opened is not None and opened.slot == SOURCE_SLOT,
            f"package OPEN ran on slot {opened.slot if opened else None}",
        )


def main() -> int:
    installer, package, launcher, payload = build_fixture()
    case_fresh_install(installer, package, launcher, payload)
    case_already_current(installer, package, launcher, payload)
    case_update_in_place(installer, package, launcher, payload)
    case_write_failure(installer, package)
    case_commit_failure(installer, package)
    case_late_commit_failure_has_no_current_marker(installer, package)
    case_wrong_current_slot(installer, package)
    print(
        "SPXI installer emulated-ROM gate: PASS "
        f"({len(installer)} byte runtime, {len(package)} byte package)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
