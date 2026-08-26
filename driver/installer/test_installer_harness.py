"""Executable gate: run a compiled SPXI installer against the emulated ROM.

`test_installer_artifact.py` is static. This one runs the real Z80 image and
asserts on the journalled jump-table calls: that the package is opened on the
Resource Index slot with the documented flags, that every destination lookup
pins slot 0, that a new local file is created with `$0302` and committed once,
that an existing one is truncated in place and not committed again, and that a
failed write or commit removes what the installer created.
"""

from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parent
REPOSITORY = ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY))
sys.path.insert(0, str(ROOT))

from tools import build_installer, installer_package, spectrum_screen  # noqa: E402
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
        build_installer._config_text(package, "bottom"),
        build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
    )
    return installer, package, launcher, payload


def source(package: bytes) -> MockFile:
    return MockFile(PACKAGE_NAME, SOURCE_SLOT, package)


def split_source(package: bytes) -> MockFile:
    return MockFile(
        PACKAGE_NAME,
        SOURCE_SLOT,
        package,
        address=installer_package.COPY_BUFFER,
        split_at=installer_package.SPLIT_PRIMARY_PACKAGE_SIZE,
    )


def build_split_fixture() -> tuple[bytes, bytes, bytes]:
    launcher = build_installer.build_local_launcher(STEM, "DEMO.tap")
    random_bytes = random.Random(0x53505849).randbytes
    entries = (
        installer_package.InputEntry(
            "LOAD", LAUNCHER, launcher, installer_package.FLAG_LAUNCHER
        ),
        installer_package.InputEntry("DATA", "DEMO.A", random_bytes(19000)),
        installer_package.InputEntry("DATA", "DEMO.B", random_bytes(19000)),
        installer_package.InputEntry(
            "VERS",
            MARKER,
            b"SPXV" + bytes(VERSION),
            installer_package.FLAG_VERSION,
        ),
    )
    package, _ = installer_package.build_package(entries, VERSION)
    check(
        len(package) > installer_package.PRIMARY_PACKAGE_SIZE,
        "split fixture did not cross the primary staging boundary",
    )
    screen = bytes(6912)
    packed_screen, _ = installer_package._compress_zx0(
        "z88dk-zx0", spectrum_screen.rcs_screen(screen), "DEMO.SCR"
    )
    installer = build_installer.assemble_installer(
        build_installer._config_text(
            package,
            "bottom",
            len(packed_screen),
        ),
        build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
        screen=packed_screen,
    )
    return installer, package, screen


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
        MockFile("APP.CFG", 0, b"config state"),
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
    preserved = result.file("APP.CFG")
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


def case_read_failure(installer: bytes, package: bytes) -> None:
    result = run_installer(
        installer, [source(package)], start_slot=SOURCE_SLOT, faults={"read": 1}
    )
    check(result.result_bc == 1, "failed package read reported success")
    check(not result.named("WRITE"), "failed package read mutated XFS")


def case_rollback_unlink_failure(installer: bytes, package: bytes) -> None:
    result = run_installer(
        installer,
        [source(package)],
        start_slot=SOURCE_SLOT,
        faults={"write": 1, "unlink": 1},
    )
    check(result.result_bc == 1, "failed rollback unlink reported success")
    unlinks = result.named("UNLINK")
    check(len(unlinks) == 1 and unlinks[0].failed,
          "rollback unlink fault was not exercised")
    residue = result.file(TEMP_NAME)
    check(residue is not None and not residue.committed,
          "mock did not retain the expected uncommitted rollback residue")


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


def case_split_staging_executes_and_restores_screen() -> int:
    installer, package, screen = build_split_fixture()
    result = run_installer(
        installer,
        [
            split_source(package),
            MockFile(MARKER, 0, b"SPXV" + bytes(VERSION)),
        ],
        start_slot=SOURCE_SLOT,
        initial_screen=screen,
    )
    check(result.result_bc == 0, "split up-to-date run reported failure")
    reads = [call for call in result.named("READ") if call.slot == SOURCE_SLOT]
    check(sum(call.bc for call in reads) == len(package), "split package read was short")
    check(
        any(call.de == 0x4000 for call in reads),
        "split package tail was not read into bitmap staging",
    )
    check(not result.named("WRITE"), "split up-to-date run wrote to XFS")
    panel = set()
    panel_row = spectrum_screen.installer_panel_row("bottom")
    for row in (panel_row, panel_row + 1):
        panel.update(
            range(
                0x5800 + row * 32 + spectrum_screen.INSTALLER_PANEL_X,
                0x5800
                + row * 32
                + spectrum_screen.INSTALLER_PANEL_X
                + spectrum_screen.INSTALLER_PANEL_WIDTH,
            )
        )
        for y in range(row * 8, row * 8 + 8):
            start = 0x4000 + spectrum_screen._bitmap_offset(
                y, spectrum_screen.INSTALLER_PANEL_X
            )
            panel.update(
                range(start, start + spectrum_screen.INSTALLER_PANEL_WIDTH)
            )
    for offset, expected in enumerate(screen):
        address = 0x4000 + offset
        if address not in panel:
            check(
                result.memory[address] == expected,
                f"split staging corrupted SCR byte ${address:04X}",
            )
    return len(package)


