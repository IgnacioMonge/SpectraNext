"""Executable gate: run a compiled SPXI installer against the emulated ROM.

`test_installer_artifact.py` is static. This one runs the real Z80 image and
asserts on the journalled jump-table calls: that the package is opened on the
Resource Index slot with the documented flags, that every destination lookup
pins slot 0, that a new local file is created with `$0302` on a replace temporary, committed
once and renamed over the final path, that an existing destination is never
`O_TRUNC`'d, and that a failed write or commit removes the replace temporary.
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
REPLACE_NAME = "SPXI.TMP"
LAUNCHER = f"{STEM}.ZX"
DATA_NAME = f"{STEM}.DAT"
MARKER = f"{STEM}.VER"
VERSION = (1, 2, 3)
OLDER = (1, 2, 2)
IDENTITY = "DEMO 1.2.3-DEV.4"
_, IDENTITY_PANEL_WIDTH = spectrum_screen.installer_panel_geometry(IDENTITY)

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


def build_fixture(force_install: bool = False) -> tuple[bytes, bytes, bytes, bytes]:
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
    package, packed_entries = installer_package.build_package(entries, VERSION)
    installer = build_installer.assemble_installer(
        build_installer._config_text(
            package,
            "bottom",
            force_install=force_install,
            panel_width=IDENTITY_PANEL_WIDTH,
        ),
        build_installer._paths_text(
            PACKAGE_NAME,
            TEMP_NAME,
            build_installer.entry_progress_targets(
                packed_entries, IDENTITY_PANEL_WIDTH
            ),
            identity=IDENTITY,
        ),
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


PAGED_STEM = "DEMOAPP1"
PAGED_PACKAGE = f"{PAGED_STEM}.PKG"
PAGED_TEMP = f"{PAGED_STEM}.$$$"
PAGED_LAUNCHER = f"{PAGED_STEM}.ZX"
PAGED_DATA_A = f"{PAGED_STEM}.OVL"
PAGED_DATA_B = f"{PAGED_STEM}.DAT"
PAGED_MARKER = f"{PAGED_STEM}.VER"
# The shipped Demoapp1 package. Its 1 KiB displaced prefix plus 3,420 byte tail
# span 4,444 bytes of cartridge SRAM, so staging crosses one page boundary.
PAGED_PACKAGE_SIZE = 41148
# One byte beyond the two-page staging boundary forces a third page. Its
# alternate mock tail is consumed before Page A shadows it at $4000.
THREE_PAGE_PACKAGE_SIZE = 44641
# Preloaded metadata for a paging run must sit outside the three page banks.
PAGED_SPARE = 0x5C20


def paged_entries(launcher, payload_a, payload_b):
    return (
        installer_package.InputEntry(
            "LOAD", PAGED_LAUNCHER, launcher, installer_package.FLAG_LAUNCHER
        ),
        installer_package.InputEntry("DATA", PAGED_DATA_A, payload_a),
        installer_package.InputEntry("DATA", PAGED_DATA_B, payload_b),
        installer_package.InputEntry(
            "VERS",
            PAGED_MARKER,
            b"SPXV" + bytes(VERSION),
            installer_package.FLAG_VERSION,
        ),
    )


def build_paged_fixture(package_size=PAGED_PACKAGE_SIZE):
    """A real-size package whose SRAM staging crosses a cartridge page."""

    launcher = build_installer.build_local_launcher(PAGED_STEM, "DEMOAPP1.tap")
    payload_a = random.Random(0x53485452).randbytes(19000)
    size_b = 19000
    entries = ()
    package = b""
    for _ in range(8):
        payload_b = random.Random(0x53485453).randbytes(size_b)
        entries = paged_entries(launcher, payload_a, payload_b)
        package, _ = installer_package.build_package(entries, VERSION)
        delta = package_size - len(package)
        if not delta:
            break
        size_b += delta
    check(
        len(package) == package_size,
        f"paged fixture is {len(package)} bytes, wanted {package_size}",
    )
    staged = 1024 + len(package) - installer_package.SPLIT_PRIMARY_PACKAGE_SIZE
    check(
        staged > 0x1000,
        f"paged fixture stages {staged} bytes and never crosses a page",
    )
    screen = bytes((offset * 7 + 29) & 0xFF for offset in range(6912))
    installer = build_installer.assemble_installer(
        build_installer._config_text(package, "bottom"),
        build_installer._paths_text(PAGED_PACKAGE, PAGED_TEMP),
    )
    return installer, package, entries, screen


def crc16(data):
    """CRC-16/CCITT-FALSE, the checksum the emulated ROM keeps per file."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = (
                ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
            )
    return crc


