from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[3]
METRICS = runpy.run_path(str(ROOT / "scripts/elish-run-metrics.py"))


def telemetry(*, accepted, retired, boot):
    return "\n".join((
        "[c3-window] event=start name=portrait us=1000000 global_retires=0",
        "[c3-retire-gap] start_us=1000002 end_us=1050003 from=blank to=cpu window=portrait",
        "[c3-window] event=end name=portrait us=1300000 start_us=1000000 retires=2 intervals=1 "
        "on=0 one=0 multi=0 stall=1 long=0 missed=2 max_us=50001 mean_us=50001 "
        "hz=60 global_retires=2 gaps_over_50ms=1",
        f"[c3-retire] retired={retired} direct=1 blank=2 cpu=1 gpu=1",
        f"[c3-boot] probe=100ms start=200ms open=300ms swap=400ms frame=500ms "
        f"retires={boot} on=2 one=0 multi=0 stall=2 long=0 missed=4 max_us=50001 mean_us=35000 hz=60",
        f"[c3-gui] t=4 clients=1 client_status=0 client_pid=10 client_type=1 scale=1 "
        f"validation=5 accepted={accepted} rejected=0 reason=0 transfer=2 copied=1 retired={retired}",
        "[c3-display] prepare calls=1 vsync hz=60 direct 1 gpu 1/0 cpu 1/0",
        "[c3-gpu-fault] t=0 f=0 st=0 x=0 fsr=0 far=0 fsyn=0",
        "[c3-gpu-fault2] vm=0(x,0,0) rs=0/0 flt=0",
    ))


class TelemetryRetireTests(unittest.TestCase):
    def errors(self, **values):
        return METRICS["measure"](Path("telemetry-test"), telemetry(**values))["errors"]

    def test_one_pending_swap_is_valid(self):
        self.assertEqual(self.errors(accepted=5, retired=5, boot=5), [])
        self.assertEqual(self.errors(accepted=6, retired=5, boot=5), [])

    def test_more_than_one_pending_or_backwards_swap_is_rejected(self):
        for accepted in (4, 7):
            with self.subTest(accepted=accepted):
                self.assertIn("[c3-boot] retires disagree with [c3-gui] retired or accepted",
                              self.errors(accepted=accepted, retired=5, boot=5))

    def test_boot_must_match_retired_count(self):
        self.assertIn("[c3-boot] retires disagree with [c3-gui] retired or accepted",
                      self.errors(accepted=5, retired=5, boot=4))


if __name__ == "__main__":
    unittest.main()
