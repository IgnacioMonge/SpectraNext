from __future__ import annotations

import argparse
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import proof_collector


RAW_SNAPSHOTS = bytes.fromhex(
    "02 00 00 22 21 00 00 14 00 00 00 00 00 00 00 00 14 20 15 80 80 "
    "02 00 00 22 21 00 01 17 00 00 00 00 00 00 00 00 14 20 15 80 80"
)


class ProofCollectorTests(unittest.TestCase):
    def test_report_session_parses_fragmented_protocol_lines(self) -> None:
        chunks = (
            b"REPORT A",
            b" COMPLETE\nLISTEN 20",
            b"02\nDONE all checks passed\n",
            b"",
        )
        with mock.patch.object(
            proof_collector, "recv_before_deadline", side_effect=chunks
        ):
            session = proof_collector.receive_report_session(
                mock.Mock(), time.monotonic() + 1
            )

        self.assertTrue(session.complete)
        self.assertEqual(session.markers, {proof_collector.REPORT_A})
        self.assertEqual(session.announced_port, 2002)
        self.assertTrue(session.success_done)
        self.assertEqual(
            session.lines,
            [proof_collector.REPORT_A, "LISTEN 2002", proof_collector.SUCCESS_DONE],
        )

    def test_report_session_preserves_partial_lines_on_timeout(self) -> None:
        with mock.patch.object(
            proof_collector,
            "recv_before_deadline",
            side_effect=(b"FAIL partial\n", TimeoutError()),
        ):
            session = proof_collector.receive_report_session(
                mock.Mock(), time.monotonic() + 1
            )

        self.assertFalse(session.complete)
        self.assertEqual(session.lines, ["FAIL partial"])

    def test_outbound_markers_must_come_from_distinct_sessions(self) -> None:
        both = proof_collector.ReportSession(
            [], {proof_collector.REPORT_A, proof_collector.REPORT_C}, None, True, True
        )
        only_a = proof_collector.ReportSession(
            [], {proof_collector.REPORT_A}, None, False, True
        )
        only_c = proof_collector.ReportSession(
            [], {proof_collector.REPORT_C}, None, True, True
        )

        self.assertFalse(proof_collector.outbound_complete([both]))
        self.assertTrue(proof_collector.outbound_complete([only_a, only_c]))

    def test_versioned_dump_requires_phase_b_outcome_flags(self) -> None:
        valid, diagnosis = proof_collector.classify_register_dump(
            RAW_SNAPSHOTS + bytes((2, 7))
        )
        self.assertTrue(valid)
        self.assertIn("flags 07", diagnosis)

        valid, diagnosis = proof_collector.classify_register_dump(
            RAW_SNAPSHOTS + bytes((2, 3))
        )
        self.assertFalse(valid)
        self.assertIn("all-checks", diagnosis)

    def test_version_and_length_are_machine_checked(self) -> None:
        valid, diagnosis = proof_collector.classify_register_dump(
            RAW_SNAPSHOTS + bytes((1, 7))
        )
        self.assertFalse(valid)
        self.assertIn("unsupported dump version", diagnosis)

        valid, diagnosis = proof_collector.classify_register_dump(RAW_SNAPSHOTS)
        self.assertFalse(valid)
        self.assertIn("invalid dump length", diagnosis)

    def test_dump_watcher_does_not_stop_on_partial_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "spxn-regdump.bin"
            received = threading.Event()
            valid = threading.Event()
            worker = threading.Thread(
                target=proof_collector.watch_register_dump,
                args=(path, time.monotonic() + 2, received, valid),
            )
            worker.start()
            path.write_bytes(RAW_SNAPSHOTS)
            time.sleep(0.35)
            self.assertFalse(valid.is_set())
            path.write_bytes(RAW_SNAPSHOTS + bytes((2, 7)))
            worker.join(1.5)
            self.assertTrue(received.is_set())
            self.assertTrue(valid.is_set())

    @unittest.skipIf(os.name == "nt", "Unix permission-mode regression")
    def test_dump_watcher_recovers_tnfs_owner_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "spxn-regdump.bin"
            path.write_bytes(RAW_SNAPSHOTS + bytes((2, 7)))
            path.chmod(0o005)
            received = threading.Event()
            valid = threading.Event()
            worker = threading.Thread(
                target=proof_collector.watch_register_dump,
                args=(path, time.monotonic() + 2, received, valid),
            )
            worker.start()
            worker.join(1.5)
            self.assertTrue(received.is_set())
            self.assertTrue(valid.is_set())
            self.assertTrue(path.stat().st_mode & 0o600)

    def test_slow_peer_cannot_extend_receive_deadline(self) -> None:
        receiver, sender = socket.socketpair()
        stop = threading.Event()

        def drip() -> None:
            while not stop.is_set():
                try:
                    sender.sendall(b"x")
                except OSError:
                    return
                time.sleep(0.02)

        worker = threading.Thread(target=drip, daemon=True)
        worker.start()
        started = time.monotonic()
        deadline = started + 0.15
        received = 0
        try:
            with self.assertRaises(TimeoutError):
                while True:
                    received += len(
                        proof_collector.recv_before_deadline(receiver, 1, deadline)
                    )
        finally:
            stop.set()
            receiver.close()
            sender.close()
            worker.join(0.5)

        self.assertGreater(received, 1)
        self.assertLess(time.monotonic() - started, 0.5)

    def test_explicit_peer_parser(self) -> None:
        self.assertEqual(
            proof_collector.parse_peer("127.0.0.1:2002"),
            ("127.0.0.1", 2002),
        )
        for value in ("127.0.0.1", ":2002", "host:nope", "host:0"):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    proof_collector.parse_peer(value)

    def test_fusex_mode_arms_peer_after_two_empty_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dump_path = Path(directory) / "spxn-regdump.bin"
            with socket.socket() as collector_reservation:
                collector_reservation.bind(("127.0.0.1", 0))
                collector_port = collector_reservation.getsockname()[1]

            peer_server = socket.socket()
            peer_server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            peer_server.bind(("127.0.0.1", 0))
            peer_server.listen(1)
            peer_port = peer_server.getsockname()[1]
            peer_connected = threading.Event()

            def accept_peer() -> None:
                try:
                    conn, _ = peer_server.accept()
                    with conn:
                        conn.recv(16)
                        peer_connected.set()
                finally:
                    peer_server.close()

            peer_worker = threading.Thread(target=accept_peer, daemon=True)
            peer_worker.start()

            options = argparse.Namespace(
                port=collector_port,
                timeout=3,
                peer=("127.0.0.1", peer_port),
                dump_path=dump_path,
            )
            result: list[int] = []
            collector_worker = threading.Thread(
                target=lambda: result.append(proof_collector.run(options)),
                daemon=True,
            )
            collector_worker.start()

            deadline = time.monotonic() + 1.0
            while True:
                try:
                    with socket.create_connection(
                        ("127.0.0.1", collector_port), timeout=0.1
                    ):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        self.fail("collector did not start")
                    time.sleep(0.01)

            self.assertFalse(peer_connected.wait(0.15))
            with socket.create_connection(("127.0.0.1", collector_port), timeout=0.5):
                pass
            self.assertTrue(peer_connected.wait(1.0))

            dump_path.write_bytes(RAW_SNAPSHOTS + bytes((2, 7)))
            collector_worker.join(2.0)
            self.assertEqual(result, [0])


if __name__ == "__main__":
    unittest.main()
