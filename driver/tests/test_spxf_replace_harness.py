#!/usr/bin/env python3
"""Execute the atomic-replace contract against the real Z80 ROM bridge."""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

from installer_harness import HarnessError, MockFile, run_installer  # noqa: E402

DRIVER = ROOT / "tests" / "harness_spxf_replace.asm"
CALLER = ROOT / "tests" / "harness_spxf_replace_call.c"
REPLACE = ROOT / "spxf_replace.asm"
ROM = ROOT / "spxn_rom.asm"
ORIGIN = 0x6000
EINVAL = 0xFFFA
EPROTO = 0xFFF9
EROM = 0xFFFF
TARGET = "/TARGET.CFG"
TEMP = "/TARGET.TMP"
PAYLOAD = b"NEW!"
VERIFY = ["OPEN", "LSEEK", "LSEEK", "READ", "VCLOSE"]


class GateError(SystemExit):
    pass


def check(condition, message):
    if not condition:
        raise GateError("atomic replace harness: " + message)


def build_candidate(profile=False):
    zcc = shutil.which("zcc")
    if zcc is None:
        raise HarnessError("zcc not found")
    with tempfile.TemporaryDirectory(prefix="spxf-replace-") as raw:
        base = Path(raw) / "candidate"
        command = [
            zcc,
            "+zx",
            "-clib=sdcc_iy",
            "-compiler=sdcc",
            "-SO3",
            "--opt-code-size",
            "--max-allocs-per-node200000",
            "--no-crt",
            "-m",
            str(DRIVER),
            str(CALLER),
            str(REPLACE),
            str(ROM),
            "-o",
            str(base),
        ]
        if profile:
            command += ["-Ca-DSPXF_MOUNT_PROFILE_1_6",
                        str(ROOT / "tests/harness_mount_profile_ready.asm")]
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True, check=False
        )
        if completed.returncode:
            raise HarnessError((completed.stdout + completed.stderr).strip())
        image = Path(str(base) + "_code_user.bin").read_bytes()
        map_text = Path(str(base) + ".map").read_text(
            encoding="utf-8", errors="replace"
        )
    symbols = {
        match.group(1): int(match.group(2), 16)
        for match in re.finditer(
            r"^(\w+)\s*=\s*\$([0-9A-Fa-f]+)\b", map_text, re.MULTILINE
        )
    }
    return image, symbols


def get_word(memory, address):
    return memory[address] | (memory[address + 1] << 8)


def put_word(image, symbols, name, value):
    offset = symbols[name] - ORIGIN
    image[offset] = value & 0xFF
    image[offset + 1] = value >> 8


def execute(
    image,
    symbols,
    *,
    target=None,
    temp=None,
    buf=None,
    length=4,
    files=None,
    faults=None,
    page_a=0,
):
    candidate = bytearray(image)
    put_word(
        candidate,
        symbols,
        "atomic_target_arg",
        symbols["atomic_target"] if target is None else target,
    )
    put_word(
        candidate,
        symbols,
        "atomic_temp_arg",
        symbols["atomic_temp"] if temp is None else temp,
    )
    put_word(
        candidate,
        symbols,
        "atomic_buf_arg",
        symbols["atomic_buf"] if buf is None else buf,
    )
    put_word(candidate, symbols, "atomic_len_arg", length)
    result = run_installer(
        bytes(candidate),
        files if files is not None else [MockFile(TARGET, 0, b"OLD")],
        mounted=(0,),
        start_slot=0,
        faults=faults,
        firmware_14_page_a=page_a,
    )
    memory = result.memory
    check(
        get_word(memory, symbols["atomic_sp_before"])
        == get_word(memory, symbols["atomic_sp_after"]),
        "callee did not restore SP",
    )
    check(
        get_word(memory, symbols["atomic_ix_before"])
        == get_word(memory, symbols["atomic_ix_after"]),
        "callee did not restore IX",
    )
    check(
        get_word(memory, symbols["atomic_iy_before"])
        == get_word(memory, symbols["atomic_iy_after"]),
        "callee did not restore IY",
    )
    return result, get_word(memory, symbols["atomic_result"])


