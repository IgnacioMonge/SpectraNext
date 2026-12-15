"""Compare the C and opt-in TCP paths at the SDCC and cartridge ABIs."""

from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess
import tempfile

from test_rom_dispatch import symbols


ROOT = Path(__file__).resolve().parents[1]
BUF = 0x70F9
FD_OUT = 0x5000
STACK = 0xF000
EVENTS = 0x4000
REPLIES = 0x4800
STATE = ("state", "listen_fd", "conn_fd", "have_listen", "poll_in")
CLOSED, LISTENING, CONNECTED, SINGLE = range(4)
# Raw F, A, BC. Set unrelated flag bits too. Never infer Z from the count.
ERROR = (0xC5, 0xFA, 0xFFFF)
OK = (0x84, 0x87, 0xD00D)
OPEN = (0x84, 0xFF, 0x2345)


@dataclass(frozen=True)
class Case:
    name: str
    args: tuple = ()
    replies: tuple = ()
    state: int = CONNECTED
    grant: int = 0
    listener: int = 0
    detect: int = 1


def count(n):
    return (0x90, 0xAB, n)


def vectors():
    for state in (CLOSED, LISTENING, CONNECTED, SINGLE):
        yield Case("internal_stream_fd", state=state)
    for state in (CLOSED, LISTENING):
        for name in ("send", "recv", "send_all"):
            yield Case(name, (BUF, 3) + ((1,) if name == "send_all" else ()),
                       state=state, grant=1)
        yield Case("recv", (BUF, 0), state=state, grant=1)

    for size, sent in ((0, 0), (0, 1), (255, 256), (1023, 1023), (1024, 1024),
                       (1025, 1025), (32767, 1024), (32767, 0), (345, 12)):
        yield Case("send", (BUF, size), (count(sent),), SINGLE, grant=1)
    yield Case("send", (BUF, 1025), (ERROR,), grant=1)
    for grant in (0, 1):
        yield Case("recv", (BUF, 0), grant=grant)
    yield Case("recv", (BUF, 1))
    for size, got in ((1, 0), (1, 1), (255, 256), (1025, 1025),
                      (32767, 32767), (32767, 32768)):
        yield Case("recv", (BUF, size), (count(got),), SINGLE, grant=1)
    yield Case("recv", (BUF, 1), (ERROR,), grant=1)

    yield Case("poll", state=CLOSED, grant=1)
    for state in (LISTENING, CONNECTED, SINGLE):
        for reply in (ERROR, (0x40, 0, 0xFFFF), count(0xAB00), count(1),
                      count(2), count(4), count(7), count(0xABFF)):
            yield Case("poll", (), (reply,), state, grant=1, listener=1)

    yield Case("send_all", (BUF, 0, 1), state=CLOSED)
    for size, budget, replies in (
        (1026, 0, (count(1024), count(2))),
        (10, 2, (count(0), count(7), count(0), count(3))),
        (10, 1, (count(0), count(7), count(0))),
        (1, 0, (count(0),)),
        (1, 256, (count(0), count(1))),
        (8, 1, (count(2), ERROR)),
        (8, 1, (count(2), count(7))),
    ):
        yield Case("send_all", (BUF, size, budget), replies, grant=1)

    yield Case("connect", (BUF, 22), state=LISTENING)
    for hardware in (-1, 0, 1):
        for port in (22, 443):
            yield Case("connect", (BUF, port), state=CLOSED, detect=hardware)
    for port in (0, 187, 278, 65535):
        yield Case("connect", (BUF, port), (OPEN, OK), CLOSED)
    for name, args in (("connect", (BUF, 1883)),
                       ("private_connect_stream", (BUF, 443, 0xFFF0))):
        for replies in ((ERROR,), (OPEN, ERROR, OK), (OPEN, ERROR, (1, 0xFE, 0)),
                        ((0, 0, 0), OK)):
            yield Case(name, args, replies, CLOSED)
    for selector in (0, 0xFFF0, 0xFFF1):
        for reply in (OPEN, ERROR):
            yield Case("private_rom_socket", (FD_OUT, selector), (reply,), CLOSED)
    for reply in (OK, ERROR):
        yield Case("private_rom_close", (0xFF,), (reply,))
        yield Case("close", (), (reply,), LISTENING, listener=1)
        yield Case("close", (), (reply,), SINGLE, grant=1)
        yield Case("close", (), (reply, ERROR), CONNECTED, grant=1, listener=1)
    yield Case("close", state=CLOSED)

    # Also exercise the unmodified C callers across the new assembly entries.
    for replies in ((ERROR,), (OPEN, ERROR, OK), (OPEN, OK, ERROR, ERROR),
                    (OPEN, OK, OK)):
        yield Case("listen", (), replies, CLOSED)
    for reply in (ERROR, count(0), count(1), count(0x81)):
        yield Case("accept_single", (), (reply,), LISTENING, listener=1)
    for selector in (0xFFF0, 0xFFF1):
        for replies in ((OPEN, ERROR, OK), (OPEN, OK)):
            yield Case("internal_connect_offload", (BUF, 8883, selector), replies, CLOSED)