def paged_files(package, marker, tail_address=0x3000, source_slot=SOURCE_SLOT):
    """Source, temp and destinations for a paging run.

    The 64K test image cannot hold a second copy of a 41 KiB package, so the
    source is read as a self-copy into the installer's own staging buffer and
    the temp is a write sink: it records the exact byte stream written to it as
    a length plus CRC-16/CCITT instead of storing it. Destinations are sinks
    too. Nothing here is read back after the staging phase.
    """

    split_at = installer_package.SPLIT_PRIMARY_PACKAGE_SIZE
    return [
        MockFile(
            PAGED_PACKAGE,
            source_slot,
            package,
            address=installer_package.COPY_BUFFER,
            split_at=split_at,
            tail_address=tail_address,
        ),
        MockFile(
            PAGED_TEMP,
            0,
            b"",
            address=PAGED_SPARE,
            capacity=len(package),
            sink=True,
            committed=False,
        ),
        MockFile(PAGED_MARKER, 0, b"SPXV" + bytes(marker), address=PAGED_SPARE + 0x40),
        MockFile(PAGED_LAUNCHER, 0, b"", address=PAGED_SPARE + 0x80, sink=True),
        MockFile(PAGED_DATA_A, 0, b"", address=PAGED_SPARE + 0x80, sink=True),
        MockFile(PAGED_DATA_B, 0, b"", address=PAGED_SPARE + 0x80, sink=True),
    ]


def assert_paged_screen(result, screen, label):
    panel = installer_panel_addresses("bottom")
    for offset, expected in enumerate(screen):
        address = 0x4000 + offset
        if address not in panel:
            check(
                result.memory[address] == expected,
                f"{label}: SRAM staging corrupted SCR byte ${address:04X}",
            )


def assert_pages_released(result, label):
    check(result.page_fault == 0, f"{label}: the ROM page model reported misuse")
    check(
        not result.leaked_pages,
        f"{label}: cartridge pages {result.leaked_pages} were never freed",
    )


def assert_slot_discipline(result) -> None:
    """Source lookups run on slot 2, everything the installer writes on slot 0."""
    for call in result.calls:
        if call.name == "SETMOUNTPOINT":
            check(
                call.a in (0, SOURCE_SLOT),
                f"unexpected mount slot {call.a}",
            )
            continue
        if call.name in ("OPEN", "UNLINK", "CHMOD", "MKDIR", "OPENDIR", "RENAME"):
            expected = SOURCE_SLOT if call.path == PACKAGE_NAME else 0
            check(
                call.slot == expected,
                f"{call.name} {call.path!r} ran on slot {call.slot}, wanted {expected}",
            )


