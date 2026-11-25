"""Executable gate for the XFS compatibility seam.

Runs `adapters/xfs_compat.asm` against the emulated ROM and asserts the
portable configuration transaction from docs/porting.md: create `/CFG` when it
is missing, distinguish a new file by positively scanning its parent,
overwrite an existing flash path without a second commit, and remove only what
a failed write, close or commit created.
"""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

from installer_harness import HarnessError, MockFile, run_installer  # noqa: E402

DRIVER = ROOT / "tests" / "harness_xfs_driver.asm"
SOURCES = (
    DRIVER,
    ROOT / "spxn_rom.asm",
    ROOT / "adapters" / "xfs_compat.asm",
)

CFG_DIR = "/CFG"
CFG_PATH = "/CFG/APP.CFG"
LONG_PATH = "/CFG/ABCDEFGHIJKLMNO"
RECORD = b"MSCF" + b"\xa5" * 28

O_RDONLY = 0x0001
O_CREATE_TRUNC = 0x0302
O_WRITE_TRUNC = 0x0202
CREATE_MODE = 0x01B6
XFS_COMMIT = 0x8000

STAGE_OK = 0
STAGE_DIR_VERIFY = 4
STAGE_FILE_CREATE = 6
STAGE_FILE_WRITE = 7
STAGE_FILE_CLOSE = 8
STAGE_FILE_COMMIT = 9


class GateError(SystemExit):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise GateError(f"xfs adapter gate: {message}")