def body(result):
    """Calls after the mount primer: OPENDIR on the temp path (and CLOSEDIR if
    it opened), which points the XFS module at the temp's slot before the
    UNLINK that does not select one."""
    calls = list(result.calls)
    check(calls and calls[0].name == "OPENDIR", f"no mount primer: {result.trace()}")
    check(calls[0].path == TEMP, "mount primer used the wrong path")
    calls = calls[1:]
    if calls and calls[0].name == "CLOSEDIR":
        calls = calls[1:]
    return calls


def names(result):
    return [call.name for call in body(result)]


def assert_success_geometry(result, symbols, write_counts):
    expected = (
        ["UNLINK", "OPEN"]
        + ["WRITE"] * len(write_counts)
        + ["VCLOSE", "CHMOD"]
        + VERIFY
        + ["RENAME"]
        + VERIFY
    )
    check(names(result) == expected, f"wrong success trace: {result.trace()}")
    unlink, opened = body(result)[:2]
    check(unlink.path == TEMP, "initial UNLINK used the wrong path")
    check(
        opened.path == TEMP and opened.de == 0x0302 and opened.bc == 0,
        "OPEN geometry is wrong",
    )
    fd = opened.out_a
    offset = 0
    for call, returned in zip(result.named("WRITE"), write_counts):
        check(call.a == fd, "WRITE used the wrong fd")
        check(
            call.hl == symbols["atomic_buf"] + offset,
            "WRITE used the wrong buffer address",
        )
        check(call.bc == len(PAYLOAD) - offset, "WRITE used the wrong remaining length")
        check(call.out_bc == returned, "WRITE returned an unexpected count")
        offset += returned
    close = result.named("VCLOSE")[0]
    commit = result.named("CHMOD")[0]
    rename = result.named("RENAME")[0]
    check(close.a == fd, "VCLOSE used the wrong fd")
    check(commit.path == TEMP and commit.de == 0x8000, "CHMOD commit geometry is wrong")
    check(
        rename.path == TEMP and rename.de == symbols["atomic_target"],
        "RENAME geometry is wrong",
    )


def check_success(image, symbols):
    result, rc = execute(image, symbols)
    check(rc == 0, "complete replace failed")
    assert_success_geometry(result, symbols, [4])
    target = result.file(TARGET)
    check(
        target is not None and target.data == PAYLOAD and target.committed,
        "destination does not contain committed NEW",
    )
    check(result.file(TEMP) is None, "temporary survived successful rename")

    result, rc = execute(image, symbols, faults={"short": 1})
    check(rc == 0, "short-write completion failed")
    assert_success_geometry(result, symbols, [1, 3])

    result, rc = execute(
        image,
        symbols,
        files=[
            MockFile(TARGET, 0, b"OLD"),
            MockFile(TEMP, 0, b"STALE", committed=False),
        ],
    )
    check(rc == 0 and body(result)[0].result == 0, "residual temporary was not removed")

    result, rc = execute(
        image,
        symbols,
        files=[
            MockFile(TARGET, 0, b"OLD"),
            MockFile(TEMP, 0, b"STALE", committed=True),
        ],
    )
    check(names(result)[0] == "UNLINK", "committed leftover skipped the initial UNLINK")
    check(body(result)[0].failed, "committed leftover UNLINK did not fail")
    check("OPEN" in names(result), "UNLINK carry failed closed before OPEN")

    # A failed UNLINK returns the caller's page-A number, not an errno, so any
    # carry continues to OPEN, which reports the real error.
    result, rc = execute(image, symbols, faults={"unlink": 1})
    check(rc == 0, f"UNLINK carry failed closed: {result.trace()}")
    check(names(result)[:2] == ["UNLINK", "OPEN"], "UNLINK carry skipped OPEN")

    result, rc = execute(image, symbols, buf=0, length=0)
    check(
        rc == 0 and not result.named("WRITE"),
        "zero-length NULL buffer was not accepted",
    )
    target = result.file(TARGET)
    check(
        target is not None and target.data == b"" and target.committed,
        "empty replacement was not committed",
    )


