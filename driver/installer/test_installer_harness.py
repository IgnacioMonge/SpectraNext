"""Executable gate: run a compiled SPXI v2 installer against the emulated ROM.

`test_installer_artifact.py` is static. This one runs the real Z80 image and
asserts on the journalled jump-table calls and the final file table: that the
package is opened on the Resource Index slot with the documented flags, read
whole into ROM-reserved SRAM pages and closed before any local call, that every
destination lookup pins slot 0, that each file is expanded block by block into
a `$0302` replace temporary that is committed once, verified and renamed over
the final path, that an existing destination is never `O_TRUNC`'d, that a
failed write or commit removes the replace temporary, and that every SRAM page
goes back to the allocator on success and on failure.

Every run is a paging run: the mock backs the 25 allocator pages and every file
the installer creates with ZX Next pages, so packages that need many SRAM pages
and files larger than the 64K test image install end to end. Created files are
checked by length and by the CRC of the byte stream written to them.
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
# Firmware 1.4 leaves the caller's page A in A when UNLINK/CHMOD/RENAME fail.
# A reserved-page number proves the installer decides on carry alone.
PAGE_A = 0xC3
# Large sources sit above the installer's fetch bounce buffer, which is the
# only RAM the fetch phase writes besides the SRAM window.
LARGE_SOURCE = installer_package.OUT_BASE + 0x400
LARGE_SOURCE_LIMIT = 0x10000 - LARGE_SOURCE


class GateError(SystemExit):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise GateError(f"installer harness gate: {message}")


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE, the checksum the emulated ROM keeps per file."""
    return installer_package.crc16_ccitt(data)


def assemble(package: bytes, **config) -> bytes:
    return build_installer.assemble_installer(
        build_installer._config_text(package, "bottom", **config),
        build_installer._paths_text(PACKAGE_NAME),
    )


def build_fixture(
    force_install: bool = False, block_raw_max: int = installer_package.BLOCK_RAW_MAX
) -> tuple[bytes, bytes, bytes, bytes]:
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
    package, packed_entries = installer_package.build_package(
        entries, VERSION, block_raw_max=block_raw_max
    )
    installer = build_installer.assemble_installer(
        build_installer._config_text(
            package,
            "bottom",
            force_install=force_install,
            panel_width=IDENTITY_PANEL_WIDTH,
        ),
        build_installer._paths_text(
            PACKAGE_NAME,
            build_installer.entry_progress_targets(
                packed_entries, IDENTITY_PANEL_WIDTH
            ),
            identity=IDENTITY,
        ),
    )
    return installer, package, launcher, payload


def source(package: bytes, slot: int = SOURCE_SLOT) -> MockFile:
    if len(package) > 0x0800:
        check(len(package) <= LARGE_SOURCE_LIMIT, "fixture package exceeds the image")
        return MockFile(PACKAGE_NAME, slot, package, address=LARGE_SOURCE)
    return MockFile(PACKAGE_NAME, slot, package)


def run(installer: bytes, files: list[MockFile], **options):
    options.setdefault("start_slot", SOURCE_SLOT)
    options.setdefault("firmware_14_page_a", PAGE_A)
    return run_installer(installer, files, paging=True, **options)


def live(result, name: str):
    entry = result.file(name)
    return entry if entry is not None and not entry.name.startswith("(unlinked)") else None


def installed(result, name: str, data: bytes) -> bool:
    """The live file holds exactly `data`: its bytes, or for a created paged
    file its size and the length and CRC of the one stream written to it."""
    entry = live(result, name)
    if entry is None:
        return False
    if not entry.paged:
        return entry.data == data
    return (
        entry.size == len(data)
        and entry.written == len(data)
        and entry.crc == crc16(data)
    )


def assert_pages_released(result, label: str) -> None:
    check(result.page_fault == 0, f"{label}: the ROM page model reported misuse")
    check(
        not result.leaked_pages,
        f"{label}: cartridge pages {result.leaked_pages} were never freed",
    )
    check(not result.mapped_pages, f"{label}: a cartridge page was left mapped")


def assert_slot_discipline(result, source_slot: int = SOURCE_SLOT) -> None:
    """Source lookups run on the resource slot, everything local on slot 0."""
    for call in result.calls:
        if call.name == "SETMOUNTPOINT":
            check(call.a in (0, source_slot), f"unexpected mount slot {call.a}")
            continue
        if call.name in ("OPEN", "UNLINK", "CHMOD", "MKDIR", "OPENDIR", "RENAME"):
            expected = source_slot if call.path == PACKAGE_NAME else 0
            check(
                call.slot == expected,
                f"{call.name} {call.path!r} ran on slot {call.slot}, wanted {expected}",
            )


