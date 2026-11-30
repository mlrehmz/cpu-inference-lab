"""Check resource decisions, process termination, and exclusive ownership."""
from collections import deque
import fcntl
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lab_guard


def sample(**overrides):
    return dict(
        clock=100, temperature_c=70, available_kib=4 * 1024 * 1024,
        throttle_counts={"package": 0}, swap_pages=0, cpu_pressure_avg10=2,
    ) | overrides


class LabGuardTests(unittest.TestCase):
    def test_thresholds_and_hysteresis(self):
        previous = sample(clock=99)
        for change in (
            {"temperature_c": 85}, {"available_kib": 2 * 1024 * 1024},
            {"throttle_counts": {"package": 1}},
        ):
            with self.subTest(change=change):
                self.assertIsNotNone(lab_guard.condition(sample(**change), previous, 4096))
        self.assertIsNone(lab_guard.condition(sample(temperature_c=78), previous, 4096))
        self.assertIsNotNone(lab_guard.condition(
            sample(temperature_c=78), previous, 4096, recovering=True
        ))

    def test_swap_requires_a_full_window(self):
        window = deque()
        self.assertIsNone(lab_guard.sustained_swap(sample(clock=1), window, 4096))
        self.assertIsNone(lab_guard.sustained_swap(
            sample(clock=1.25, swap_pages=1368), window, 4096
        ))
        self.assertIsNone(lab_guard.sustained_swap(
            sample(clock=4, swap_pages=1368), window, 4096
        ))
        self.assertIsNotNone(lab_guard.sustained_swap(
            sample(clock=7, swap_pages=8000), window, 4096
        ))

    def test_guard_terminates_a_running_child(self):
        class SimulatedHost:
            page_bytes = 4096
            readings = iter((sample(), sample(temperature_c=85)))

            def sample(self):
                return next(self.readings)

        events = []
        with tempfile.TemporaryFile() as lock:
            start = time.monotonic()
            status = lab_guard.execute(
                SimulatedHost(), lambda event, **_: events.append(event),
                [sys.executable, "-c", "import time; time.sleep(30)"], lock.fileno(),
            )
        self.assertEqual(status, lab_guard.GUARD_STOP)
        self.assertIn("paused", events)
        self.assertLess(time.monotonic() - start, 5)

    def test_second_entry_cannot_run_while_lock_is_held(self):
        root = lab_guard.ROOT
        path = root / "logs/cpu-work.lock"
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp, path.open("a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = subprocess.run([
                sys.executable, str(root / "scripts/lab_guard.py"), "--log",
                str(Path(tmp) / "log"), "--", "true",
            ], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, lab_guard.GUARD_STOP)
        self.assertIn("exclusive CPU lock", result.stderr)

    def test_recovery_window_restarts_after_bad_sample(self):
        class SimulatedHost:
            page_bytes = 4096
            readings = iter([
                sample(clock=0), sample(clock=10), sample(clock=12, temperature_c=73),
                sample(clock=15), sample(clock=25), sample(clock=30),
            ])

            def sample(self):
                return next(self.readings)

        events = []
        with patch.object(lab_guard.time, "sleep"):
            recovered = lab_guard.wait_for_recovery(
                SimulatedHost(), lambda event, **fields: events.append(fields), 100
            )
        self.assertTrue(recovered)
        self.assertEqual(len(events), 6)


if __name__ == "__main__":
    unittest.main()