def build_driver(
    defines=(
        "SPXN_XFS_STATE_BASE=$5B30",
        "SPXN_XFS_DIR_SCRATCH=$7000",
        "SPXN_XFS_SCRATCH_PRESERVE_SIZE=0",
    ),
    profile=False,
) -> tuple[bytes, dict[str, int]]:
    assembler = shutil.which("z88dk-z80asm")
    if assembler is None:
        raise HarnessError("z88dk-z80asm not found")
    with tempfile.TemporaryDirectory(prefix="spxf-harness-") as raw:
        work = Path(raw)
        sources = SOURCES + ((ROOT / "tests/harness_mount_profile_ready.asm",) if profile else ())
        for source in sources:
            shutil.copy2(source, work / source.name)
        completed = subprocess.run(
            [assembler, "-b", "-m", "-s", f"-O{work}", "-oxfsdriver"]
            + [f"-D{value}" for value in defines]
            + (["-DSPXF_MOUNT_PROFILE_1_6"] if profile else [])
            + [str(work / source.name) for source in sources],
            cwd=work,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode:
            raise HarnessError((completed.stdout + completed.stderr).strip())
        image = (work / "xfsdriver_code_user.bin").read_bytes()
        map_text = (work / "xfsdriver.map").read_text(encoding="utf-8")
    symbols = {
        match.group(1): int(match.group(2), 16)
        for match in re.finditer(
            r"^(\w+)\s*=\s*\$([0-9A-Fa-f]+)\b", map_text, re.MULTILINE
        )
    }
    return image, symbols


PRIMED = ("MKDIR", "UNLINK", "RENAME")


def strip_primers(calls):
    """Through 1.5, XFS MKDIR, UNLINK and RENAME reuse the mount, so the adapter
    first runs OPENDIR (and CLOSEDIR when it opens) on the same path. Require
    that primer before each of them, then drop it so the remaining assertions
    see the storage protocol itself."""
    out = []
    i = 0
    while i < len(calls):
        call = calls[i]
        if call.name == "OPENDIR":
            j = i + 1
            if not call.failed and j < len(calls) and calls[j].name == "CLOSEDIR":
                j += 1
            if (
                j < len(calls)
                and calls[j].name in PRIMED
                and calls[j].path == call.path
            ):
                out.append(calls[j])
                i = j + 1
                continue
        check(
            call.name not in PRIMED,
            f"{call.name} {call.path!r} ran without a mount primer",
        )
        out.append(call)
        i += 1
    return out


def save(image, symbols, files, *, faults=None, mode=0):
    candidate = bytearray(image)
    candidate[symbols["xfs_test_mode"] - 0x6000] = mode
    result = run_installer(
        bytes(candidate), files, mounted=(0, 2), start_slot=2, faults=faults
    )
    result.calls = strip_primers(result.calls)
    stage = result.memory[symbols["xfs_stage"]]
    failed = result.memory[symbols["xfs_failed"]]
    return result, stage, failed


def assert_pinned(result) -> None:
    """Every path lookup must select slot 0 first, whatever was current."""
    current = None
    for call in result.calls:
        if call.name == "SETMOUNTPOINT":
            current = call.a
            continue
        if call.name in (
            "OPEN",
            "OPENDIR",
            "READDIR",
            "MKDIR",
            "CHMOD",
            "UNLINK",
            "GETCWD",
        ):
            check(
                call.slot == 0 and current == 0,
                f"{call.name} {call.path!r} ran on slot {call.slot}",
            )


def assert_write_descriptors(result) -> None:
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


def case_first_save(image, symbols) -> None:
    result, stage, failed = save(image, symbols, [])
    check(failed == 0, f"first save failed at stage {stage}")
    check(stage == STAGE_OK, f"first save reported stage {stage}")
    assert_pinned(result)
    assert_write_descriptors(result)
    check(
        len(result.named("SETMOUNTPOINT")) == 5,
        "first save did not pin each public path operation exactly once",
    )

    mkdir_calls = result.named("MKDIR")
    check(
        len(mkdir_calls) == 2
        and mkdir_calls[0].path == CFG_DIR
        and not mkdir_calls[0].failed
        and mkdir_calls[1].path == CFG_DIR
        and mkdir_calls[1].result == 0x0B,
        "first save did not create /CFG then tolerate re-MKDIR EEXIST",
    )
    commits = [c for c in result.named("CHMOD") if c.de == XFS_COMMIT]
    check([c.path for c in commits] == [CFG_PATH],
          f"committed paths are {[c.path for c in commits]}")
    create = [c for c in result.named("OPEN") if c.path == CFG_PATH][-1]
    check(
        create.de == O_CREATE_TRUNC and create.bc == CREATE_MODE,
        f"config file was created with DE=${create.de:04X} BC=${create.bc:04X}",
    )
    check(
        len([c for c in result.named("OPEN") if c.path == CFG_PATH]) == 1,
        "a first save probed the missing child before creating it",
    )
    opendir = result.first("OPENDIR")
    check(
        opendir is not None and opendir.failed,
        "a missing /CFG must fail OPENDIR before MKDIR",
    )
    cfg_opens = [c for c in result.named("OPENDIR") if c.path == CFG_DIR]
    check(
        len(cfg_opens) == 3
        and not cfg_opens[1].failed
        and not cfg_opens[2].failed,
        "a newly created /CFG was not verified and scanned before child creation",
    )
    entries = result.named("READDIR")
    check(len(entries) == 1 and entries[0].result == 0x21,
          "an empty /CFG was not exhausted before child creation")
    stored = result.file(CFG_PATH)
    check(stored is not None, "the configuration file was not created")
    check(stored.data == RECORD, f"stored record is {stored.data!r}")
    check(stored.committed, "the new configuration file was left uncommitted")


def case_overwrite(image, symbols) -> None:
    files = [
        MockFile(CFG_DIR, 0, b"", directory=True),
        MockFile(CFG_PATH, 0, b"OLD" + b"\x00" * 29, capacity=0x0100),
    ]
    result, stage, failed = save(image, symbols, files)
    check(failed == 0, f"overwrite failed at stage {stage}")
    assert_pinned(result)
    assert_write_descriptors(result)
    check(
        len(result.named("SETMOUNTPOINT")) == 2,
        "overwrite repeated slot selection inside replacement",
    )
    check(not result.named("MKDIR"), "an existing /CFG was created again")
    opendir = result.first("OPENDIR")
    check(
        opendir is not None and not opendir.failed,
        "an existing /CFG was not opened",
    )
    closes = [c.name for c in result.calls if c.name in ("CLOSEDIR", "VCLOSE")]
    check(
        closes and closes[0] == "CLOSEDIR",
        f"the directory handle must be released with CLOSEDIR, not VCLOSE: {closes}",
    )
    check(
        not [c for c in result.named("CHMOD") if c.de == XFS_COMMIT],
        "an existing flash path must not be committed a second time",
    )
    opens = [c for c in result.named("OPEN") if c.path == CFG_PATH]
    check(
        len(opens) == 1
        and opens[0].de == O_WRITE_TRUNC and not opens[0].failed,
        "overwrite did not use one non-creating truncate after directory scan",
    )
    entries = result.named("READDIR")
    check(len(entries) == 1 and not entries[0].failed,
          "existing child was not found through READDIR")
    stored = result.file(CFG_PATH)
    check(stored is not None and stored.data == RECORD, "overwrite lost the record")


def case_existing_dir_missing_file(image, symbols) -> None:
    files = [MockFile(CFG_DIR, 0, b"", directory=True)]
    result, stage, failed = save(image, symbols, files)
    check(failed == 0 and stage == STAGE_OK,
          f"new child in existing directory failed at stage {stage}")
    check(
        len(result.named("SETMOUNTPOINT")) == 3,
        "new child repeated slot selection inside replacement",
    )
    opens = [c for c in result.named("OPEN") if c.path == CFG_PATH]
    check(
        len(opens) == 1
        and opens[0].de == O_CREATE_TRUNC and not opens[0].failed,
        "missing child in an existing directory was not created directly",
    )
    entries = result.named("READDIR")
    check(len(entries) == 1 and entries[0].result == 0x21,
          "missing child was not established by exhausting its parent")
    mkdir_calls = result.named("MKDIR")
    check(
        len(mkdir_calls) == 1
        and mkdir_calls[0].path == CFG_DIR
        and not mkdir_calls[0].failed,
        "committed /CFG was not materialized in RAM before child creation",
    )
    stored = result.file(CFG_PATH)
    check(stored is not None and stored.committed,
          "new child in an existing directory was not committed")


def case_write_failure(image, symbols) -> None:
    files = [MockFile(CFG_DIR, 0, b"", directory=True)]
    result, stage, failed = save(image, symbols, files, faults={"write": 1})
    check(failed == 1, "a failed write must fail the save")
    check(stage == STAGE_FILE_WRITE, f"write failure reported stage {stage}")
    stored = result.file(CFG_PATH)
    check(
        stored is None or stored.name.startswith("(unlinked)"),
        "a failed first write left a partial configuration file behind",
    )


def case_close_failure(image, symbols) -> None:
    files = [MockFile(CFG_DIR, 0, b"", directory=True)]
    result, stage, failed = save(image, symbols, files, faults={"close": 1})
    check(failed == 1, "a failed close must fail the save")
    check(stage == STAGE_FILE_CLOSE, f"close failure reported stage {stage}")
    stored = result.file(CFG_PATH)
    check(
        stored is None or stored.name.startswith("(unlinked)"),
        "a failed close left an uncommitted configuration file behind",
    )


def case_scan_close_failure_keeps_existing_file(image, symbols) -> None:
    """A failed CLOSEDIR after the positive scan must not look like a new file."""
    files = [
        MockFile(CFG_DIR, 0, b"", directory=True),
        MockFile(CFG_PATH, 0, b"OLD"),
    ]
    # The first CLOSEDIR is the harness's own /CFG probe; the second is the
    # adapter's scan close inside esx_freplace.
    result, stage, failed = save(image, symbols, files, faults={"closedir": 2})
    check(failed == 1 and stage == STAGE_FILE_CREATE,
          f"failed scan close did not fail the replace (stage {stage})")
    check(not [c for c in result.named("OPEN") if c.path == CFG_PATH],
          "a failed scan close still opened the target for writing")
    check(not result.named("WRITE") and not result.named("UNLINK"),
          "a failed scan close reached WRITE/UNLINK through the new-file path")
    stored = result.file(CFG_PATH)
    check(stored is not None and stored.data == b"OLD"
          and not stored.name.startswith("(unlinked)"),
          "failed scan close lost the existing file")


def case_commit_failure(image, symbols) -> None:
    files = [MockFile(CFG_DIR, 0, b"", directory=True)]
    result, stage, failed = save(image, symbols, files, faults={"chmod": 1})
    check(failed == 1, "a failed commit must fail the save")
    check(stage == STAGE_FILE_COMMIT, f"commit failure reported stage {stage}")
    stored = result.file(CFG_PATH)
    check(
        stored is None or stored.name.startswith("(unlinked)"),
        "a failed commit left an uncommitted RAM-layer file behind",
    )


def case_missing_dir_open_fails(image, symbols) -> None:
    """A create that cannot open reports the product's own stage 6."""
    result, stage, failed = save(image, symbols, [], faults={"open": 1})
    check(failed == 1, "an unopenable configuration path must fail the save")
    check(stage == STAGE_FILE_CREATE, f"create failure reported stage {stage}")


def case_created_dir_must_verify(image, symbols) -> None:
    # OPENDIR 1 finds no /CFG, OPENDIR 2 is the MKDIR mount primer, and
    # OPENDIR 3 is the verification that must fail.
    result, stage, failed = save(image, symbols, [], faults={"opendir": 3})
    check(failed == 1, "an invisible newly created directory must fail the save")
    check(stage == STAGE_DIR_VERIFY, f"directory verify failure reported stage {stage}")
    check(not result.named("OPEN"), "child creation ran after failed directory verify")


def case_missing_parent_is_rejected(image, symbols) -> None:
    result, stage, failed = save(image, symbols, [], mode=1)
    check(failed == 0 and stage == STAGE_OK,
          f"missing-parent probe failed at stage {stage}")
    opened = [c for c in result.named("OPEN") if c.path == "/MISSING/CHILD.CFG"]
    check(
        not opened,
        "a missing parent reached child OPEN instead of failing OPENDIR",
    )
    parents = [c for c in result.named("OPENDIR") if c.path == "/MISSING"]
    check(len(parents) == 1 and parents[0].result == 0x02,
          "missing parent did not return ENOENT $02")
    check(result.file("/MISSING/CHILD.CFG") is None,
          "nested create materialized a child below a missing parent")


def case_existing_long_name_is_not_recreated(image, symbols) -> None:
    files = [
        MockFile(CFG_DIR, 0, b"", directory=True),
        MockFile(LONG_PATH, 0, b"OLD", capacity=0x20),
    ]
    result, stage, failed = save(image, symbols, files, mode=2)
    check(failed == 0 and stage == STAGE_OK,
          f"15-byte basename probe failed at stage {stage}")
    opens = [call for call in result.named("OPEN") if call.path == LONG_PATH]
    check(
        len(opens) == 1
        and opens[0].de == O_WRITE_TRUNC
        and not opens[0].failed,
        "an existing basename longer than the synthesized dirent was recreated",
    )


def case_overlong_path_is_bounded(image, symbols) -> None:
    result, stage, failed = save(image, symbols, [], mode=3)
    check(failed == 0 and stage == STAGE_OK,
          f"overlong-path guard failed at stage {stage}")
    check(not result.named("OPENDIR") and not result.named("OPEN"),
          "an overlong path reached the ROM instead of failing locally")
    check(
        not result.named("SETMOUNTPOINT"),
        "an overlong path selected a mount before failing locally",
    )


def case_scratch_live_range_is_preserved(image, symbols) -> None:
    result, stage, failed = save(image, symbols, [], mode=4)
    check(failed == 0 and stage == STAGE_OK,
          f"replace scratch guard failed at stage {stage}")
    files = [
        MockFile(CFG_DIR, 0, b"", directory=True),
        MockFile(CFG_PATH, 0, b"OLD"),
    ]
    result, stage, failed = save(image, symbols, files, mode=5)
    check(failed == 0 and stage == STAGE_OK,
          f"readdir scratch guard failed at stage {stage}")


def case_relative_replace_uses_current_directory(image, symbols) -> None:
    """Execute both GETCWD failures and predecessor cleanup on the real Z80."""
    files = [MockFile(CFG_DIR, 0, b"", directory=True), MockFile(CFG_PATH, 0, b"OLD")]
    modes = list(range(19, 24))
    if "_spxn_xfs_open_keep" in symbols:
        modes += [26, 27]
    for mode in modes:
        faults = {"getcwd": 1}
        if mode == 23:
            faults["close"] = 1
        predecessors = files + (
            [MockFile("APP.OVL", 2, b"OVLY")] if mode in (26, 27) else []
        )
        result, stage, failed = save(
            image, symbols, predecessors, mode=mode, faults=faults
        )
        check(
            failed == 0 and stage == STAGE_OK,
            f"GETCWD predecessor mode {mode} failed at stage {stage}",
        )
        getcwd = result.named("GETCWD")
        check(
            len(getcwd) == 1 and getcwd[0].result == 0x12,
            "first GETCWD error was not exercised",
        )
        check(
            not result.named("WRITE")
            and not result.named("READ")
            and not result.named("UNLINK"),
            "failed replacement reached predecessor I/O or destructive cleanup",
        )
        check(
            result.file(CFG_PATH).data == b"OLD",
            "failed relative replacement modified its predecessor",
        )
        after = [c for c in result.calls if c.index > getcwd[0].index]
        expected = (
            []
            if mode == 19
            else ["CLOSEDIR"]
            if mode == 22
            else ["VCLOSE", "VCLOSE"]
            if mode == 23
            else ["VCLOSE"]
        )
        check(
            [c.name for c in after] == expected,
            f"GETCWD failure lost close-retry ownership: {after}",
        )
        check(
            len(result.named("SETMOUNTPOINT")) == (1 if mode in (19, 26, 27) else 2),
            "relative failure repeated slot selection",
        )
        if mode in (26, 27):
            opened = result.named("OPEN")
            closed = result.named("VCLOSE")
            check(
                len(opened) == 1
                and opened[0].slot == 2
                and opened[0].path == "APP.OVL"
                and getcwd[0].slot == 0
                and len(closed) == 1
                and closed[0].a == opened[0].out_a,
                "failed replacement lost caller ownership of a retained resource",
            )
            check(
                result.file("APP.OVL", slot=2).data == b"OVLY",
                "failed replacement modified a retained resource",
            )
        else:
            assert_pinned(result)

    # The mock models a root cwd. The second GETCWD runs after the scan has
    # overwritten scratch and closed; its failure must still block child OPEN.
    root = [MockFile("/", 0, b"", directory=True)]
    result, stage, failed = save(image, symbols, root, mode=24, faults={"getcwd": 2})
    check(
        failed == 0 and stage == STAGE_OK,
        f"second GETCWD failure probe failed at stage {stage}",
    )
    check(
        [c.result for c in result.named("GETCWD")] == [0, 0x12]
        and not result.named("OPEN")
        and not result.named("WRITE"),
        "second GETCWD failure reached child OPEN/WRITE",
    )
    check(
        len(result.named("SETMOUNTPOINT")) == 1, "second GETCWD repeated slot selection"
    )

    result, stage, failed = save(image, symbols, root, mode=25)
    check(
        failed == 0 and stage == STAGE_OK,
        f"relative root create failed at stage {stage}",
    )
    check(
        [c.path for c in result.named("OPENDIR")] == ["/"],
        "relative replace did not scan the returned cwd",
    )
    check(
        [c.path for c in result.named("MKDIR")] == ["/"]
        and [c.path for c in result.named("OPEN")] == ["APP.CFG"],
        "relative replace did not materialize cwd before its relative OPEN",
    )
    check(
        len(result.named("GETCWD")) == 2 and len(result.named("SETMOUNTPOINT")) == 1,
        "relative replacement repeated slot selection or skipped cwd refresh",
    )
    assert_pinned(result)


def case_failed_predecessor_close_blocks_open(image, symbols) -> None:
    files = [
        MockFile(CFG_DIR, 0, b"", directory=True),
        MockFile(CFG_PATH, 0, b"OLD"),
    ]
    result, stage, failed = save(
        image, symbols, files, faults={"closedir": 1}, mode=6
    )
    check(failed == 0 and stage == STAGE_OK,
          f"failed-close retention probe failed at stage {stage}")
    check(not result.named("OPEN"),
          "a new OPEN ran after the predecessor close failed")
    closes = [
        call.name for call in result.calls
        if call.name in ("CLOSEDIR", "VCLOSE")
    ]
    check(closes == ["CLOSEDIR", "CLOSEDIR"],
          f"failed directory close was not retried as CLOSEDIR: {closes}")


def case_failed_predecessor_close_preserves_mode(image, symbols) -> None:
    files = [
        MockFile(CFG_DIR, 0, b"", directory=True),
        MockFile(CFG_PATH, 0, b"OLD"),
    ]
    result, stage, failed = save(
        image, symbols, files, faults={"close": 1}, mode=8
    )
    check(failed == 0 and stage == STAGE_OK,
          f"failed-close mode guard failed at stage {stage}")
    check(not result.named("READ"),
          "a retained write-only predecessor reached ROM READ")
    writes = result.named("WRITE")
    check(len(writes) == 1 and not writes[0].failed and writes[0].out_bc == 1,
          f"a retained write-only predecessor did not permit WRITE: {writes}")
    opens = result.named("OPEN")
    check(len(opens) == 1,
          "a new OPEN ran after the predecessor VCLOSE failed")
    closes = [
        call.name for call in result.calls
        if call.name in ("CLOSEDIR", "VCLOSE")
    ]
    check(closes == ["VCLOSE", "VCLOSE"],
          f"failed file close was not retried as VCLOSE: {closes}")


def case_seek_uses_live_file_descriptor(image, symbols) -> None:
    files = [MockFile(CFG_PATH, 0, b"DATA")]
    result, stage, failed = save(image, symbols, files, mode=7)
    check(failed == 0 and stage == STAGE_OK,
          f"seek execution probe failed at stage {stage}")
    seeks = result.named("LSEEK")
    check(len(seeks) == 1, f"seek probe issued {len(seeks)} LSEEK calls")
    seek = seeks[0]
    check(seek.a >= 0x14 and seek.bc == 0 and seek.de == 0 and seek.hl == 2,
          f"seek registers are not fd/SEEK_SET/DEHL=2: {seek}")


def case_retained_handles(held=False) -> None:
    base, base_symbols = build_driver()
    check(not any(name in base_symbols for name in
                  ("_spxn_xfs_open_keep", "_spxn_xfs_close_active")),
          "optional retained API leaked into the default build")
    image, symbols = build_driver((
        "SPXN_XFS_STATE_BASE=$5B30",
        "SPXN_XFS_DIR_SCRATCH=$7000",
        "SPXN_XFS_SCRATCH_PRESERVE_SIZE=0",
        "SPXN_XFS_KEEP_HANDLES=1",
    ) + (("SPXN_ROM_HELD=1",) if held else ()))
    case_relative_replace_uses_current_directory(image, symbols)
    files = [MockFile("APP.OVL", 2, b"OVLY"),
             MockFile("APP.DAT", 2, b"DATA"),
             MockFile(CFG_DIR, 0, b"", directory=True)]
    result, stage, failed = save(image, symbols, files, mode=9)
    check(failed == 0 and stage == STAGE_OK,
          f"retained files/local config failed at stage {stage}")
    opens = result.named("OPEN")
    check([(c.path, c.slot) for c in opens] ==
          [("APP.OVL", 2), ("APP.DAT", 2), (CFG_PATH, 0)],
          f"retained asset/local OPEN routing changed: {opens}")
    asset_fds = [c.out_a for c in opens[:2]]
    closes = result.named("VCLOSE")
    check([c.a for c in closes] == [opens[2].out_a, *asset_fds],
          "detaching or replacing a borrow physically closed a retained file")
    check(all(c.slot == 0 for c in result.named("OPENDIR") +
              result.named("WRITE") + result.named("CHMOD")),
          "local configuration operation escaped slot 0")
    check(len(result.named("WRITE")) == 1,
          "a borrowed read-only file reached ROM WRITE")
    check([c.a for c in result.named("READ")] ==
          [asset_fds[0], asset_fds[1], asset_fds[1]],
          "retained reads used a stale descriptor or read after release")
    for mode, faults in ((10, {"open": 1}), (11, {"close": 1}),
                         (12, {"seek": 1}), (13, {"close": 1}),
                         (14, {"fd_base": 255}), (15, {"close": 1}),
                         (16, {"fd_base": 255, "close": 1}), (17, {}), (18, {})):
        fault_files = files + ([MockFile(CFG_PATH, 0, b"OLD")]
                               if mode in (13, 15, 18) else [])
        run, stage, failed = save(image, symbols, fault_files, mode=mode, faults=faults)
        check(failed == 0 and stage == STAGE_OK,
              f"retained fault mode {mode} failed at stage {stage}")
        if mode == 10:
            check(not run.named("READ") and not run.named("VCLOSE"),
                  "invalid retained handle reached ROM I/O")
        elif mode == 11:
            closes = run.named("VCLOSE")
            check(len(closes) == 2 and closes[0].failed and not closes[1].failed,
                  "failed release did not preserve caller ownership for retry")
            check(len(run.named("READ")) == 1,
                  "release failure lost the borrow or success kept it active")
        elif mode == 12:
            check(len(run.named("LSEEK")) == 1 and run.named("LSEEK")[0].failed,
                  "seek failure was not propagated")
        elif mode in (13, 15):
            check(len(run.named("OPEN")) == 1 and not run.named("READ"),
                  "failed predecessor close permitted replacement OPEN or READ")
            check(len(run.named("VCLOSE")) == 2,
                  "failed predecessor close lost its owned descriptor")
        elif mode in (14, 16):
            check(run.named("OPEN")[0].out_a == 255 and
                  len(run.named("VCLOSE")) == (2 if mode == 16 else 1) and
                  run.named("VCLOSE")[0].a == 255 and
                  run.named("VCLOSE")[0].failed == (mode == 16) and
                  not run.named("VCLOSE")[-1].failed and not run.named("READ"),
                  "unrepresentable fd $FF was not physically closed/rejected")
        elif mode == 17:
            check(not run.named("READ") and len(run.named("VCLOSE")) == 1,
                  "invalid binding did not detach while preserving caller ownership")
        elif mode == 18:
            opens = run.named("OPEN")
            closes = run.named("VCLOSE")
            check(len(opens) == 2 and len(closes) == 2 and
                  [c.a for c in closes] == [opens[1].out_a, opens[0].out_a] and
                  closes[0].index > opens[1].index and
                  all(not c.failed for c in closes),
                  "idempotent cleanup closed a borrow or called ROM when empty")
    added = ((symbols["xfs_adapter_end"] - symbols["_spxn_xfs_close_active"]) -
             (base_symbols["xfs_adapter_end"] - base_symbols["_esx_fopen"]))
    check(symbols["_spxn_xfs_state_end"] == base_symbols["_spxn_xfs_state_end"],
          "retained extension moved fixed state ABI")
    print(f"Retained adapter gate: PASS (+{added} CODE, +0 BSS bytes)")


def reject_memory_layout(defines: tuple[str, ...], message: str) -> None:
    try:
        build_driver(defines)
    except HarnessError as error:
        check(message in str(error),
              f"invalid memory layout failed for the wrong reason: {error}")
    else:
        raise GateError(f"xfs adapter gate: accepted invalid layout: {message}")


def main() -> int:
    try:
        build_driver(())
    except HarnessError as error:
        check(
            "SPXN_XFS_STATE_BASE" in str(error)
            and "SPXN_XFS_DIR_SCRATCH" in str(error)
            and "SPXN_XFS_SCRATCH_PRESERVE_SIZE" in str(error),
            "missing memory bindings did not produce the expected assembly errors",
        )
    else:
        raise GateError("xfs adapter gate: adapter accepted implicit memory bindings")
    reject_memory_layout(
        (
            "SPXN_XFS_STATE_BASE=$7000",
            "SPXN_XFS_DIR_SCRATCH=$7008",
            "SPXN_XFS_SCRATCH_PRESERVE_SIZE=0",
        ),
        "state and directory scratch overlap",
    )
    reject_memory_layout(
        (
            "SPXN_XFS_STATE_BASE=$5B30",
            "SPXN_XFS_DIR_SCRATCH=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_BASE=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_SIZE=$0040",
            "SPXN_XFS_SCRATCH_PRESERVE_BACKUP=$7080",
        ),
        "backup overlaps directory scratch",
    )
    reject_memory_layout(
        (
            "SPXN_XFS_STATE_BASE=$5B30",
            "SPXN_XFS_DIR_SCRATCH=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_BASE=$7100",
            "SPXN_XFS_SCRATCH_PRESERVE_SIZE=$0040",
            "SPXN_XFS_SCRATCH_PRESERVE_BACKUP=$7200",
        ),
        "source must fit inside directory scratch",
    )
    image, symbols = build_driver()
    for name in ("xfs_stage", "xfs_failed", "xfs_record"):
        if name not in symbols:
            raise GateError(f"xfs adapter gate: driver map is missing {name}")
    case_first_save(image, symbols)
    case_overwrite(image, symbols)
    case_existing_dir_missing_file(image, symbols)
    case_write_failure(image, symbols)
    case_close_failure(image, symbols)
    case_scan_close_failure_keeps_existing_file(image, symbols)
    case_commit_failure(image, symbols)
    case_missing_dir_open_fails(image, symbols)
    case_created_dir_must_verify(image, symbols)
    case_missing_parent_is_rejected(image, symbols)
    case_existing_long_name_is_not_recreated(image, symbols)
    case_overlong_path_is_bounded(image, symbols)
    case_failed_predecessor_close_blocks_open(image, symbols)
    case_failed_predecessor_close_preserves_mode(image, symbols)
    case_seek_uses_live_file_descriptor(image, symbols)
    case_relative_replace_uses_current_directory(image, symbols)
    case_retained_handles()
    case_retained_handles(held=True)
    unguarded_image, unguarded_symbols = build_driver(
        (
            "SPXN_XFS_STATE_BASE=$5B30",
            "SPXN_XFS_DIR_SCRATCH=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_BASE=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_SIZE=0",
        )
    )
    _, _, unguarded_failed = save(
        unguarded_image, unguarded_symbols, [], mode=4)
    check(unguarded_failed == 1,
          "negative control did not expose scratch/live-state corruption")
    guarded_image, guarded_symbols = build_driver(
        (
            "SPXN_XFS_STATE_BASE=$5B30",
            "SPXN_XFS_DIR_SCRATCH=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_BASE=$7000",
            "SPXN_XFS_SCRATCH_PRESERVE_SIZE=$0040",
            "SPXN_XFS_SCRATCH_PRESERVE_BACKUP=$7200",
        )
    )
    case_scratch_live_range_is_preserved(guarded_image, guarded_symbols)
    check(guarded_symbols.get("_spxn_xfs_scratch_preserve_base") == 0x7000,
          "consumer preserve base override was ignored")
    check(guarded_symbols.get("_spxn_xfs_scratch_preserve_size") == 0x0040,
          "consumer preserve size override was ignored")
    check(guarded_symbols.get("_spxn_xfs_scratch_preserve_backup") == 0x7200,
          "consumer preserve backup override was ignored")
    _, relocated = build_driver(
        (
            "SPXN_XFS_STATE_BASE=$5B40",
            "SPXN_XFS_DIR_SCRATCH=$7200",
            "SPXN_XFS_SCRATCH_PRESERVE_SIZE=0",
        )
    )
    check(relocated.get("_esx_handle") == 0x5B40,
          "consumer state base override was ignored")
    check(relocated.get("_spxn_xfs_state_end") == 0x5B54,
          "consumer state extent override was ignored")
    check(relocated.get("_spxn_xfs_dir_scratch") == 0x7200,
          "consumer directory scratch override was ignored")
    print(f"XFS adapter emulated-ROM gate: PASS ({len(image)} byte driver+seam)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