def check_invalid_arguments(image, symbols):
    cases = (
        {"target": 0},
        {"temp": 0},
        {"temp": symbols["atomic_target"]},
        {"temp": symbols["atomic_target_same"]},
        {"buf": 0, "length": 1},
        {"length": 0x8000},
        {"target": symbols["atomic_prefixed"]},
        {"temp": symbols["atomic_prefixed"]},
        {"temp": symbols["atomic_foreign_temp"]},
        {"temp": symbols["atomic_nested_temp"]},
    )
    cases += tuple(
        {argument: symbols[name]}
        for argument in ("target", "temp")
        for name in (
            "atomic_empty",
            "atomic_space",
            "atomic_trailing_space",
            "atomic_128",
            "atomic_prefix_128",
            "atomic_prefix_empty",
            "atomic_prefix_space",
            "atomic_long_target",
            "atomic_overlong",
        )
    )
    for case in cases:
        result, rc = execute(image, symbols, **case)
        check(
            rc == EINVAL and not result.calls, f"invalid arguments reached ROM: {case}"
        )
        check(result.file(TARGET).data == b"OLD", "invalid path changed OLD")


def check_maximum_paths(image, symbols):
    # The mock file table stores 23-byte names. Stop at OPEN instead of claiming
    # long-name filesystem semantics; 127 effective bytes must pass validation.
    for temp in ("atomic_max_temp", "atomic_max_prefix_temp"):
        result, rc = execute(image, symbols,
                             target=symbols["atomic_max_target"],
                             temp=symbols[temp], faults={"open": 1})
        check(rc == EROM, f"127-byte paths rejected: {result.trace()}")
        check([call.name for call in result.calls] == ["OPENDIR", "UNLINK", "OPEN"],
              f"127-byte paths did not reach OPEN: {result.trace()}")
        check(result.named("OPEN")[0].hl == symbols[temp] + (2 if "prefix" in temp else 0),
              "127-byte temporary pointer changed")
        check(result.file(TARGET).data == b"OLD", "failed OPEN changed OLD")


def check_count_failures(image, symbols):
    for mode in (0x80, 0x40):
        result, rc = execute(image, symbols, faults={"short": mode})
        check(rc == EPROTO, f"invalid WRITE count mode {mode} returned {rc:#06x}")
        check(
            names(result) == ["UNLINK", "OPEN", "WRITE", "VCLOSE", "UNLINK"],
            f"invalid WRITE count cleanup is wrong: {result.trace()}",
        )
        check(result.file(TARGET).data == b"OLD", "protocol failure changed OLD")
        check(result.file(TEMP) is None, "protocol failure retained temporary")


def rom_error(result, symbols):
    return result.memory[symbols["_spxn_rom_last_error"]]


def check_error_attribution(image, symbols):
    """spxn_rom_error() after the call names the step that failed, or 0: neither
    the best-effort UNLINK nor the cleanup after a failure may leave its byte."""
    page_a = 0x5A  # firmware 1.4: a failed UNLINK returns this, not an errno
    result, rc = execute(image, symbols, page_a=page_a)
    check(rc == 0 and body(result)[0].failed, "absent temporary did not fail UNLINK")
    check(rom_error(result, symbols) == 0, "best-effort UNLINK left its byte")
    result, rc = execute(image, symbols, faults={"write": 1, "unlink": 2}, page_a=page_a)
    check(rc == EROM and result.named("UNLINK")[-1].failed, "cleanup UNLINK did not fail")
    check(rom_error(result, symbols) == 0x12, "cleanup replaced the WRITE errno")
    result, rc = execute(image, symbols, faults={"short": 0x80, "unlink": 2}, page_a=page_a)
    check(rc == EPROTO and rom_error(result, symbols) == 0, "a protocol failure kept a ROM byte")


def check_stage_failures(image, symbols):
    cases = (
        ("open", ["UNLINK", "OPEN"]),
        ("write", ["UNLINK", "OPEN", "WRITE", "VCLOSE", "UNLINK"]),
        ("close", ["UNLINK", "OPEN", "WRITE", "VCLOSE", "UNLINK"]),
        ("chmod", ["UNLINK", "OPEN", "WRITE", "VCLOSE", "CHMOD", "UNLINK"]),
        (
            "rename",
            ["UNLINK", "OPEN", "WRITE", "VCLOSE", "CHMOD"] + VERIFY + ["RENAME"],
        ),
    )
    for fault, expected in cases:
        result, rc = execute(image, symbols, faults={fault: 1})
        check(rc == EROM, f"{fault} failure returned {rc:#06x}")
        check(
            names(result) == expected,
            f"{fault} failure trace is wrong: {result.trace()}",
        )
        check(result.file(TARGET).data == b"OLD", f"{fault} failure changed OLD")
        temporary = result.file(TEMP)
        if fault == "rename":
            check(
                temporary is not None
                and temporary.data == PAYLOAD
                and temporary.committed,
                "rename failure did not preserve committed temporary",
            )
        else:
            check(temporary is None, f"{fault} failure retained temporary")


