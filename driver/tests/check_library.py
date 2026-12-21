"""Link each public operation in isolation with the real sdcc_iy libraries."""

from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HOOKS = {"spxn_send_idle", "spxtime_idle", "spxicmp_ticks", "spxicmp_idle"}
# These public calls genuinely use another high-level operation. All other
# calls may bring in private implementation and ROM primitives only.
USES = {
    "spxicmp_ping": {
        "spxicmp_ticks",
        "spxicmp_idle",
        "spxinfo_has_beta2",
        "spxn_rom_error",
    },
    "spxinput_expander": {"spxinfo_has_beta2"},
    "spxcfg_copy": {"spxinfo_version"},
    "spxengine_async": {"spxengine_async_on"},
    "spxengine_result": {"spxengine_result_on"},
    "spxn_connect": {"spxn_detect"},
    "spxn_listen": {"spxn_detect"},
    "spxn_status": {"spxn_detect"},
    "spxn_accept_single": {"spxn_poll"},
    "spxn_send_all": {"spxn_send", "spxn_send_idle"},
    "spxtls_connect": {"spxtls_connect_port"},
    "spxtls_connect_port": {"spxn_resolve"},
    "spxssh_connect": {"spxn_resolve"},
    "spxmatch_open": {"spxn_resolve", "spxn_close", "spxmatch_socket_index"},
    "spxmount_mount": {"spxn_rom_error"},
    "spxf_open_long": {"spxinfo_has_beta2"},
    "spxf_replace_atomic": {"spxn_rom_error_clear"},
    "spxtime_sntp": {
        "spxn_resolve",
        "spxudp_open",
        "spxudp_poll",
        "spxudp_close",
        "spxudp_sendto",
        "spxudp_recvfrom",
        "spxtime_parse_sntp",
        "spxtime_idle",
    },
}
XFS = {
    "esx_fopen",
    "esx_fcreate",
    "esx_fopen_update",
    "esx_fopen_write_trunc",
    "esx_fread",
    "esx_fwrite",
    "esx_fclose",
    "esx_freplace",
    "esx_funlink",
    "esx_frename",
    "esx_opendir",
    "esx_readdir",
    "esx_mkdir",
    "esx_commit",
    "esx_fseek_end",
    "spxn_xfs_fseek",
    "spxn_xfs_init",
    "spxn_xfs_open_keep",
    "spxn_xfs_use_keep",
    "spxn_xfs_release_keep",
    "spxn_xfs_close_active",
}
for call in (
    "esx_fopen",
    "esx_fcreate",
    "esx_fopen_update",
    "esx_fopen_write_trunc",
    "esx_freplace",
    "esx_funlink",
    "esx_frename",
    "esx_opendir",
    "spxn_xfs_open_keep",
    "spxn_xfs_use_keep",
    "spxn_xfs_close_active",
):
    USES[call] = {"esx_fclose"}
# The private state reset is also the public init entry (same address).
USES["esx_fclose"] = USES["spxn_xfs_release_keep"] = {"spxn_xfs_init"}
for call in XFS - {"spxn_xfs_init"}:
    USES.setdefault(call, set()).add("spxn_rom_error_clear")
USES["esx_freplace"].add("spxn_rom_error")


def public_calls():
    calls = set()
    for header in ROOT.glob("spx*.h"):
        if header.stem.endswith(("_rom", "_internal")):
            continue
        source = re.sub(
            r"/\*.*?\*/", "", header.read_text(encoding="utf-8"), flags=re.S
        )
        calls.update(
            re.findall(r"^(?:int16_t|uint16_t|uint8_t|void)\s+(spx\w+)\(", source, re.M)
        )
    return calls


def closure(call):
    result = {call}
    for dependency in USES.get(call, ()):
        result.update(closure(dependency))
    return result


def link(work, libdir, call, *others, xfs=False, error=None):
    # Take the entry address: the probe itself consumes no driver state and
    # needs no invented arguments. Supply an idle hook only when requested.
    needed = closure(call)
    lines = ["SECTION code_user"]
    for name in (call, *others):
        lines.extend((f"EXTERN _{name}", f"defw _{name}"))
    for hook in sorted(needed & HOOKS):
        lines.extend((f"PUBLIC _{hook}", f"_{hook}: ret"))
    (work / "one.asm").write_text("\n".join(lines) + "\n", encoding="ascii")
    command = ["zcc", "+zx", "-clib=sdcc_iy", "--no-crt", "-m", f"-L{libdir}"]
    if xfs:
        command.append("-lspectranext_xfs")
    result = subprocess.run(
        [*command, "-lspectranext", "one.asm", "-o", "one"],
        cwd=work,
        text=True,
        capture_output=True,
    )
    if error:
        output = result.stdout + result.stderr
        if not result.returncode or not re.search(error, output, re.I):
            raise SystemExit(
                f"{call}: expected link failure matching {error}\n{output}"
            )
        return {}
    if result.returncode:
        raise SystemExit(f"{call}: {result.stdout}{result.stderr}")
    text = (work / "one.map").read_text(encoding="utf-8")
    return {
        m.group(1): int(m.group(2), 16)
        for m in re.finditer(r"^(\w+)\s*=\s*\$([\da-f]+)\b", text, re.I | re.M)
    }


def main(default, profile):
    calls = public_calls()
    roots = (calls - HOOKS) | XFS
    with tempfile.TemporaryDirectory(prefix="spx-library-") as directory:
        work = Path(directory)
        link(
            work,
            default,
            "spxf_stat",
            error=r"undefined symbol.*_spxf_stat|_spxf_stat.*undefined",
        )
        link(
            work,
            profile,
            "spxmatch_socket_index",
            "spxengine_result",
            error=r"(duplicate|multiple definition|already defined).*spxn_channel1_owner|spxn_channel1_owner.*(duplicate|already defined)",
        )
        for call in sorted(roots):
            table = link(work, profile, call, xfs=call in XFS)
            actual = {fn for fn in calls | XFS if "_" + fn in table}
            expected = closure(call)
            assert expected == actual, (
                call,
                "missing",
                expected - actual,
                "unwanted",
                actual - expected,
            )
        # Probe low-level extraction and RAM with no optional profile enabled.
        # The linker emits one reference word in code_user for each probe.
        for call, expected_bss, absent in (
            ("spxn_detect", 0, ("_spxn_regs", "_spxn_rom_hlcall", "_spxn_rom_ixcall")),
            ("spxf_open_count", 1, ("_spxn_regs", "_spxf_open", "_spxf_close")),
            ("spxtime_parse_sntp", 0, ("_spxn_regs", "_spxtime_idle", "_spxn_resolve")),
            ("spxn_rom_error", 1, ("_spxn_regs", "_spxn_rom_detect")),
            ("spxn_rom_hlcall", 8, ("_spxn_rom_ixcall", "_spxn_rom_detect")),
            ("spxn_rom_ixcall", 8, ("_spxn_rom_hlcall", "_spxn_rom_detect")),
        ):
            table = link(work, default, call)
            assert not set(absent) & table.keys(), (call, set(absent) & table.keys())
            size = sum(
                table.get(f"__bss_{section}_size", 0)
                for section in ("compiler", "user")
            )
            assert size == expected_bss, (call, "BSS", size, "expected", expected_bss)
    print(f"{len(roots)} isolated API links and six default footprint checks passed")


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
