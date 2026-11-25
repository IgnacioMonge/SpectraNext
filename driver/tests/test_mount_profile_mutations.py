"""Execute optional ASM paths with real bridge, retaining baseline failures."""
import test_spxf_replace_harness as atomic
import test_xfs_adapter_harness as compact
from installer_harness import MockFile, run_installer


def toggle(image, symbols, ready):
    result = bytearray(image)
    result[symbols["_spxf_mount_profile_ready"] - 0x6000] = ready
    return bytes(result)


def counts(result):
    return len(result.named("OPENDIR")), len(result.named("CLOSEDIR"))


def check_atomic():
    image, symbols = atomic.build_candidate(profile=True)
    for ready in (0, 1):
        candidate = toggle(image, symbols, ready)
        for fault in (None, "open", "write", "close", "chmod", "rename"):
            result, rc = atomic.execute(candidate, symbols,
                                        faults={fault: 1} if fault else None)
            assert counts(result) == ((0, 0) if ready else (1, 0))
            target = result.file(atomic.TARGET)
            assert target is not None
            assert target.data == (b"OLD" if fault else atomic.PAYLOAD)
            assert rc == (atomic.EROM if fault else 0)
    print("mount profile atomic: success + five failures PASS; OPENDIR/CLOSEDIR 1/0 -> 0/0")


def check_compact():
    image, symbols = compact.build_driver(profile=True)
    for fault in (None, "write", "close", "chmod"):
        observed = []
        for ready in (0, 1):
            candidate = toggle(image, symbols, ready)
            result = run_installer(candidate, [], mounted=(0, 2), start_slot=2,
                                   faults={fault: 1} if fault else None)
            observed.append(result)
            if not fault:
                target = result.file(compact.CFG_PATH)
                assert target is not None and target.data == compact.RECORD
                assert target.committed
            assert result.memory[symbols["xfs_failed"]] == bool(fault)
        # Remove only primers. All actual scan-directory and file operations,
        # register arguments, and final target contents must remain identical.
        old_calls = compact.strip_primers(observed[0].calls)
        new_calls = observed[1].calls
        def geometry(calls):
            return [(c.name, c.slot, c.path,
                     c.a if c.name in ("VCLOSE", "CLOSEDIR", "READ", "WRITE", "READDIR", "SETMOUNTPOINT") else None,
                     (c.bc, c.de) if c.name in ("OPEN", "READ", "WRITE", "CHMOD") else None)
                    for c in calls]
        # Addresses differ neither here: both executions use the same image.
        assert geometry(old_calls) == geometry(new_calls)
        saved_open = counts(observed[0])[0] - counts(observed[1])[0]
        assert saved_open >= 2
        print(f"mount profile compact fault={fault}: PASS; OPENDIR/CLOSEDIR {counts(observed[0])} -> {counts(observed[1])}")


if __name__ == "__main__":
    check_atomic()
    check_compact()