def build(work, asm):
    base = work / ("asm" if asm else "ref")
    command = [
        "zcc", "+zx", "-vn", "-clib=sdcc_iy", "-compiler=sdcc", "-Cs--no-reg-params",
        "--opt-code-size", "--fomit-frame-pointer", "-SO3", "--no-crt", "-m", "-I.",
        "-Dspxn_rom_detect=mock_detect", "-Ca-DSPXN_ROM_HELD",
        "tests/spxn_io_fixture.asm", "spxn.c", "spxn_stream.c", "spxn_rom.asm",
        "-o", str(base),
    ]
    if asm:
        command.append("-DSPXN_Z80_IO")
    subprocess.run(command, cwd=ROOT, check=True)
    table = symbols(base.with_suffix(".map").read_text(encoding="utf-8"))
    if ("_spxn_transfer" in table) != asm:
        raise AssertionError("incorrect TCP implementation linked")
    memory = bytearray(65536)
    code = Path(str(base) + "_code_user.bin").read_bytes()
    memory[0x6000:0x6000 + len(code)] = code
    for entry in (0x3E00, 0x3E03, 0x3E06, 0x3E0C, 0x3E0F, 0x3E12, 0x3E15, 0x3E24, 0x3FFA):
        target = "mock_hlcall" if entry == 0x3FFA else "mock_rom"
        struct.pack_into("<BH", memory, entry, 0xC3, table[target])
    return memory, table


def run(work, image, case, held):
    template, table = image
    ram = template.copy()
    for field, value in zip(STATE, (case.state, 0x16, 0xF3, case.listener, case.grant)):
        ram[table["_spxn_private_" + field]] = value
    ram[table["_spxn_rom_last_error"]] = 0x72
    ram[table["_spxn_rom_held"]] = int(held)
    regs = table["_spxn_regs"]
    ram[regs:regs + 7] = bytes.fromhex("af 34 12 fe ff 78 56")
    ram[FD_OUT] = 0xCC
    struct.pack_into("<h", ram, table["hardware"], case.detect)
    struct.pack_into("<H", ram, table["test_entry"], table["_spxn_" + case.name])
    fmt = "B" if case.name == "private_rom_close" else "H" * len(case.args)
    frame = struct.pack("<H" + fmt, table["test_return"], *case.args)
    ram[STACK:STACK + len(frame)] = frame
    for i, reply in enumerate(case.replies):
        struct.pack_into("<BBH", ram, REPLIES + i * 4, *reply)

    (work / "in.bin").write_bytes(ram)
    subprocess.run(["z88dk-ticks", "-mz80", "-l", "0", "-pc", "6000",
                    "-end", f"{table['test_done']:04x}", "-counter", "1000000",
                    "-output", "out.bin", "in.bin"], cwd=work, check=True,
                   stdout=subprocess.DEVNULL)
    out = (work / "out.bin").read_bytes()

    def word(symbol):
        return struct.unpack_from("<H", out, table[symbol])[0]

    pc = struct.unpack_from("<H", out, 0x10006)[0]
    sp = STACK + (2 if case.name.startswith("private_") else len(frame))
    actual = pc, word("test_sp"), word("test_ix"), word("test_iy"), out[table["test_iff"]]
    if actual != (table["test_done"], sp, 0x1357, 0x2468, int(not held)):
        raise AssertionError(f"{case} held={held}: bad PC/SP/IX/IY/IFF {actual}")
    if (word("replies") != REPLIES + 4 * len(case.replies)
            or out[table["paged_calls"]] != (0 if held else len(case.replies))):
        raise AssertionError(f"{case} held={held}: unexpected ROM dispatch count")

    return {
        "result": None if case.name in ("close", "private_rom_close") else word("test_result"),
        "state": tuple(out[table["_spxn_private_" + name]] for name in STATE),
        "fd_out": out[FD_OUT],
        "error": out[table["_spxn_rom_last_error"]],
        "register_block": out[regs:regs + 7].hex(),
        "calls": list(struct.iter_unpack("<HBHH", out[EVENTS:word("events")])),
    }


def main():
    cases = list(vectors())
    with tempfile.TemporaryDirectory(prefix="spxn-io-") as raw:
        work = Path(raw)
        reference, candidate = build(work, False), build(work, True)
        for case in cases:
            for held in (False, True):
                expected = run(work, reference, case, held)
                actual = run(work, candidate, case, held)
                if expected != actual:
                    raise AssertionError(f"{case} held={held}\nC: {expected}\nASM: {actual}")
    print(f"TCP C/Z80: {len(cases)} cases, paged and held, passed")


if __name__ == "__main__":
    main()