def check_overlay(image, symbols):
    def run(old, faults=None, **kwargs):
        files = [
            MockFile(TARGET, 0, old, committed=False),
            MockFile(TARGET, 0, b"previous flash"),
        ]
        return execute(
            image,
            symbols,
            files=files,
            faults={"overlay_rename": 1, **(faults or {})},
            **kwargs,
        )

    for old in (b"LOCAL", b"OLD!", b"", PAYLOAD):
        result, rc = run(old, temp=symbols["atomic_prefix_temp"])
        check(rc == 0 and rom_error(result, symbols) == 0, result.trace())
        check(
            result.file(TARGET).data == PAYLOAD and result.file(TEMP) is None,
            "reopen did not see NEW immediately",
        )
        unlinks = [c.path for c in result.named("UNLINK")]
        check(unlinks == ([TEMP] if old == PAYLOAD else [TEMP, TARGET]), result.trace())

    for fault in (
        {"corrupt": 1},
        {"seek": 1},
        {"close": 2},
        {"rename": 1},
        {"open": 3},
        {"open": 4},  # uncertain whether the source disappeared
        {"read": 2},
        {"close": 3},
        {"unlink": 2},
    ):
        result, rc = run(b"OLD!", fault)
        check(rc != 0 and result.file(TARGET).data == b"OLD!", result.trace())
        check(
            all(c.path != TARGET or c.failed for c in result.named("UNLINK")),
            "ambiguous error removed the visible target",
        )
        if fault == {"corrupt": 1}:
            check(rc == EPROTO and not result.named("RENAME"), result.trace())

    result, rc = run(
        b"LOCAL", {"read": 2}
    )  # length mismatch, then failed read after peel
    check(rc == EROM and result.file(TARGET).data == PAYLOAD, result.trace())
    check([c.path for c in result.named("UNLINK")] == [TEMP, TARGET], result.trace())
    result, rc = run(b"OLD", buf=0, length=0)
    check(rc == 0 and result.file(TARGET).data == b"", result.trace())
    # Same length, different byte after two full chunks.
    payload = b"/" + b"A" * 190
    result, rc = run(
        payload[:-1] + b"B", buf=symbols["atomic_long_target"], length=len(payload)
    )
    check(rc == 0 and result.file(TARGET).data == payload, result.trace())
    check(all(0 < c.bc <= 64 for c in result.named("READ")), "unbounded read")

    for leftover in (TARGET, TEMP):
        # Leave a second visible entry at the target, or a lower temp that
        # reappears after rename. Neither case permits a second peel.
        files = [MockFile(TARGET, 0, b"LOCAL", committed=False)]
        if leftover == TEMP:
            files.extend(
                [
                    MockFile(TEMP, 0, b"old", committed=False),
                    MockFile(TEMP, 0, b"scratch", committed=False),
                ]
            )
        files.append(MockFile(leftover, 0, b"lower", committed=False))
        result, rc = execute(image, symbols, files=files, faults={"overlay_rename": 1})
        check(rc == EPROTO and result.file(leftover).data == b"lower", result.trace())
        unlinks = [c.path for c in result.named("UNLINK")]
        check(
            unlinks == ([TEMP, TARGET] if leftover == TARGET else [TEMP]),
            result.trace(),
        )


def main():
    image, symbols = build_candidate()
    check_success(image, symbols)
    check_invalid_arguments(image, symbols)
    check_maximum_paths(image, symbols)
    check_count_failures(image, symbols)
    check_stage_failures(image, symbols)
    check_error_attribution(image, symbols)
    check_overlay(image, symbols)
    print("atomic replace Z80 harness: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
