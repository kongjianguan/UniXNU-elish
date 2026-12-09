import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


METRICS = load("metrics", ROOT / "scripts/elish-run-metrics.py")
RUNNER = HERE / "run45_hil_driver.py"
WINDOW = (
    "[c3-window] event=end name=portrait us=1200000 start_us=1000000 retires=2 intervals=1 "
    "on=0 one=0 multi=0 stall=1 long=0 missed=2 max_us=50001 mean_us=50001 "
    "hz=60 global_retires=5 gaps_over_50ms=1"
)
GAP = "[c3-retire-gap] start_us=1000002 end_us=1050003 from=blank to=cpu window=portrait"
RETIREMENT = "[c3-retire] retired=5 direct=1 blank=2 cpu=1 gpu=1"
TRACE = "\n".join((
    "[c3-window] event=start name=portrait us=1000000 global_retires=3",
    GAP,
    WINDOW,
    RETIREMENT,
    "[c3-boot] probe=100ms start=200ms open=300ms swap=400ms frame=500ms "
    "retires=5 on=2 one=0 multi=0 stall=2 long=0 missed=4 max_us=50001 mean_us=35000 hz=60",
    "[c3-gui] t=4 clients=1 client_status=0 client_pid=10 client_type=1 scale=1 "
    "validation=5 accepted=5 rejected=0 reason=0 transfer=2 copied=1 retired=5",
    "[c3-display] prepare calls=1 vsync hz=60 direct 1 gpu 1/0 cpu 1/0",
    "[c3-gpu-fault] f=0",
    "[c3-gpu-fault2] flt=0",
))


class RetirementTests(unittest.TestCase):
    def measure(self, trace):
        return METRICS.measure(Path("retirement-test"), trace)

    def test_blank_cpu_and_gpu_retire_with_independent_flip_count(self):
        result = self.measure(TRACE)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["scanout"]["direct_flips"], 1)
        self.assertEqual(result["retirement_paths"], {"retired": 5, "direct": 1, "blank": 2, "cpu": 1, "gpu": 1})
        gap = result["windows"][0]["retirement_gaps"][0]
        self.assertEqual((gap["duration_us"], gap["offset_us"], gap["from"], gap["to"]), (50001, 2, "blank", "cpu"))

    def test_wrong_or_missing_classification_fails(self):
        for classification in (RETIREMENT.replace("blank=2", "blank=1"), ""):
            with self.subTest(classification=classification):
                self.assertTrue(self.measure(TRACE.replace(RETIREMENT, classification))["errors"])

    def test_exactly_50_ms_has_no_trace(self):
        trace = TRACE.replace("50001", "50000").replace(GAP.replace("50001", "50000"), "")
        trace = trace.replace("gaps_over_50ms=1", "gaps_over_50ms=0")
        self.assertEqual(self.measure(trace)["errors"], [])

    def test_short_missing_and_misattributed_trace_are_rejected(self):
        for record in ("", GAP.replace("1050003", "1050002"), GAP.replace("window=portrait", "window=-")):
            with self.subTest(record=record):
                self.assertTrue(self.measure(TRACE.replace(GAP, record))["errors"])


class DriverConfirmationTests(unittest.TestCase):
    def confirm(self, line, seconds):
        code = (
            "import runpy, sys, time\n"
            "driver = runpy.run_path(sys.argv[1])\n"
            "driver['confirm_page_step']('page', time.monotonic() + float(sys.argv[2]))\n"
        )
        return subprocess.run([sys.executable, "-B", "-c", code, str(RUNNER), str(seconds)],
                              input=line, text=True, capture_output=True, check=False)

    def test_only_explicit_confirmation_is_accepted(self):
        self.assertEqual(self.confirm("yes\n", 3).returncode, 0)
        self.assertIn("Target page confirmation declined", self.confirm("\n", 3).stderr)

    def test_preexisting_input_cannot_extend_deadline(self):
        self.assertIn("Target page confirmation timed out", self.confirm("yes\n", 0).stderr)


if __name__ == "__main__":
    unittest.main()