def assert_replace_verified_before_rename(result) -> None:
    """VCLOSE → CHMOD REPLACE → OPEN RDONLY REPLACE → LSEEK_END → VCLOSE → RENAME."""
    phase = "idle"
    renames = 0
    for call in result.calls:
        if call.failed:
            if call.name == "RENAME":
                phase = "idle"
            continue
        if call.name == "VCLOSE":
            if phase in ("sized", "verifying"):
                phase = "closed_verify"
            else:
                phase = "closed_write"
        elif (
            call.name == "CHMOD" and call.path == REPLACE_NAME and call.de == XFS_COMMIT
        ):
            check(
                phase == "closed_write",
                "CHMOD REPLACE ran before VCLOSE of the replace temporary",
            )
            phase = "committed"
        elif (
            phase == "committed"
            and call.name == "OPEN"
            and call.path == REPLACE_NAME
            and call.de == O_RDONLY
        ):
            phase = "verifying"
        elif phase == "verifying" and call.name == "LSEEK" and (call.bc & 0xFF) == 2:
            phase = "sized"
        elif call.name == "RENAME":
            check(
                phase == "closed_verify",
                "RENAME ran before VCLOSE → CHMOD → size+CRC verify → VCLOSE",
            )
            phase = "idle"
            renames += 1
    check(renames >= 1, "no successful RENAME to sequence-check")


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
        created == {TEMP_NAME, REPLACE_NAME},
        f"unexpected set of created files: {sorted(created)}",
    )
    for name in (LAUNCHER, DATA_NAME, MARKER):
        check(
            not any(
                c.path == name and c.de in (O_WRONLY_TRUNC, O_WRONLY_CREATE_TRUNC)
                for c in result.named("OPEN")
            ),
            f"{name} was opened for truncate/create; replace must use {REPLACE_NAME}",
        )

    # XFS is overlayed: RENAME publishes the name but can leave the entry
    # RAM-only, which survives a reset and dies on a power cut. Every
    # published entry is committed, not just the replace temporary.
    committed = {c.path for c in result.named("CHMOD") if c.de == XFS_COMMIT}
    check(
        committed == {REPLACE_NAME, LAUNCHER, DATA_NAME, MARKER},
        f"committed set is {sorted(committed)}",
    )
    renamed = [c for c in result.named("RENAME") if not c.failed]
    check(len(renamed) == 3, f"expected 3 successful RENAMEs, got {len(renamed)}")
    check(
        all(c.path == REPLACE_NAME for c in renamed),
        "RENAME source must be the replace temporary",
    )
    seeks = [c for c in result.named("LSEEK") if (c.bc & 0xFF) == 2]
    check(
        len(seeks) >= 3,
        "replace-temp verify must bind length with LSEEK_END",
    )
    assert_replace_verified_before_rename(result)

    check(
        result.file(TEMP_NAME) is None
        or result.file(TEMP_NAME).name.startswith("(unlinked)"),
        "the staging temporary survived a successful install",
    )
    installed = result.file(LAUNCHER)
    check(
        installed is not None and installed.data == launcher,
        "launcher payload was not restored",
    )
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
    expected = spectrum_screen.installer_overlay(
        bytes(6912),
        "bottom",
        status="READY",
        progress=8,
        panel_width=IDENTITY_PANEL_WIDTH,
    )
    for address in installer_panel_addresses(
        "bottom", panel_width=IDENTITY_PANEL_WIDTH
    ):
        check(
            result.memory[address] == expected[address - 0x4000],
            f"runtime READY panel differs from preview at ${address:04X}",
        )


