"""Replay the released XFS MOUNT marshaller with a synthetic HTTPS credential."""

import argparse
import hashlib
from pathlib import Path
import struct
import tempfile

from test_spxf_space_rom import execute

XFS_21_SHA256 = "48a101fe1283bcbe9a32a5dcbe8124816da03d358a0838af8c9fb04d55cec161"


def review(work, page):
    # Entry and helper addresses belong to the reviewed XFS module only.
    assert hashlib.sha256(page).hexdigest() == XFS_21_SHA256
    entry = int.from_bytes(page[4:6], "little")
    for scheme, credential, valid in (
        (b"", b"", True),
        (b"Bearer", b"fixture", True),
        (b"x" * 63, b"y" * 255, True),
        (b"x" * 64, b"valid", False),
        (b"Bearer", b"y" * 256, False),
    ):
        memory = bytearray(65536)
        memory[0x2000:0x3000] = page
        # Map/unmap Page A and wait for the modeled successful controller reply.
        memory[0x20AC] = memory[0x20BE] = 0xC9
        memory[0x2098:0x209A] = bytes.fromhex("af c9")
        # At submission, retain the command and a copy of the complete auth
        # fields, so the real ROM can finish and clear its credential buffer.
        submit = bytes.fromhex("32 00 64 21 88 11 11 01 64 01 40 01 ed b0 c9")
        memory[0x208E:0x2091] = bytes.fromhex("c3 00 61")
        memory[0x6100 : 0x6100 + len(submit)] = submit
        fields = (b"https", b"fixture.invalid", b"/private", scheme, credential)
        for i, field in enumerate(fields):
            pointer = 0x7000 + i * 0x200
            struct.pack_into("<H", memory, 0x6200 + i * 2, pointer)
            memory[pointer : pointer + len(field)] = field
        # LD SP,$FF00 / LD IX,descriptor / LD A,3 / CALL module_mount.
        boot = bytes.fromhex("31 00 ff dd 21 00 62 3e 03 cd") + struct.pack("<H", entry)
        boot += bytes.fromhex("f5 e1 22 02 62")  # PUSH AF / POP HL / LD ($6202),HL
        memory[0x6000 : 0x6000 + len(boot)] = boot
        result = execute(
            work, memory, {"boot": 0x6000, "done": 0x6000 + len(boot)}, "boot"
        )
        assert result[0x6400] == int(valid)
        if valid:
            assert not result[0x6202] & 1
            assert result[0x1006] == 3
            assert result[0x6401 : 0x6401 + len(scheme) + 1] == scheme + b"\0"
            assert result[0x6441 : 0x6441 + len(credential) + 1] == credential + b"\0"
            assert result[0x11C8:0x12C8] == bytes(256)
        else:
            assert result[0x6202] & 1 and result[0x6203] == 0x15


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xfs_page", type=Path)
    with tempfile.TemporaryDirectory() as directory:
        review(Path(directory), parser.parse_args().xfs_page.read_bytes())
    print("HTTPS MOUNT scheme, credential, bounds and workspace cleanup: PASS")