def case_primary_boundary_does_not_enter_screen_staging() -> None:
    """Exactly $9400 bytes end at $FFFF; only larger packages may spill."""
    package = bytes(installer_package.PRIMARY_PACKAGE_SIZE)
    installer = build_installer.assemble_installer(
        build_installer._config_text(package, "bottom"),
        build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
    )
    result = run_installer(
        installer,
        [
            MockFile(
                PACKAGE_NAME,
                SOURCE_SLOT,
                package,
                address=installer_package.copy_buffer_for_package(len(package)),
            )
        ],
        start_slot=SOURCE_SLOT,
    )
    check(result.result_bc == 1, "invalid boundary package was accepted")
    reads = [call for call in result.named("READ") if call.slot == SOURCE_SLOT]
    check(sum(call.bc for call in reads) == len(package), "boundary read was short")
    check(
        not any(
            call.de < installer_package.copy_buffer_for_package(len(package))
            for call in reads
        ),
        "exact primary boundary incorrectly entered screen staging",
    )
    check(not result.named("WRITE"), "invalid boundary package mutated XFS")


def case_runtime_rejects_launcher_cardinality(package: bytes) -> None:
    for label, record, flags in (
        ("missing", 0, 0),
        ("duplicate", 1, installer_package.FLAG_LAUNCHER),
    ):
        corrupt = bytearray(package)
        corrupt[
            installer_package.HEADER_SIZE
            + record * installer_package.ENTRY_SIZE
            + 14
        ] = flags
        candidate = bytes(corrupt)
        installer = build_installer.assemble_installer(
            build_installer._config_text(candidate, "bottom"),
            build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
        )
        result = run_installer(
            installer, [source(candidate)], start_slot=SOURCE_SLOT
        )
        check(result.result_bc == 1, f"runtime accepted {label} launcher")
        check(not result.named("WRITE"), f"{label} launcher mutated XFS")


def case_runtime_reserves_only_exact_boot_name(package: bytes) -> None:
    name_offset = (
        installer_package.HEADER_SIZE + installer_package.ENTRY_SIZE + 16
    )
    length_offset = name_offset - 1
    for name, accepted in (
        ("boot.zx", False),
        ("BOOT.ZX", False),
        ("A.ZX", True),
        ("1GAME", True),
        ("BOOT.ZXY", True),
    ):
        candidate = bytearray(package)
        encoded = name.encode("ascii")
        candidate[length_offset] = len(encoded)
        candidate[name_offset : name_offset + 16] = encoded.ljust(16, b"\0")
        candidate = bytes(candidate)
        installer = build_installer.assemble_installer(
            build_installer._config_text(candidate, "bottom"),
            build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
        )
        result = run_installer(
            installer, [source(candidate)], start_slot=SOURCE_SLOT
        )
        if accepted:
            check(result.result_bc == 0, f"runtime rejected legal name {name}")
            installed = result.file(name)
            check(installed is not None and not installed.name.startswith("(unlinked)"),
                  f"runtime did not install legal name {name}")
        else:
            check(result.result_bc == 1, f"runtime accepted reserved name {name}")
            check(not result.named("WRITE"),
                  f"reserved name {name} mutated XFS")


def main() -> int:
    installer, package, launcher, payload = build_fixture()
    case_fresh_install(installer, package, launcher, payload)
    case_already_current(installer, package, launcher, payload)
    case_update_in_place(installer, package, launcher, payload)
    case_write_failure(installer, package)
    case_read_failure(installer, package)
    case_rollback_unlink_failure(installer, package)
    case_commit_failure(installer, package)
    case_late_commit_failure_has_no_current_marker(installer, package)
    case_wrong_current_slot(installer, package)
    case_runtime_rejects_launcher_cardinality(package)
    case_runtime_reserves_only_exact_boot_name(package)
    case_primary_boundary_does_not_enter_screen_staging()
    split_size = case_split_staging_executes_and_restores_screen()
    print(
        "SPXI installer emulated-ROM gate: PASS "
        f"({len(installer)} byte runtime, {len(package)} byte package, "
        f"{split_size} byte split package)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