def case_leftover_committed_replace_temp(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    """Hardware UNLINK of leftover committed SPXI.TMP is EIO $03; truncate, skip CHMOD."""
    result = run_installer(
        installer,
        [
            MockFile(
                REPLACE_NAME, 0, b"STALE-SPXI-TMP", committed=True, capacity=0x0400
            ),
            source(package),
        ],
        start_slot=SOURCE_SLOT,
    )
    check(
        result.result_bc == 0,
        f"leftover committed SPXI.TMP reported BC={result.result_bc}",
    )
    unlinks = [
        call
        for call in result.named("UNLINK")
        if call.slot == 0 and call.path == REPLACE_NAME
    ]
    check(
        unlinks and unlinks[0].failed and unlinks[0].out_a == 0x03,
        "leftover committed SPXI.TMP UNLINK was not EIO $03",
    )
    write_opens = [
        call
        for call in result.named("OPEN")
        if (
            not call.failed
            and call.path == REPLACE_NAME
            and call.de in (O_WRONLY_TRUNC, O_WRONLY_CREATE_TRUNC)
        )
    ]
    check(write_opens, "leftover committed SPXI.TMP was never opened for write")
    check(
        write_opens[0].de == O_WRONLY_TRUNC,
        f"first leftover write OPEN used DE=${write_opens[0].de:04X}, wanted $0202",
    )
    first_rename = next(
        (
            index
            for index, call in enumerate(result.calls)
            if call.name == "RENAME" and not call.failed
        ),
        None,
    )
    check(first_rename is not None, "leftover committed SPXI.TMP never renamed")
    check(
        not any(
            call.name == "CHMOD" and call.path == REPLACE_NAME
            for call in result.calls[:first_rename]
        ),
        "leftover committed SPXI.TMP was CHMOD'd before the first successful RENAME",
    )
    installed = result.file(LAUNCHER)
    check(
        installed is not None and installed.data == launcher,
        "launcher payload was not restored over leftover SPXI.TMP",
    )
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
    leftover = result.file(REPLACE_NAME)
    check(
        leftover is None or leftover.name.startswith("(unlinked)"),
        "leftover committed SPXI.TMP was not renamed away",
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
    check(result.named("LSEEK"), "up-to-date verify must use LSEEK_END")


def case_newer_install_is_preserved(installer: bytes, package: bytes) -> None:
    for version in ((2, 0, 0), (1, 3, 0), (1, 2, 4)):
        local = [
            MockFile(MARKER, 0, b"SPXV" + bytes(version)),
            MockFile(LAUNCHER, 0, b"newer launcher"),
            MockFile(DATA_NAME, 0, b"newer payload"),
        ]
        result = run_installer(installer, [source(package), *local], start_slot=SOURCE_SLOT)
        check(result.result_bc == 0, "newer installation reported failure")
        for operation in ("WRITE", "CHMOD", "UNLINK", "RENAME"):
            check(not result.named(operation), f"newer installation invoked {operation}")
        for entry in local:
            check(result.file(entry.name).data == entry.data, "newer file was changed")


def case_marker_failures_preserve_install(installer: bytes, package: bytes) -> None:
    local = [
        MockFile(MARKER, 0, b"SPXV" + bytes((2, 0, 0)), capacity=0x20),
        MockFile(LAUNCHER, 0, b"newer launcher", capacity=0x200),
        MockFile(DATA_NAME, 0, b"newer payload", capacity=0x200),
    ]
    for operation, occurrence in (("open", 2), ("read", 2), ("close", 2)):
        result = run_installer(
            installer,
            [source(package), *local],
            start_slot=SOURCE_SLOT,
            faults={operation: occurrence},
        )
        check(result.result_bc == 1, f"marker {operation} failure reported success")
        for mutation in ("WRITE", "CHMOD", "UNLINK", "RENAME"):
            check(
                not result.named(mutation),
                f"marker {operation} failure reached {mutation}",
            )
        for entry in local:
            check(
                result.file(entry.name).data == entry.data,
                f"marker {operation} failure changed {entry.name}",
            )

    truncated = [MockFile(MARKER, 0, b"SPX", capacity=0x20), *local[1:]]
    result = run_installer(
        installer, [source(package), *truncated], start_slot=SOURCE_SLOT
    )
    check(result.result_bc == 1, "truncated marker reported success")
    check(not result.named("WRITE"), "truncated marker reached installation writes")


def case_interrupt_contract(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    files = [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION)),
        MockFile(LAUNCHER, 0, launcher),
        MockFile(DATA_NAME, 0, payload),
    ]
    for enabled in (False, True):
        result = run_installer(
            installer, files, start_slot=SOURCE_SLOT,
            interrupts_enabled=enabled,
        )
        check(result.result_bc == 0, f"IFF={int(enabled)} run failed")
        check(
            result.interrupt_fault == 0,
            f"IFF={int(enabled)} reached a paged ROM call with interrupts enabled",
        )
        check(
            result.final_iff == int(enabled),
            f"IFF={int(enabled)} was not restored on return",
        )


def case_single_entry_current() -> None:
    """A marker carrying the sole launcher flag has no immutable entries."""
    package, _ = installer_package.build_package(
        (
            installer_package.InputEntry(
                "VERS",
                MARKER,
                b"SPXV" + bytes(VERSION),
                installer_package.FLAG_VERSION | installer_package.FLAG_LAUNCHER,
            ),
        ),
        VERSION,
    )
    installer = build_installer.assemble_installer(
        build_installer._config_text(package, "bottom"),
        build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
    )
    result = run_installer(
        installer,
        [source(package), MockFile(MARKER, 0, b"SPXV" + bytes(VERSION))],
        start_slot=SOURCE_SLOT,
    )
    check(result.result_bc == 0, "single-entry current package reported failure")
    check(
        [call.path for call in result.named("OPEN")] == [PACKAGE_NAME, MARKER],
        "single-entry current package walked past its final marker",
    )
    check(not result.named("WRITE"), "single-entry current package mutated XFS")


def case_current_marker_repairs_payload(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    for label, local_data in (("missing", None), ("corrupt", b"x" * len(payload))):
        files = [
            source(package),
            MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x20),
            MockFile(LAUNCHER, 0, launcher, capacity=0x200),
        ]
        if local_data is not None:
            files.append(MockFile(DATA_NAME, 0, local_data, capacity=0x200))
        result = run_installer(installer, files, start_slot=SOURCE_SLOT)
        check(result.result_bc == 0, f"{label} payload repair reported failure")
        repaired = result.file(DATA_NAME)
        check(
            repaired is not None and repaired.data == payload,
            f"current marker hid a {label} payload",
        )
        check(result.named("WRITE"), f"{label} payload did not trigger repair")


def case_force_install(package: bytes, launcher: bytes, payload: bytes) -> None:
    installer, _, _, _ = build_fixture(force_install=True)
    files = [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x20),
        MockFile(LAUNCHER, 0, launcher, capacity=0x200),
        MockFile(DATA_NAME, 0, payload, capacity=0x200),
    ]
    result = run_installer(installer, files, start_slot=SOURCE_SLOT)
    check(result.result_bc == 0, "forced development install reported failure")
    check(result.named("WRITE"), "forced development install skipped the transaction")
    check(result.file(DATA_NAME).data == payload, "forced install changed the payload")