def assert_two_phases(result, source_slot: int = SOURCE_SLOT) -> None:
    """The package is read whole into SRAM and closed before any local call."""
    check(result.phase_fault == 0, "the installer returned to the source slot")
    source_calls = [
        index
        for index, call in enumerate(result.calls)
        if call.slot == source_slot and call.name in ("OPEN", "READ", "VCLOSE")
    ]
    local_calls = [
        index
        for index, call in enumerate(result.calls)
        if call.name != "SETMOUNTPOINT" and call.slot == 0
    ]
    if source_calls and local_calls:
        check(
            max(source_calls) < min(local_calls),
            "a local XFS call ran before the package was fetched and closed",
        )
    for call in result.calls:
        if call.name == "READ" and call.slot == source_slot:
            check(
                call.de == installer_package.OUT_BASE and call.bc <= 1024,
                f"package READ targeted ${call.de:04X} for {call.bc} bytes",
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
            first = 0x4000 + spectrum_screen._bitmap_offset(y, panel_x)
            panel.update(range(first, first + panel_width))
    return panel


def assert_screen_kept(result, screen: bytes, label: str) -> None:
    panel = installer_panel_addresses("bottom")
    for offset, expected in enumerate(screen):
        address = 0x4000 + offset
        if address not in panel:
            check(
                result.memory[address] == expected,
                f"{label}: the installer changed SCR byte ${address:04X}",
            )


def case_fresh_install(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    result = run(installer, [source(package)])
    check(
        result.calls and result.calls[0].name == "TRAPOFF",
        "the installer did not disarm the ROM's programmable trap before its first call",
    )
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
    assert_two_phases(result)
    assert_write_descriptors(result)
    assert_pages_released(result, "fresh install")

    creates = [c for c in result.named("OPEN") if c.de == O_WRONLY_CREATE_TRUNC]
    check(
        all(c.bc == 0x01B6 for c in creates),
        "creating OPEN must carry mode 0666 in BC",
    )
    created = {c.path for c in creates}
    check(created == {REPLACE_NAME}, f"unexpected set of created files: {sorted(created)}")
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
    check(len(seeks) >= 3, "replace-temp verify must bind length with LSEEK_END")
    assert_replace_verified_before_rename(result)

    check(installed(result, LAUNCHER, launcher), "launcher payload was not restored")
    check(installed(result, DATA_NAME, payload), "data payload was not restored")
    check(
        installed(result, MARKER, b"SPXV" + bytes(VERSION)),
        "version marker was not installed",
    )
    check(
        all(live(result, name).committed for name in (LAUNCHER, DATA_NAME, MARKER)),
        "installed files were left uncommitted in the RAM layer",
    )
    expected = spectrum_screen.installer_overlay(
        bytes(6912),
        "bottom",
        status="READY",
        progress=8,
        panel_width=IDENTITY_PANEL_WIDTH,
    )
    for address in installer_panel_addresses("bottom", panel_width=IDENTITY_PANEL_WIDTH):
        check(
            result.memory[address] == expected[address - 0x4000],
            f"runtime READY panel differs from preview at ${address:04X}",
        )


def case_multi_block_install() -> None:
    """Entries split into many small blocks expand and append in order."""
    installer, package, launcher, payload = build_fixture(block_raw_max=24)
    decoded = installer_package.decode_package(package)
    check(
        min(entry.block_count for entry in decoded[:2]) >= 5,
        "multi-block fixture did not split its entries",
    )
    result = run(installer, [source(package)])
    check(result.result_bc == 0, "multi-block install reported failure")
    check(installed(result, LAUNCHER, launcher), "multi-block launcher differs")
    check(installed(result, DATA_NAME, payload), "multi-block payload differs")
    writes = [c for c in result.named("WRITE") if not c.failed]
    check(
        len(writes) >= sum(entry.block_count for entry in decoded),
        "blocks were not written one expansion at a time",
    )
    assert_replace_verified_before_rename(result)
    assert_pages_released(result, "multi-block install")


def case_leftover_committed_replace_temp(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    """UNLINK of a leftover committed SPXI.TMP carries with page A, not errno;
    the carry alone makes the installer truncate it and skip the second CHMOD."""
    result = run(
        installer,
        [
            MockFile(
                REPLACE_NAME, 0, b"STALE-SPXI-TMP", committed=True, capacity=0x0400
            ),
            source(package),
        ],
    )
    check(result.result_bc == 0, f"leftover committed SPXI.TMP reported BC={result.result_bc}")
    unlinks = [
        call
        for call in result.named("UNLINK")
        if call.slot == 0 and call.path == REPLACE_NAME
    ]
    check(
        unlinks and unlinks[0].failed and unlinks[0].out_a == PAGE_A,
        "leftover committed SPXI.TMP UNLINK did not carry with page A",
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
    check(
        installed(result, LAUNCHER, launcher),
        "launcher payload was not restored over leftover SPXI.TMP",
    )
    check(installed(result, DATA_NAME, payload), "data payload was not restored")
    check(
        installed(result, MARKER, b"SPXV" + bytes(VERSION)),
        "version marker was not installed",
    )
    check(
        all(live(result, name).committed for name in (LAUNCHER, DATA_NAME, MARKER)),
        "installed files were left uncommitted in the RAM layer",
    )
    check(live(result, REPLACE_NAME) is None, "leftover SPXI.TMP was not renamed away")


def current_files(package: bytes, launcher: bytes, payload: bytes) -> list[MockFile]:
    return [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION)),
        MockFile(LAUNCHER, 0, launcher),
        MockFile(DATA_NAME, 0, payload),
    ]


def case_already_current(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    result = run(installer, current_files(package, launcher, payload))
    check(result.result_bc == 0, "up-to-date run reported failure")
    check(not result.named("WRITE"), "up-to-date run wrote to XFS")
    check(not result.named("CHMOD"), "up-to-date run committed something")
    check(result.named("LSEEK"), "up-to-date verify must use LSEEK_END")
    assert_pages_released(result, "up-to-date run")


def case_newer_install_is_preserved(installer: bytes, package: bytes) -> None:
    for version in ((2, 0, 0), (1, 3, 0), (1, 2, 4)):
        local = [
            MockFile(MARKER, 0, b"SPXV" + bytes(version)),
            MockFile(LAUNCHER, 0, b"newer launcher"),
            MockFile(DATA_NAME, 0, b"newer payload"),
        ]
        result = run(installer, [source(package), *local])
        check(result.result_bc == 0, "newer installation reported failure")
        for operation in ("WRITE", "CHMOD", "UNLINK", "RENAME"):
            check(not result.named(operation), f"newer installation invoked {operation}")
        for entry in local:
            check(result.file(entry.name).data == entry.data, "newer file was changed")
        assert_pages_released(result, "newer installation")


def case_marker_failures_preserve_install(installer: bytes, package: bytes) -> None:
    local = [
        MockFile(MARKER, 0, b"SPXV" + bytes((2, 0, 0)), capacity=0x20),
        MockFile(LAUNCHER, 0, b"newer launcher", capacity=0x200),
        MockFile(DATA_NAME, 0, b"newer payload", capacity=0x200),
    ]
    for operation, occurrence in (("open", 2), ("read", 2), ("close", 2)):
        result = run(installer, [source(package), *local], faults={operation: occurrence})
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
        assert_pages_released(result, f"marker {operation} failure")

    truncated = [MockFile(MARKER, 0, b"SPX", capacity=0x20), *local[1:]]
    result = run(installer, [source(package), *truncated])
    check(result.result_bc == 1, "truncated marker reported success")
    check(not result.named("WRITE"), "truncated marker reached installation writes")


def case_interrupt_contract(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    for enabled in (False, True):
        result = run(
            installer,
            current_files(package, launcher, payload),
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
    result = run(
        assemble(package),
        [source(package), MockFile(MARKER, 0, b"SPXV" + bytes(VERSION))],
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
        result = run(installer, files)
        check(result.result_bc == 0, f"{label} payload repair reported failure")
        check(installed(result, DATA_NAME, payload), f"current marker hid a {label} payload")
        check(result.named("WRITE"), f"{label} payload did not trigger repair")


def case_force_install(package: bytes, launcher: bytes, payload: bytes) -> None:
    installer, _, _, _ = build_fixture(force_install=True)
    files = [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x20),
        MockFile(LAUNCHER, 0, launcher, capacity=0x200),
        MockFile(DATA_NAME, 0, payload, capacity=0x200),
    ]
    result = run(installer, files)
    check(result.result_bc == 0, "forced development install reported failure")
    check(result.named("WRITE"), "forced development install skipped the transaction")
    check(installed(result, DATA_NAME, payload), "forced install changed the payload")


def stale_files(package: bytes) -> list[MockFile]:
    return [
        source(package),
        MockFile(MARKER, 0, b"SPXV" + bytes(VERSION), capacity=0x0020),
        MockFile(LAUNCHER, 0, b"stale", capacity=0x0200),
        MockFile(DATA_NAME, 0, b"stale", capacity=0x0200),
    ]


def case_update_in_place(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    # Development rebuilds can change TAP/OVL offsets without changing the
    # product version. The immutable-file check must still refresh them.
    files = [*stale_files(package), MockFile("APP.CFG", 0, b"config state")]
    result = run(installer, files)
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
    check(installed(result, DATA_NAME, payload), "update did not refresh the payload")
    check(installed(result, LAUNCHER, launcher), "update did not refresh the launcher")
    assert_pages_released(result, "update")


def case_silent_write_corruption_stops_before_marker(
    installer: bytes, package: bytes
) -> None:
    def write_paths(result) -> list[str]:
        live_paths: dict[int, str] = {}
        paths: list[str] = []
        for call in result.calls:
            if call.name == "OPEN" and not call.failed:
                live_paths[call.out_a] = call.path
            elif call.name == "WRITE":
                paths.append(live_paths.get(call.a, ""))
            elif call.name == "VCLOSE":
                live_paths.pop(call.a, None)
        return paths

    control = run(installer, stale_files(package))
    replace_writes = [
        index
        for index, path in enumerate(write_paths(control), 1)
        if path == REPLACE_NAME
    ]
    check(
        len(replace_writes) == 3,
        f"control run did not isolate replace-temp writes: {replace_writes}",
    )
    result = run(installer, stale_files(package), faults={"corrupt": replace_writes[1]})
    check(result.result_bc == 1, "silently corrupted final bytes were accepted")
    check(
        len([c for c in result.named("RENAME") if not c.failed]) == 1,
        "a corrupt replace temporary was renamed over the destination",
    )
    check(
        installed(result, DATA_NAME, b"stale"),
        "OLD destination was replaced before the corrupt temporary was rejected",
    )
    assert_pages_released(result, "corrupt replace temporary")


def case_rename_failure_keeps_destination(installer: bytes, package: bytes) -> None:
    result = run(installer, stale_files(package), faults={"rename": 1})
    check(result.result_bc == 1, "a failed RENAME must fail the installer")
    check(installed(result, LAUNCHER, b"stale"), "failed RENAME replaced OLD")
    leftover = live(result, REPLACE_NAME)
    check(
        leftover is not None and leftover.committed,
        "cleanup UNLINK of committed replace temp must leave flash leftover",
    )
    assert_pages_released(result, "failed RENAME")


def case_short_write_is_completed(
    installer: bytes, package: bytes, payload: bytes
) -> None:
    result = run(installer, [source(package)], faults={"short": 1})
    check(result.result_bc == 0, "a short WRITE must be completed by write_exact")
    shorts = [
        c for c in result.named("WRITE") if not c.failed and c.out_bc and c.out_bc < c.bc
    ]
    check(shorts, "short-write fault was not exercised")
    check(installed(result, DATA_NAME, payload), "short WRITE left an incomplete destination")


def case_write_failure(installer: bytes, package: bytes) -> None:
    result = run(installer, [source(package)], faults={"write": 1})
    assert_write_descriptors(result)
    check(result.result_bc == 1, "a failed write must fail the installer")
    check(live(result, REPLACE_NAME) is None, "a failed write left the replace temporary")
    for name in (LAUNCHER, DATA_NAME, MARKER):
        check(live(result, name) is None, f"{name} was published after a failed write")
    assert_pages_released(result, "failed write")


def case_read_failure(installer: bytes, package: bytes) -> None:
    result = run(installer, [source(package)], faults={"read": 1})
    check(result.result_bc == 1, "failed package read reported success")
    check(not result.named("WRITE"), "failed package read mutated XFS")
    assert_pages_released(result, "failed package read")


def case_truncated_package(installer: bytes, package: bytes) -> None:
    result = run(installer, [source(package[:-1])])
    check(result.result_bc == 1, "a truncated package reported success")
    check(
        not [c for c in result.calls if c.slot == 0 and c.name != "SETMOUNTPOINT"],
        "a truncated package reached the local mount",
    )
    assert_pages_released(result, "truncated package")


def case_missing_replace_temp_is_not_unlinked(installer: bytes, package: bytes) -> None:
    """A missing SPXI.TMP is found by OPEN's real ENOENT, not by UNLINK."""
    result = run(installer, [source(package)])
    check(result.result_bc == 0, "fresh install reported failure")
    check(not result.named("UNLINK"), "a missing SPXI.TMP was UNLINKed")
    probes = [
        c
        for c in result.named("OPEN")
        if c.path == REPLACE_NAME and c.de == O_RDONLY and c.failed
    ]
    check(
        len(probes) == 3 and all(c.out_a == 0x02 for c in probes),
        "each entry did not probe SPXI.TMP with OPEN before creating it",
    )


def case_leftover_unlink_carry_takes_committed_path(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    """Any UNLINK carry is a committed leftover: the byte in A is page A."""
    result = run(
        installer,
        [
            MockFile(REPLACE_NAME, 0, b"RAM-LEFTOVER", committed=False, capacity=0x0400),
            source(package),
        ],
        faults={"unlink": 1},
    )
    check(result.result_bc == 0, "an UNLINK carry on a leftover failed the installer")
    unlinks = result.named("UNLINK")
    check(
        unlinks and unlinks[0].failed and unlinks[0].path == REPLACE_NAME,
        "leftover UNLINK fault was not exercised",
    )
    write_opens = [
        c
        for c in result.named("OPEN")
        if not c.failed and c.path == REPLACE_NAME and c.de != O_RDONLY
    ]
    check(
        write_opens and write_opens[0].de == O_WRONLY_TRUNC,
        "an UNLINK carry did not truncate the leftover with $0202",
    )
    first_rename = next(
        index
        for index, call in enumerate(result.calls)
        if call.name == "RENAME" and not call.failed
    )
    check(
        not any(
            c.name == "CHMOD" and c.path == REPLACE_NAME
            for c in result.calls[:first_rename]
        ),
        "an UNLINK carry still committed the leftover a second time",
    )
    check(installed(result, LAUNCHER, launcher), "launcher was not installed")
    check(installed(result, DATA_NAME, payload), "payload was not installed")


def case_rollback_unlink_failure(installer: bytes, package: bytes) -> None:
    result = run(installer, [source(package)], faults={"write": 1, "unlink": 1})
    check(result.result_bc == 1, "failed rollback unlink reported success")
    unlinks = result.named("UNLINK")
    check(
        len(unlinks) == 1 and unlinks[0].failed,
        "the rollback UNLINK fault was not exercised",
    )
    residue = live(result, REPLACE_NAME)
    check(
        residue is not None and not residue.committed,
        "mock did not retain the expected uncommitted rollback residue",
    )
    assert_pages_released(result, "failed rollback")


def case_commit_failure(installer: bytes, package: bytes) -> None:
    result = run(installer, [source(package)], faults={"chmod": 1})
    check(result.result_bc == 1, "a failed commit must fail the installer")
    for name in (LAUNCHER, DATA_NAME, MARKER):
        check(
            live(result, name) is None,
            f"{name} was published although commit of the replace temporary failed",
        )
    check(live(result, REPLACE_NAME) is None, "a failed commit left the replace temporary")


def case_publish_commit_carry_is_tolerated(
    installer: bytes, package: bytes, launcher: bytes, payload: bytes
) -> None:
    """The CHMOD after RENAME carries with page A when the name is already
    durable; no byte separates that from a failure, so any carry is accepted."""
    result = run(installer, [source(package)])
    check(result.result_bc == 0, "a carry from the post-RENAME CHMOD failed the install")
    published = [
        c for c in result.named("CHMOD") if c.path in (LAUNCHER, DATA_NAME, MARKER)
    ]
    check(
        len(published) == 3 and all(c.failed and c.out_a == PAGE_A for c in published),
        "the post-RENAME CHMOD did not carry with page A",
    )
    check(installed(result, LAUNCHER, launcher), "launcher was not installed")
    check(installed(result, DATA_NAME, payload), "payload was not installed")
    check(
        installed(result, MARKER, b"SPXV" + bytes(VERSION)),
        "version marker was not installed",
    )


def case_late_commit_failure_has_no_current_marker(
    installer: bytes, package: bytes
) -> None:
    # CHMOD 1 commits the launcher's temporary, 2 publishes it (any carry is
    # tolerated there), 3 commits the payload's temporary and must fail.
    result = run(installer, [source(package)], faults={"chmod": 3})
    check(result.result_bc == 1, "a later entry commit failure must fail the installer")
    launcher = live(result, LAUNCHER)
    check(
        launcher is not None and launcher.committed,
        "the harness did not reach a later entry after committing the launcher",
    )
    check(
        live(result, MARKER) is None,
        "a partial installation published its current-version marker",
    )


def case_resource_mount(installer: bytes, package: bytes, payload: bytes) -> None:
    """Load Resource URL may select a source other than the Index's slot 2."""
    for slot in (1, 2, 3):
        result = run(
            installer, [source(package, slot)], start_slot=slot, mounted=(0, slot)
        )
        check(result.result_bc == 0, f"installer failed when the resource slot was {slot}")
        opened = result.first("OPEN")
        check(
            opened is not None and opened.slot == slot and not opened.failed,
            f"package OPEN ran on slot {opened.slot if opened else None}",
        )
        check(
            all(
                call.slot == 0
                for call in result.calls
                if call.name in ("WRITE", "CHMOD", "RENAME", "UNLINK")
            ),
            "installer mutated the resource mount",
        )
        assert_two_phases(result, slot)
        check(installed(result, DATA_NAME, payload), "local payload missing")


def rejected_before_local_calls(result, label: str) -> None:
    check(result.result_bc == 1, f"runtime accepted {label}")
    check(
        not [c for c in result.calls if c.slot == 0 and c.name != "SETMOUNTPOINT"],
        f"{label} reached the local mount",
    )
    assert_pages_released(result, label)


def case_runtime_rejects_launcher_cardinality(package: bytes) -> None:
    for label, record, flags in (
        ("missing launcher", 0, 0),
        ("duplicate launcher", 1, installer_package.FLAG_LAUNCHER),
    ):
        corrupt = bytearray(package)
        corrupt[
            installer_package.HEADER_SIZE + record * installer_package.ENTRY_SIZE + 14
        ] = flags
        candidate = bytes(corrupt)
        result = run(assemble(candidate), [source(candidate)])
        rejected_before_local_calls(result, label)


def case_runtime_reserves_only_exact_boot_name(package: bytes) -> None:
    name_offset = installer_package.HEADER_SIZE + installer_package.ENTRY_SIZE + 16
    length_offset = name_offset - 1
    for name, accepted in (
        ("boot.zx", False),
        ("BOOT.ZX", False),
        ("SPXI.TMP", False),
        ("spxi.tmp", False),
        ("A.ZX", True),
        ("1GAME", True),
        ("BOOT.ZXY", True),
        ("SPXI.TMX", True),
        ("DEMO.$$$", True),
    ):
        candidate = bytearray(package)
        encoded = name.encode("ascii")
        candidate[length_offset] = len(encoded)
        candidate[name_offset : name_offset + 16] = encoded.ljust(16, b"\0")
        candidate = bytes(candidate)
        result = run(assemble(candidate), [source(candidate)])
        if accepted:
            check(result.result_bc == 0, f"runtime rejected legal name {name}")
            check(live(result, name) is not None, f"runtime did not install legal name {name}")
        else:
            rejected_before_local_calls(result, f"reserved name {name}")


def case_runtime_rejects_malformed_layout(package: bytes) -> None:
    """Every structural defect is caught in SRAM, before the first XFS call."""
    header = installer_package.HEADER_SIZE
    entry = installer_package.ENTRY_SIZE
    first_block = header + 3 * entry
    capacity = installer_package.BLOCK_CAPACITY

    def patched(offset: int, value: bytes) -> bytes:
        candidate = bytearray(package)
        candidate[offset : offset + len(value)] = value
        return bytes(candidate)

    raw = int.from_bytes(package[first_block : first_block + 2], "little")
    second = header + entry
    third = second + entry
    swapped = bytearray(package)
    swapped[second:third], swapped[third : third + entry] = (
        package[third : third + entry],
        package[second:third],
    )
    cases = (
        ("bad magic", b"X" + package[1:]),
        ("format 1", patched(4, b"\x01")),
        ("path separator in a name", patched(header + 16, b"/")),
        ("second version marker", patched(second + 14, bytes((installer_package.FLAG_VERSION,)))),
        ("non-final version marker", bytes(swapped)),
        ("reserved record bytes", patched(header + 10, b"\x01")),
        ("zero raw size", patched(header + 4, bytes(3))),
        ("zero blocks", patched(header + 7, b"\0")),
        ("extra block", patched(header + 7, b"\x02")),
        ("raw size beyond blocks", patched(header + 4, (raw + 1).to_bytes(3, "little"))),
        ("zero block raw", patched(first_block, bytes(2))),
        ("zero block packed", patched(first_block + 2, bytes(2))),
        ("delta beyond window", patched(first_block + 4, (capacity - raw + 1).to_bytes(2, "little"))),
        ("packed beyond window", patched(first_block + 2, (capacity + 1).to_bytes(2, "little"))),
        ("trailing bytes", package + b"\0"),
    )
    for label, candidate in cases:
        result = run(assemble(candidate), [source(candidate)])
        rejected_before_local_calls(result, label)
    # The in-place bound is inclusive: raw + delta may fill the window exactly.
    exact = patched(first_block + 4, (capacity - raw).to_bytes(2, "little"))
    result = run(assemble(exact), [source(exact)])
    check(result.result_bc == 0, "a block that exactly fills the output window was rejected")


def case_crc_mismatch_rejected(installer: bytes, package: bytes) -> None:
    corrupt = bytearray(package)
    corrupt[-1] ^= 0x01
    result = run(installer, [source(bytes(corrupt))])
    rejected_before_local_calls(result, "a package that fails its CRC")


def case_staged_bytes_are_checked(installer: bytes, package: bytes) -> None:
    """The package CRC is taken from SRAM, so a page that loses a byte is
    caught before the first XFS call instead of midway through the install."""
    result = run(installer, [source(package)], faults={"sram": 1})
    rejected_before_local_calls(result, "SRAM that dropped a byte")
    large, _ = large_fixture(0x53505849, (15_000, 14_500, 3_000))
    result = run(assemble(large), [source(large)], faults={"sram": 5})
    rejected_before_local_calls(result, "a multi-page package that lost a byte")


def case_sram_exhaustion(package: bytes) -> None:
    """With too few free cartridge pages the installer stops before the network."""
    pages = installer_package.sram_pages(len(package))
    installer = assemble(package)
    result = run(
        installer,
        [source(package)],
        foreign_pages=installer_package.SRAM_MAX_PAGES - pages + 1,
    )
    check(result.result_bc == 1, "SRAM exhaustion reported success")
    check(not result.named("READ"), "SRAM exhaustion read the package")
    check(
        [c.name for c in result.calls if c.name in ("OPEN", "VCLOSE")] == ["OPEN", "VCLOSE"],
        "SRAM exhaustion did not close the opened package",
    )
    check(
        not [c for c in result.calls if c.slot == 0 and c.name != "SETMOUNTPOINT"],
        "SRAM exhaustion reached the local mount",
    )
    assert_pages_released(result, "SRAM exhaustion")
    exact = run(
        installer,
        [source(package)],
        foreign_pages=installer_package.SRAM_MAX_PAGES - pages,
    )
    check(exact.result_bc == 0, "the installer failed with exactly enough free pages")
    assert_pages_released(exact, "exactly enough pages")


def large_fixture(seed: int, sizes: tuple[int, ...]):
    launcher = build_installer.build_local_launcher(STEM, "DEMO.tap")
    entries = [
        installer_package.InputEntry(
            "LOAD", LAUNCHER, launcher, installer_package.FLAG_LAUNCHER
        )
    ]
    payloads = {LAUNCHER: launcher}
    for index, size in enumerate(sizes):
        name = f"{STEM}.D{index}"
        data = random.Random(seed + index).randbytes(size)
        payloads[name] = data
        entries.append(installer_package.InputEntry("DATA", name, data))
    entries.append(
        installer_package.InputEntry(
            "VERS", MARKER, b"SPXV" + bytes(VERSION), installer_package.FLAG_VERSION
        )
    )
    payloads[MARKER] = b"SPXV" + bytes(VERSION)
    package, _ = installer_package.build_package(entries, VERSION)
    return package, payloads


def case_multi_page_staging_round_trip() -> int:
    """An incompressible package spread over many SRAM pages installs whole."""
    package, payloads = large_fixture(0x53505849, (15_000, 14_500, 3_000))
    pages = installer_package.sram_pages(len(package))
    check(pages >= 8, f"multi-page fixture stages in only {pages} pages")
    screen = bytes((offset * 7 + 29) & 0xFF for offset in range(6912))
    result = run(assemble(package), [source(package)], initial_screen=screen)
    check(result.result_bc == 0, "multi-page install reported failure")
    for name, data in payloads.items():
        check(installed(result, name, data), f"multi-page install corrupted {name}")
    assert_two_phases(result)
    assert_pages_released(result, "multi-page install")
    assert_screen_kept(result, screen, "multi-page install")

    failed = run(assemble(package), [source(package)], faults={"read": 8})
    check(failed.result_bc == 1, "a failed multi-page fetch reported success")
    check(not failed.named("WRITE"), "a failed multi-page fetch mutated XFS")
    assert_pages_released(failed, "failed multi-page fetch")
    return len(package)


def case_entry_larger_than_ram() -> int:
    """A 24-bit entry larger than 64K expands in several blocks and verifies."""
    launcher = build_installer.build_local_launcher(STEM, "DEMO.tap")
    big = bytes((index * 7 + (index >> 9)) & 0xFF for index in range(70_000))
    entries = (
        installer_package.InputEntry(
            "LOAD", LAUNCHER, launcher, installer_package.FLAG_LAUNCHER
        ),
        installer_package.InputEntry("DATA", f"{STEM}.OVL", big),
        installer_package.InputEntry(
            "VERS", MARKER, b"SPXV" + bytes(VERSION), installer_package.FLAG_VERSION
        ),
    )
    package, packed = installer_package.build_package(entries, VERSION)
    check(len(packed[1].blocks) == 3, "the large entry did not split into three blocks")
    result = run(assemble(package), [source(package)])
    check(result.result_bc == 0, "the large-entry install reported failure")
    check(installed(result, f"{STEM}.OVL", big), "the 70,000-byte entry differs")
    check(installed(result, LAUNCHER, launcher), "the launcher differs")
    seeks = [
        c for c in result.named("LSEEK") if (c.bc & 0xFF) == 2 and not c.failed
    ]
    check(seeks, "the large entry was not size-checked with LSEEK_END")
    assert_pages_released(result, "large-entry install")
    return len(big)


CONTROLLER_COPY = "/SPXI.PKG"


def c_string(result, address: int) -> bytes:
    return result.memory[address : result.memory.index(0, address)]


def error_text(result) -> str:
    """The rendered "ERROR <stage> <code>" text, read from the image."""
    at = result.memory.find(b"ERROR ", installer_package.INSTALLER_ADDR)
    return result.memory[at : at + 10].decode("ascii")


def case_controller_fetch() -> None:
    """Variant: the controller copies the package (cp), each reserved page is
    loaded by operation 8, the copy is removed (rm) and the pages are checked
    in place. The shared "ctl" fault counts cp, then each load, then rm."""
    package, payloads = large_fixture(0x53505849, (15_000, 14_500, 3_000))
    pages = installer_package.sram_pages(len(package))
    installer = assemble(package, controller_fetch=True)
    result = run(installer, [source(package)])
    check(result.result_bc == 0, "controller fetch install reported failure")
    for name, data in payloads.items():
        check(installed(result, name, data), f"controller fetch corrupted {name}")
    check(not result.controller_temp, "the controller copy was not removed")
    assert_pages_released(result, "controller fetch")
    check(result.phase_fault == 0, "controller fetch returned to the source slot")
    check(
        not [c for c in result.calls if c.slot == SOURCE_SLOT and c.name in ("OPEN", "READ")],
        "controller fetch still read the package through the ROM",
    )
    ctl = result.named("SPECTRANEXT")
    check(
        [c.a for c in ctl] == [6] + [8] * pages + [6],
        f"controller operations were {[c.a for c in ctl]}",
    )
    copy, remove = ctl[0], ctl[-1]
    check(
        c_string(result, copy.bc) == b"cp"
        and copy.path == PACKAGE_NAME
        and copy.slot == SOURCE_SLOT
        and c_string(result, copy.de) == CONTROLLER_COPY.encode(),
        "cp did not copy the package from the current mount",
    )
    check(
        c_string(result, remove.bc) == b"rm" and remove.path == CONTROLLER_COPY,
        "rm did not remove the controller copy",
    )
    used = set()
    for index, load in enumerate(ctl[1:-1]):
        offset = int.from_bytes(load.request[0:4], "little")
        page = load.request[4]
        length = int.from_bytes(load.request[7:11], "little")
        check(
            load.path == CONTROLLER_COPY
            and offset == index * 0x1000
            and load.request[5:7] == bytes(2)
            and length == min(0x1000, len(package) - offset)
            and 0xC0 <= page <= 0xDF
            and page not in used,
            f"operation 8 request {index} was {load.request.hex()}",
        )
        used.add(page)
    first_local = min(
        index
        for index, call in enumerate(result.calls)
        if call.slot == 0 and call.name != "SETMOUNTPOINT"
    )
    check(
        result.calls.index(remove) < first_local,
        "a local XFS call ran before the controller copy was removed",
    )

    panels = {}
    for label, hit, code in (
        ("cp", 1, "03"),
        ("second load", 3, "03"),
        ("rm", pages + 2, "03"),
    ):
        failed = run(installer, [source(package)], faults={"ctl": hit})
        panels[label] = bytes(
            failed.memory[address] for address in sorted(installer_panel_addresses("bottom"))
        )
        rejected_before_local_calls(failed, f"controller {label} failure")
        last = failed.named("SPECTRANEXT")[-1]
        check(
            last.a == 6 and c_string(failed, last.bc) == b"rm",
            f"controller {label} failure did not remove the copy",
        )
        check(
            failed.controller_temp == (label == "rm"),
            f"controller {label} failure left the wrong copy state",
        )
        check(
            error_text(failed) == f"ERROR P {code}",
            f"controller {label} failure rendered {error_text(failed)!r}",
        )
    check(
        panels["cp"] != panels["rm"],
        "the bar did not advance while operation 8 loaded the pages",
    )
    short = run(installer, [source(package[:-1])])
    rejected_before_local_calls(short, "a truncated controller copy")
    check(not short.controller_temp, "a truncated controller copy was not removed")
    check(error_text(short) == "ERROR P FE", f"short copy rendered {error_text(short)!r}")


SRAM_SELFTEST = r"""
; Host-only self-test composed with the real installer modules. It drives the
; staging primitives across every reserved page and the 64K boundary; BC = 0
; on success, otherwise the failing stage.
SECTION code_user
defc ST_BUFFER = OUT_BASE
defc ST_CHECK = OUT_BASE + $0800
defc ST_END3 = INSTALL_PACKAGE_SIZE - 3
defc ST_END10 = INSTALL_PACKAGE_SIZE - 10

sram_selftest:
    push ix
    push iy
    ld a,1
    ld (st_stage),a
    call sram_reserve
    jp c,st_fail
    ld a,2
    ld (st_stage),a
    ld hl,0
    call sram_seek
    ld hl,0
    ld (st_step),hl
st_write_loop:
    call st_chunk
    jr z,st_write_done
    push bc
    ld hl,ST_BUFFER
    call st_fill
    pop bc
    ld hl,ST_BUFFER
    call sram_write
    jp c,st_fail
    jr st_write_loop
st_write_done:
    ld a,3
    ld (st_stage),a
    ld hl,0
    call sram_seek
    ld hl,$0123
    ld (st_step),hl
st_read_loop:
    call st_chunk
    jr z,st_read_done
    push bc
    ld hl,ST_CHECK
    call st_fill
    pop bc
    push bc
    ld hl,ST_BUFFER
    call sram_read
    pop bc
    jp c,st_fail
    ld hl,ST_BUFFER
    ld de,ST_CHECK
st_compare:
    ld a,(de)
    cp (hl)
    jp nz,st_fail
    inc hl
    inc de
    dec bc
    ld a,b
    or c
    jr nz,st_compare
    jr st_read_loop
st_read_done:
    ld a,4
    ld (st_stage),a
    ld hl,0
    call sram_seek
st_skip_loop:
    ld bc,$1FF7
    call sram_check
    jr c,st_skip_done
    ld bc,$1FF7
    call sram_skip
    jp c,st_fail
    call sram_check_one
    jr c,st_skip_done
    ld bc,1
    ld hl,ST_CHECK
    call st_fill
    ld bc,1
    ld hl,ST_BUFFER
    call sram_read
    jp c,st_fail
    ld a,(ST_BUFFER)
    ld hl,ST_CHECK
    cp (hl)
    jp nz,st_fail
    jr st_skip_loop
st_skip_done:
    ld a,5
    ld (st_stage),a
    ld hl,ST_END3 & $FFFF
    ld a,ST_END3 >> 16
    call st_seek24
    ld bc,4
    call sram_check
    jp nc,st_fail
    cp $FE
    jp nz,st_fail
    ld bc,3
    call sram_check
    jp c,st_fail
    ld bc,3
    ld hl,ST_CHECK
    call st_fill
    ld bc,3
    ld hl,ST_BUFFER
    call sram_read
    jp c,st_fail
    ld hl,ST_BUFFER
    ld de,ST_CHECK
    ld b,3
st_tail_compare:
    ld a,(de)
    cp (hl)
    jp nz,st_fail
    inc hl
    inc de
    djnz st_tail_compare
    ld bc,1
    call sram_skip
    jp nc,st_fail
    ld a,6
    ld (st_stage),a
    ld hl,100
    call sram_seek
    call fetch_request
    jp z,st_fail
    ld de,IO_CHUNK
    or a
    sbc hl,de
    jp nz,st_fail
    ld hl,ST_END10 & $FFFF
    ld a,ST_END10 >> 16
    call st_seek24
    call fetch_request
    jp z,st_fail
    ld de,10
    or a
    sbc hl,de
    jp nz,st_fail
    ld hl,INSTALL_PACKAGE_SIZE & $FFFF
    ld a,INSTALL_PACKAGE_SIZE >> 16
    call st_seek24
    call fetch_request
    jp nz,st_fail
    ld a,7
    ld (st_stage),a
    call crc_table_init
    call staged_crc               ; in place, across every page and 64K
    jp nz,st_fail
    call sram_release
    ld bc,0
    ld hl,0
    pop iy
    pop ix
    ret
st_fail:
    call sram_release
    ld a,(st_stage)
    ld c,a
    ld b,0
    ld h,b
    ld l,c
    pop iy
    pop ix
    ret

sram_check_one:
    ld bc,1
    jp sram_check

st_seek24:
    ld (sram_pos),hl
    ld (sram_pos+2),a
    ret

; BC = next chunk, at most the bytes left; Z when none are left.
st_chunk:
    call fetch_request
    ret z
    push hl
    ld hl,(st_step)
    ld de,97
    add hl,de
    ld (st_step),hl
    ld a,h
    and 3
    ld h,a
    inc hl
    pop de
    push hl
    or a
    sbc hl,de
    pop hl
    jr c,st_chunk_ready
    ex de,hl
st_chunk_ready:
    ld b,h
    ld c,l
    ld a,1
    or a
    ret

; HL = buffer, BC = count: the pattern byte of each package offset from
; sram_pos on. Every byte depends on the offset's page bits.
st_fill:
    push hl
    ld hl,(sram_pos)
    ld (st_gen),hl
    ld a,(sram_pos+2)
    ld (st_gen+2),a
    pop hl
st_fill_loop:
    ld a,b
    or c
    ret z
    ld a,(st_gen+1)
    ld e,a
    add a,a
    add a,e
    ld e,a
    ld a,(st_gen+2)
    rlca
    rlca
    rlca
    xor e
    ld e,a
    ld a,(st_gen)
    xor e
    add a,$5A
    ld (hl),a
    inc hl
    push hl
    ld hl,(st_gen)
    inc hl
    ld (st_gen),hl
    ld a,h
    or l
    jr nz,st_fill_next
    ld hl,st_gen+2
    inc (hl)
st_fill_next:
    pop hl
    dec bc
    jr st_fill_loop

SECTION data_user
st_stage: defb 0
st_step:  defw 0
st_gen:   defs 3
"""


def selftest_pattern(size: int) -> bytes:
    """The bytes st_fill writes at every package offset."""
    out = bytearray(size)
    for offset in range(size):
        middle = (offset >> 8) & 0xFF
        high = (offset >> 16) & 0xFF
        mix = ((high << 3) | (high >> 5)) & 0xFF ^ (middle * 3) & 0xFF
        out[offset] = (((offset & 0xFF) ^ mix) + 0x5A) & 0xFF
    return bytes(out)


def assemble_sram_selftest(package_size: int) -> tuple[bytes, int]:
    import re
    import shutil
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory(prefix="spxi-selftest-") as raw:
        work = Path(raw)
        for asm in ROOT.glob("*.asm"):
            if asm.name not in {"installer_config.asm", "installer_paths.asm", "harness_rom.asm"}:
                shutil.copy2(asm, work / asm.name)
        (work / "installer_config.asm").write_text(
            build_installer._config_text(selftest_pattern(package_size), "bottom"),
            encoding="ascii",
        )
        (work / "installer_paths.asm").write_text(
            build_installer._paths_text(PACKAGE_NAME), encoding="ascii"
        )
        (work / "sram_selftest.asm").write_text(SRAM_SELFTEST, encoding="ascii")
        composition = (ROOT / "spectranext_installer.asm").read_text(encoding="ascii")
        (work / "selftest_main.asm").write_text(
            composition + '\nINCLUDE "sram_selftest.asm"\n', encoding="ascii"
        )
        completed = subprocess.run(
            ["z88dk-z80asm", "-b", "-m", "-s", f"-O{work}", "-oselftest",
             str(work / "selftest_main.asm")],
            cwd=work, capture_output=True, text=True, check=False,
        )
        check(completed.returncode == 0, completed.stdout + completed.stderr)
        map_text = (work / "selftest.map").read_text(encoding="utf-8")
        match = re.search(r"^sram_selftest\s*=\s*\$([0-9A-Fa-f]+)", map_text, re.MULTILINE)
        tail = re.search(r"^__data_user_tail\s*=\s*\$([0-9A-Fa-f]+)", map_text, re.MULTILINE)
        check(match is not None and tail is not None, "self-test map is incomplete")
        check(
            int(tail.group(1), 16) <= installer_package.WORK_BASE,
            "self-test image overlaps the work area",
        )
        return (work / "selftest_code_user.bin").read_bytes(), int(match.group(1), 16)


def case_sram_staging_24bit() -> None:
    """The staging primitives address all 23 pages and 24-bit offsets exactly."""
    for size in (installer_package.MAX_PACKAGE_SIZE, installer_package.MAX_PACKAGE_SIZE - 5):
        image, entry = assemble_sram_selftest(size)
        result = run(image, [], entry=entry)
        check(
            result.result_bc == 0,
            f"{size}-byte SRAM self-test failed in stage {result.result_bc}",
        )
        assert_pages_released(result, f"{size}-byte SRAM self-test")


def main() -> int:
    installer, package, launcher, payload = build_fixture()
    case_fresh_install(installer, package, launcher, payload)
    case_multi_block_install()
    case_leftover_committed_replace_temp(installer, package, launcher, payload)
    case_already_current(installer, package, launcher, payload)
    case_newer_install_is_preserved(installer, package)
    case_marker_failures_preserve_install(installer, package)
    case_interrupt_contract(installer, package, launcher, payload)
    case_single_entry_current()
    case_current_marker_repairs_payload(installer, package, launcher, payload)
    case_force_install(package, launcher, payload)
    case_update_in_place(installer, package, launcher, payload)
    case_silent_write_corruption_stops_before_marker(installer, package)
    case_rename_failure_keeps_destination(installer, package)
    case_short_write_is_completed(installer, package, payload)
    case_write_failure(installer, package)
    case_read_failure(installer, package)
    case_truncated_package(installer, package)
    case_missing_replace_temp_is_not_unlinked(installer, package)
    case_leftover_unlink_carry_takes_committed_path(installer, package, launcher, payload)
    case_rollback_unlink_failure(installer, package)
    case_commit_failure(installer, package)
    case_publish_commit_carry_is_tolerated(installer, package, launcher, payload)
    case_late_commit_failure_has_no_current_marker(installer, package)
    case_resource_mount(installer, package, payload)
    case_runtime_rejects_launcher_cardinality(package)
    case_runtime_reserves_only_exact_boot_name(package)
    case_runtime_rejects_malformed_layout(package)
    case_crc_mismatch_rejected(installer, package)
    case_staged_bytes_are_checked(installer, package)
    case_sram_exhaustion(package)
    staged = case_multi_page_staging_round_trip()
    case_controller_fetch()
    large = case_entry_larger_than_ram()
    case_sram_staging_24bit()
    print(
        "SPXI installer emulated-ROM gate: PASS "
        f"({len(installer)} byte runtime, {len(package)} byte package, "
        f"{staged} byte multi-page package, {large} byte entry, "
        f"{installer_package.MAX_PACKAGE_SIZE} byte SRAM self-test)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