def case_update_in_place(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    files = [
        source(package),
        # Development rebuilds can change TAP/OVL offsets without changing the
        # product version. The immutable-file check must still refresh them.
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x0020),
        MockFile(LAUNCHER, 0, b"stale", capacity=0x0200),
        MockFile(DATA_NAME, 0, b"stale", capacity=0x0200),
        MockFile("APP.CFG", 0, b"config state"),
    ]
    result = run_installer(installer, files, start_slot=SOURCE_SLOT)
    check(result.result_bc == 0, "update run reported failure")
    assert_write_descriptors(result)
    assert_replace_verified_before_rename(result)
    for name in (LAUNCHER, DATA_NAME, MARKER):
        check(
            not any(
                c.path == name and c.de in (O_WRONLY_TRUNC, O_WRONLY_CREATE_TRUNC)
                for c in result.named("OPEN")
            ),
            f"{name} was truncated in place; Q13 replace must not open it for write",
        )
    check(
        {c.path for c in result.named("CHMOD") if c.de == XFS_COMMIT}
        == {REPLACE_NAME, LAUNCHER, DATA_NAME, MARKER},
        "an update must commit the replace temporary and every published path",
    )
    check(
        len([c for c in result.named("RENAME") if not c.failed]) == 3,
        "update did not rename the committed temporary over each existing dest",
    )
    preserved = result.file("APP.CFG")
    check(
        preserved is not None and preserved.data == b"config state",
        "the update touched unrelated mutable state",
    )
    check(result.file(DATA_NAME).data == payload, "update did not refresh the payload")


def case_silent_write_corruption_stops_before_marker(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    def write_paths(result) -> list[str]:
        live: dict[int, str] = {}
        paths: list[str] = []
        for call in result.calls:
            if call.name == "OPEN" and not call.failed:
                live[call.out_a] = call.path
            elif call.name == "WRITE":
                paths.append(live.get(call.a, ""))
            elif call.name == "VCLOSE":
                live.pop(call.a, None)
        return paths

    def stale_files() -> list[MockFile]:
        return [
            source(package),
            MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x0020),
            MockFile(LAUNCHER, 0, b"stale", capacity=0x0200),
            MockFile(DATA_NAME, 0, b"stale", capacity=0x0200),
        ]

    control = run_installer(installer, stale_files(), start_slot=SOURCE_SLOT)
    replace_writes = [
        index
        for index, path in enumerate(write_paths(control), 1)
        if path == REPLACE_NAME
    ]
    check(
        len(replace_writes) == 3,
        f"control run did not isolate replace-temp writes: {replace_writes}",
    )
    data_writes = [replace_writes[1]]

    result = run_installer(
        installer,
        stale_files(),
        start_slot=SOURCE_SLOT,
        faults={"corrupt": data_writes[0]},
    )
    check(result.result_bc == 1, "silently corrupted final bytes were accepted")
    check(
        len([c for c in result.named("RENAME") if not c.failed]) == 1,
        "a corrupt replace temporary was renamed over the destination",
    )
    installed = result.file(DATA_NAME)
    check(
        installed is not None and installed.data == b"stale",
        "OLD destination was replaced before the corrupt temporary was rejected",
    )


def case_rename_failure_keeps_destination(installer: bytes, package: bytes) -> None:
    files = [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x20),
        MockFile(LAUNCHER, 0, b"stale", capacity=0x0200),
        MockFile(DATA_NAME, 0, b"stale", capacity=0x0200),
    ]
    result = run_installer(
        installer, files, start_slot=SOURCE_SLOT, faults={"rename": 1}
    )
    check(result.result_bc == 1, "a failed RENAME must fail the installer")
    check(
        result.file(LAUNCHER) is not None and result.file(LAUNCHER).data == b"stale",
        "failed RENAME replaced OLD",
    )
    leftover = result.file(REPLACE_NAME)
    check(
        leftover is not None and leftover.name == REPLACE_NAME and leftover.committed,
        "cleanup UNLINK of committed replace temp must leave flash leftover",
    )


def case_short_write_is_completed(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    result = run_installer(
        installer, [source(package)], start_slot=SOURCE_SLOT, faults={"short": 1}
    )
    check(result.result_bc == 0, "a short WRITE must be completed by write_exact")
    shorts = [
        c
        for c in result.named("WRITE")
        if not c.failed and c.out_bc and c.out_bc < c.bc
    ]
    check(shorts, "short-write fault was not exercised")
    check(
        result.file(DATA_NAME) is not None and result.file(DATA_NAME).data == payload,
        "short WRITE left an incomplete destination",
    )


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


def case_replace_unlink_failure_stops_install(installer: bytes, package: bytes) -> None:
    result = run_installer(
        installer, [source(package)], start_slot=SOURCE_SLOT, faults={"unlink": 1}
    )
    check(result.result_bc == 1, "a failed leftover UNLINK must fail the installer")
    unlinks = result.named("UNLINK")
    check(
        unlinks and unlinks[0].failed and unlinks[0].path == REPLACE_NAME,
        "store_target leftover UNLINK fault was not exercised",
    )
    check(
        not any(c.name == "RENAME" and not c.failed for c in result.calls),
        "a failed leftover UNLINK still renamed over the destination",
    )
    for name in (LAUNCHER, DATA_NAME, MARKER):
        entry = result.file(name)
        check(
            entry is None or entry.name.startswith("(unlinked)"),
            f"{name} was published after leftover UNLINK failed",
        )


def case_rollback_unlink_failure(installer: bytes, package: bytes) -> None:
    result = run_installer(
        installer,
        [source(package)],
        start_slot=SOURCE_SLOT,
        faults={"write": 1, "unlink": 1},
    )
    check(result.result_bc == 1, "failed rollback unlink reported success")
    unlinks = result.named("UNLINK")
    check(
        len(unlinks) == 1 and unlinks[0].failed,
        "rollback unlink fault was not exercised",
    )
    residue = result.file(TEMP_NAME)
    check(
        residue is not None and not residue.committed,
        "mock did not retain the expected uncommitted rollback residue",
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
            f"{name} was published although commit of the replace temporary failed",
        )
    leftover = result.file(REPLACE_NAME) or result.file(f"(unlinked){REPLACE_NAME}")
    check(
        leftover is None or leftover.name.startswith("(unlinked)"),
        "a failed commit left the replace temporary behind",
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


def case_resource_mount(installer: bytes, package: bytes) -> None:
    """Load Resource URL may select a source other than the Index's slot 2."""
    for slot in (1, 2, 3):
        result = run_installer(
            installer, [MockFile(PACKAGE_NAME, slot, package)],
            start_slot=slot, mounted=(0, slot),
        )
        check(
            result.result_bc == 0,
            f"installer failed when the resource slot was {slot}",
        )
        opened = result.first("OPEN")
        check(
            opened is not None and opened.slot == slot and not opened.failed,
            f"package OPEN ran on slot {opened.slot if opened else None}",
        )
        check(
            all(call.slot == 0 for call in result.calls
                if call.name in ("WRITE", "CHMOD", "RENAME", "UNLINK")),
            "installer mutated the resource mount",
        )
        check(result.file(DATA_NAME) is not None, "local payload missing")


def installer_panel_addresses(
    placement, panel_width=spectrum_screen.INSTALLER_PANEL_WIDTH
):
    panel = set()
    panel_row = spectrum_screen.installer_panel_row(placement)
    panel_x = spectrum_screen.installer_panel_x(panel_width)
    for row in (panel_row, panel_row + 1):
        panel.update(
            range(
                0x5800 + row * 32 + panel_x,
                0x5800 + row * 32 + panel_x + panel_width,
            )
        )
        for y in range(row * 8, row * 8 + 8):
            first = 0x4000 + spectrum_screen._bitmap_offset(
                y, panel_x
            )
            panel.update(range(first, first + panel_width))
    return panel


def case_paged_staging_round_trip():
    """SRAM reservation preserves a non-Index mount; missing payload needs repair."""

    installer, package, _entries, screen = build_paged_fixture()
    result = run_installer(
        installer,
        paged_files(package, VERSION, source_slot=3),
        start_slot=3,
        mounted=(0, 3),
        initial_screen=screen,
        faults={"write": 1},
        paging=True,
    )
    check(result.result_bc == 1, "missing paged payload was accepted as current")
    assert_pages_released(result, "paged staging")
    check(
        result.phase_fault == 0,
        "the installer returned to the source slot after its first XFS write",
    )
    check(
        len(result.mapped_pages) == 2 and len(set(result.mapped_pages)) == 2,
        f"staging did not use two distinct cartridge pages: {result.mapped_pages}",
    )
    # The displaced prefix must come back out of cartridge SRAM byte for byte:
    # the installer validated the SPXI header from it, and it is still in RAM.
    buffer = installer_package.COPY_BUFFER
    check(
        result.memory[buffer : buffer + 1024] == package[:1024],
        "the displaced staging prefix was not restored byte for byte",
    )
    temp = result.file(f"(unlinked){PAGED_TEMP}")
    check(
        temp is not None,
        "missing paged payload did not enter the repair transaction",
    )
    assert_paged_screen(result, screen, "paged staging")
    return len(package)


def case_three_page_staging_round_trip():
    """A package beyond two-page capacity maps and releases a third page."""

    installer, package, _entries, screen = build_paged_fixture(
        THREE_PAGE_PACKAGE_SIZE
    )
    result = run_installer(
        installer,
        paged_files(package, VERSION, tail_address=0x4000),
        start_slot=SOURCE_SLOT,
        initial_screen=screen,
        faults={"write": 1},
        paging=True,
    )
    check(result.result_bc == 1, "missing three-page payload was accepted as current")
    assert_pages_released(result, "three-page staging")
    check(
        result.phase_fault == 0,
        "three-page staging returned to the source slot after its first XFS write",
    )
    check(
        len(result.mapped_pages) == 3 and len(set(result.mapped_pages)) == 3,
        f"staging did not use three distinct cartridge pages: {result.mapped_pages}",
    )
    buffer = installer_package.COPY_BUFFER
    check(
        result.memory[buffer : buffer + 1024] == package[:1024],
        "three-page staging prefix was not restored byte for byte",
    )
    return len(package)


def case_paged_cache_writes_exact_temp():
    """The cached temp must be the package, byte for byte, through SRAM.

    A stale marker drives the second half of the staging path: the retained
    tail is bounced back out of cartridge SRAM and written to XFS. The mock
    records the exact stream. The fourth OPEN is the install phase reopening
    the temp; faulting it stops the run there, because the 64K test image has
    no room to serve 41 KiB of temp reads once the staging buffer is reused.
    """

    installer, package, _entries, screen = build_paged_fixture()
    result = run_installer(
        installer,
        paged_files(package, OLDER),
        start_slot=SOURCE_SLOT,
        initial_screen=screen,
        faults={"open": 4},
        paging=True,
    )
    temp = result.file(PAGED_TEMP) or result.file(f"(unlinked){PAGED_TEMP}")
    check(temp is not None, "the temporary package is missing from the mock")
    check(
        temp.written == len(package) and temp.crc == crc16(package),
        f"cached temp stream was {temp.written} bytes crc ${temp.crc:04X}, "
        f"wanted {len(package)} bytes crc ${crc16(package):04X}",
    )
    check(result.result_bc == 1, "the injected install failure was not reported")
    assert_pages_released(result, "failed paged install")
    check(
        result.phase_fault == 0,
        "the installer returned to the source slot after its first XFS write",
    )
    check(
        result.file(f"(unlinked){PAGED_TEMP}") is not None,
        "a failed paged install left its temporary package behind",
    )
    assert_paged_screen(result, screen, "failed paged install")


def case_paged_failure_releases_pages():
    """A mid-staging read failure must still hand every page back."""

    installer, package, _entries, screen = build_paged_fixture()
    result = run_installer(
        installer,
        paged_files(package, OLDER),
        start_slot=SOURCE_SLOT,
        initial_screen=screen,
        faults={"read": 8},
        paging=True,
    )
    check(result.result_bc == 1, "a failed paged fetch reported success")
    assert_pages_released(result, "failed paged fetch")
    check(not result.named("WRITE"), "a failed paged fetch mutated XFS")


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
            installer_package.HEADER_SIZE + record * installer_package.ENTRY_SIZE + 14
        ] = flags
        candidate = bytes(corrupt)
        installer = build_installer.assemble_installer(
            build_installer._config_text(candidate, "bottom"),
            build_installer._paths_text(PACKAGE_NAME, TEMP_NAME),
        )
        result = run_installer(installer, [source(candidate)], start_slot=SOURCE_SLOT)
        check(result.result_bc == 1, f"runtime accepted {label} launcher")
        check(not result.named("WRITE"), f"{label} launcher mutated XFS")


def case_runtime_reserves_only_exact_boot_name(package: bytes) -> None:
    name_offset = installer_package.HEADER_SIZE + installer_package.ENTRY_SIZE + 16
    length_offset = name_offset - 1
    for name, accepted in (
        ("boot.zx", False),
        ("BOOT.ZX", False),
        ("SPXI.TMP", False),
        ("spxi.tmp", False),
        (TEMP_NAME, False),
        ("A.ZX", True),
        ("1GAME", True),
        ("BOOT.ZXY", True),
        ("SPXI.TMX", True),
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
        result = run_installer(installer, [source(candidate)], start_slot=SOURCE_SLOT)
        if accepted:
            check(result.result_bc == 0, f"runtime rejected legal name {name}")
            installed = result.file(name)
            check(
                installed is not None and not installed.name.startswith("(unlinked)"),
                f"runtime did not install legal name {name}",
            )
        else:
            check(result.result_bc == 1, f"runtime accepted reserved name {name}")
            check(not result.named("WRITE"), f"reserved name {name} mutated XFS")


def main() -> int:
    installer, package, launcher, payload = build_fixture()
    case_fresh_install(installer, package, launcher, payload)
    case_leftover_committed_replace_temp(installer, package, launcher, payload)
    case_already_current(installer, package, launcher, payload)
    case_newer_install_is_preserved(installer, package)
    case_marker_failures_preserve_install(installer, package)
    case_interrupt_contract(installer, package, launcher, payload)
    case_single_entry_current()
    case_current_marker_repairs_payload(installer, package, launcher, payload)
    case_force_install(package, launcher, payload)
    case_update_in_place(installer, package, launcher, payload)
    case_silent_write_corruption_stops_before_marker(
        installer, package, launcher, payload
    )
    case_rename_failure_keeps_destination(installer, package)
    case_short_write_is_completed(installer, package, launcher, payload)
    case_write_failure(installer, package)
    case_read_failure(installer, package)
    case_replace_unlink_failure_stops_install(installer, package)
    case_rollback_unlink_failure(installer, package)
    case_commit_failure(installer, package)
    case_late_commit_failure_has_no_current_marker(installer, package)
    case_resource_mount(installer, package)
    case_runtime_rejects_launcher_cardinality(package)
    case_runtime_reserves_only_exact_boot_name(package)
    case_primary_boundary_does_not_enter_screen_staging()
    paged_size = case_paged_staging_round_trip()
    three_page_size = case_three_page_staging_round_trip()
    case_paged_cache_writes_exact_temp()
    case_paged_failure_releases_pages()
    print(
        "SPXI installer emulated-ROM gate: PASS "
        f"({len(installer)} byte runtime, {len(package)} byte package, "
        f"{paged_size}/{three_page_size} byte paged packages)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
