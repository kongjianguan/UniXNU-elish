import hashlib
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

from elish_status_gate import EXPECTED_TREES, LIMITS


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
PYTHON = sys.executable


class Gates(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="test-gates-")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.status = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "ssh": {"win": True, "wsl": True},
            "trees": dict(EXPECTED_TREES),
            "quota_bytes": dict(LIMITS),
            "hil": {"staging": "clean", "lock": "free"},
        }

    def command(self, *argv, code=0, text=None, stdin=None, cwd=ROOT):
        result = subprocess.run(argv, cwd=cwd, input=stdin, capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        if os.environ.get("ELISH_TEST_TRACE") == "1":
            print(f"$ {shlex.join(map(str, argv))}", file=sys.stderr)
            if stdin is not None:
                print(f"stdin: {stdin}", file=sys.stderr)
            print(f"{output}exit={result.returncode}", file=sys.stderr)
        self.assertEqual(result.returncode, code, output)
        if text is not None:
            self.assertIn(text, output)
        return output

    def write_json(self, name, value):
        path = self.path / name
        path.write_text(json.dumps(value))
        if os.environ.get("ELISH_TEST_TRACE") == "1":
            print(f"{path.name}: {json.dumps(value, ensure_ascii=False)}", file=sys.stderr)
        return path

    def gate(self, *flags, code=0, text=None):
        path = self.write_json("status.json", self.status)
        self.command(SCRIPTS / "elish-status.sh", "--gate", "--from-json", path, *flags, code=code, text=text)

    def test_status_accepts_exact_quota_limits(self):
        self.gate("--require-clean-hil", text="ELISH_GATE PASS")

    def test_status_rejects_each_drift(self):
        for field in EXPECTED_TREES:
            with self.subTest(field=field):
                self.status["trees"] = dict(EXPECTED_TREES, **{field: "changed"})
                self.gate(code=1, text=f"DRIFT {field}")

    def test_status_rejects_over_quota_by_one_byte(self):
        for quota in LIMITS:
            with self.subTest(quota=quota):
                self.status["quota_bytes"] = dict(LIMITS, **{quota: LIMITS[quota] + 1})
                self.gate(code=1, text=f"OVER {quota}")

    def test_status_hil_cleanliness_is_optional(self):
        for field, value in (("staging", "DIRTY(1img)"), ("lock", "BUSY")):
            with self.subTest(field=field):
                self.status["hil"] = dict(staging="clean", lock="free") | {field: value}
                self.gate(text="ELISH_GATE PASS")
                self.gate("--require-clean-hil", "--allow-offline", code=1, text=f"HIL {field} {value}")

    def test_status_unreachable_and_partial_probe(self):
        for ssh in ({"win": False, "wsl": False}, {"win": True, "wsl": False}):
            with self.subTest(ssh=ssh):
                self.status["ssh"] = ssh
                self.gate(code=2, text="Windows/WSL probe unreachable")
                self.gate("--allow-offline", text="PASS (offline allowed)")
        self.status["quota_bytes"]["mac"] = LIMITS["mac"] + 1
        self.gate("--allow-offline", code=1, text="OVER mac")

    def test_status_unavailable_values_fail_closed(self):
        self.status["hil"]["lock"] = "unknown"
        self.gate("--require-clean-hil", code=2, text="HIL lock unavailable")
        self.status["quota_bytes"]["vhdx"] = 0
        self.gate("--allow-offline", code=2, text="quota unavailable: vhdx")
        bad = self.path / "bad.json"
        bad.write_text("[]")
        self.command(SCRIPTS / "elish-status.sh", "--gate", "--from-json", bad, code=2, text="invalid status")

    def test_status_offline_cannot_authorize_hil(self):
        self.status["ssh"] = {"win": False, "wsl": False}
        for hil in ({"staging": "DIRTY(3img)", "lock": "free"}, {"staging": "clean", "lock": "BUSY"}):
            with self.subTest(hil=hil):
                self.status["hil"] = hil
                self.gate("--require-clean-hil", "--allow-offline", code=2, text="Windows probe unreachable")

    def test_hooks_resolve_current_worktree_from_subdirectories(self):
        agy = json.loads((ROOT / ".agents/hooks.json").read_text())
        codex = json.loads((ROOT / ".codex/hooks.json").read_text())
        hook_state = self.path / "hook-state"
        hook_state.mkdir()
        cache = hook_state / "codex-offline-test.json"
        cache.write_text(json.dumps({"last_probe_ts": time.time()}))
        agy_command = agy["elish-state-probe"]["PreInvocation"][0]["command"]
        codex_command = codex["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
        for command, payload in (
            (agy_command, {"hookEventName": "PreInvocation", "invocationNum": 2}),
            (codex_command, {"hook_event_name": "PostToolUse", "session_id": "offline-test"}),
        ):
            for cwd in (ROOT, ROOT / "docs/cookbook", ROOT / ".agents/skills/ipados-use"):
                with self.subTest(command=command, cwd=cwd):
                    output = self.command(
                        "env", f"ELISH_HOOK_STATE_DIR={hook_state}", "bash", "-c", command,
                        stdin=json.dumps(payload), cwd=cwd,
                    )
                    self.assertEqual(json.loads(output), {})

    def test_d_writes_rejected_before_ssh(self):
        commands = (
            r"'x' | Out-File D:\x",
            r"Set-Content 'd:/x' x",
            r"Add-Content d:x x",
            r"New-Item D:\x",
            r"Copy-Item C:\x D:\x",
            r"Move-Item D:\x C:\x",
            r"Remove-Item -LiteralPath Microsoft.PowerShell.Core\FileSystem::d:\x",
            r"'x' 2>> d:\x",
            r"'x' > D:\x",
            r"'x' | Tee-Object -FilePath d:\x",
            r"[IO.File]::WriteAllBytes('D:\x', $bytes)",
            r"[System.IO.StreamWriter]::new('d:\x')",
            r"Set-Cont`ent ('D'+':\x') x",
            r"ri \\localhost\d$\x",
        )
        for command in commands:
            with self.subTest(command=command):
                self.command(SCRIPTS / "elish-ssh.sh", "win-ps", command, code=1, text="only allows static")
        self.command(SCRIPTS / "elish-ssh.sh", "win-ps", stdin=commands[0], code=1, text="only allows static")

    def test_powershell_review_bypass_cases(self):
        for command in (
            r"New-Object System.IO.StreamWriter 'D:\x'",
            r"Set-Content -LiteralPath ('D'+[char]58+'\x') x",
            r'& ([string]::Join("",[char[]](78,101,119,45,73,116,101,109))) D:\x',
            r"""Add-Type 'class A { static void X() { System.IO.File.WriteAllText("D:\\x","x"); } }'""",
            r"Get-Content -LiteralPath '\\?\Volume{0a9950c1-ffe2-4198-853f-897280735c49}\x'",
        ):
            with self.subTest(command=command):
                self.command(SCRIPTS / "elish-ssh.sh", "win-ps", command, code=1, text="only allows static")

    def test_d_runner_and_read_only_commands_pass_guard(self):
        guard = SCRIPTS / "elish_win_ps_guard.py"
        runner = (
            r"& 'D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1' -Serial 551038f4 "
            r"-ImagePath C:\hil-staging\sample\candidate.img -OutDir C:\hil-runs\sample "
            r"-MaxSeconds 600 -LockPath C:\hil-runs\hil.lock"
        )
        for command in (
            r"Get-ChildItem -LiteralPath d:\devv",
            r"""Get-Content -LiteralPath "C:\a b\log.txt" | Select-String -Pattern 'boot' | Measure-Object""",
            r"Get-Process | Where-Object Name -eq test | Select-Object Name | ConvertTo-Json -Compress",
            r"fastboot.exe devices",
        ):
            self.command(PYTHON, guard, stdin=command, text="read-only")
        self.command(PYTHON, guard, stdin=runner, text="hil-runner")
        for command in (
            runner.replace(r"C:\hil-runs\sample", r"D:\dump"),
            runner.replace("-MaxSeconds 600", "-MaxSeconds 999"),
            "Get-Content -Path 'C:\\Boot.log'; Get-Service",
            'Get-Content -Path "$env:SECRET"',
            "Get-Process | Where-Object { $_.Id -gt 0 }",
            "New-Item C:\\sample",
            "Get-Content -EncodedCommand value",
        ):
            self.command(PYTHON, guard, stdin=command, code=1, text="only allows static")

    def test_win_hil_dry_run(self):
        image = self.path / "local image-debug-hil.img"
        image.write_bytes(b"\x00\xff\x0d\x0a")
        argv = (SCRIPTS / "elish-ssh.sh", "win-hil", "--img", image, "--dry-run", "--run")
        output = self.command(*argv, "test-run", cwd=self.path)
        self.assertIn(hashlib.sha256(image.read_bytes()).hexdigest(), output)
        self.assertIn("--gate --require-clean-hil", output)
        self.assertIn(r"Stage C:\hil-staging\test-run\candidate.img", output)
        self.assertIn(r"D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1", output)
        self.assertIn(r"-OutDir C:\hil-runs\test-run", output)
        self.assertIn(r"-LockPath C:\hil-runs\hil.lock", output)
        self.assertIn(r"When fastboot_back=True remove C:\hil-staging\test-run\*.img", output)
        self.assertIn("-MaxSeconds 300", output)
        self.command(*argv, "test-run", "--max-seconds", "600", text="-MaxSeconds 600")
        for seconds in ("59", "901", "060", "600.5", "-60"):
            with self.subTest(seconds=seconds):
                self.command(*argv, "test-run", "--max-seconds", seconds, code=2)
        for name in ("../escape", "name;write", "COM1", "run/other", ""):
            with self.subTest(name=name):
                self.command(*argv, name, code=2)
        self.command(
            SCRIPTS / "elish-ssh.sh", "win-hil", "--run", "id", "--img", self.path / "r-nodog.img",
            "--dry-run", code=2, text="requires a -debug-hil.img",
        )
        image.unlink()
        self.command(*argv, "test-run", code=2, text="missing or empty image")

    def preflight(self):
        self.files = {
            "candidate": self.path / "candidate-debug-hil.img",
            "baseline": self.path / "baseline.img",
            "recipe": self.path / "release-recipe.toml",
        }
        self.digests = {}
        for role, path in self.files.items():
            content = role.encode()
            path.write_bytes(content)
            self.digests[role] = hashlib.sha256(content).hexdigest()
        self.stage1_md = self.path / "report.md"
        self.stage1_md.write_text(
            "**PASS (0 blocks)**\n"
            f"- Target `candidate-debug-hil.img` SHA-256 `{self.digests['candidate']}`\n"
            f"- Baseline `baseline` SHA-256 `{self.digests['baseline']}`\n"
            f"- Recipe SHA-256 `{self.digests['recipe']}`\n"
        )
        self.stage1_json = self.write_json("report.json", {
            "summary": "PASS (0 blocks)", "verdict": "PASS", "blocks": 0,
            "target": {"image": "candidate-debug-hil.img", "image_sha256": self.digests["candidate"]},
            "baseline": {"image_sha256": self.digests["baseline"]},
            "recipe_sha256": self.digests["recipe"],
            "changed_paths": ["scripts/elish-run-metrics.py"],
            "touch_surface": "debug_tooling",
        })
        self.verdict = {"verdict": "PASS", "blocks": 0, "artifacts": self.digests}
        self.stage2 = self.write_json("verdict.json", self.verdict)

    def stage3(self, *flags, tier="fast", stage1=None, stage2=None, code=0, text="PASS"):
        out = self.path / "stage3.json"
        self.command(
            PYTHON, SCRIPTS / "elish-preflight-stage3.py",
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", stage1 or self.stage1_json,
            "--tier", tier, "--status-json", self.write_json("status.json", self.status),
            "--out", out, *flags, *([] if stage2 is None else ["--stage2-verdict", stage2]),
            code=code, text=text,
        )
        report = json.loads(out.read_text())
        self.assertEqual(report["status"], "PASS" if code == 0 else "FAIL")
        return report

    def test_stage3_fast_and_strict(self):
        self.preflight()
        manifest = self.write_json("fast.json", {
            "changed_paths": ["scripts/elish-run-metrics.py"], "touch_surface": "debug_tooling", "artifacts": self.digests,
        })
        self.assertEqual(self.stage3("--fast-manifest", manifest, stage1=self.stage1_md)["sha256"], self.digests)
        self.assertEqual(self.stage3()["fast_eligibility"]["touch_surface"], "debug_tooling")
        report = self.stage3(tier="strict", stage2=self.stage2)
        self.assertEqual(report["protected_trees"], EXPECTED_TREES)
        self.assertEqual(report["stage2_verdict_sha256"], hashlib.sha256(self.stage2.read_bytes()).hexdigest())

    def test_stage3_checks_every_artifact(self):
        self.preflight()
        for role, artifact in self.files.items():
            with self.subTest(role=role):
                artifact.write_bytes(b"changed")
                self.stage3(code=1, text=f"{role} SHA-256 mismatch")
                artifact.write_bytes(role.encode())
        self.files["candidate"] = self.files["candidate"].rename(self.path / "release-nodog.img")
        self.stage3(code=1, text="fast tier requires")
        self.stage3(tier="strict", stage2=self.stage2)

    def test_stage3_rejects_incomplete_evidence(self):
        self.preflight()
        self.stage3(tier="strict", code=1, text="requires a Stage 2 verdict")
        self.write_json("verdict.json", dict(self.verdict, artifacts={}))
        self.stage3(tier="strict", stage2=self.stage2, code=1, text="must bind")
        swapped = dict(self.digests, candidate=self.digests["baseline"], baseline=self.digests["candidate"])
        self.write_json("verdict.json", dict(self.verdict, artifacts=swapped))
        self.stage3(tier="strict", stage2=self.stage2, code=1, text="must bind")
        self.write_json("verdict.json", dict(self.verdict, verdict="BLOCK", blocks=1))
        self.stage3(tier="strict", stage2=self.stage2, code=1, text="structured PASS")
        self.stage2.write_text("VERDICT: PASS (0 BLOCKs)\n" + " ".join(self.digests.values()))
        self.stage3(tier="strict", stage2=self.stage2, code=1, text="STAGE3_STATUS=FAIL")
        self.stage1_md.write_text("PASS (0 blocks) output/report.md\n")
        self.stage3(stage1=self.stage1_md, code=1, text="must record")
        self.stage1_md.write_text("BLOCK (1 blocks)\n")
        self.stage3(stage1=self.stage1_md, code=1, text="Stage 1 must report")

    def test_stage3_rejects_renamed_nodog(self):
        self.preflight()
        nodog = self.files["candidate"].rename(self.path / "release-nodog.img")
        self.files["candidate"] = nodog.rename(self.path / "x-debug-hil.img")
        self.stage3(stage1=self.stage1_md, code=1, text="requires changed_paths")
        report = json.loads(self.stage1_json.read_text())
        report["target"]["image"] = nodog.name
        self.write_json("report.json", report)
        self.stage3(code=1, text="requires a debug target identity")

    def test_stage3_fast_eligibility_rejects_restricted_domains(self):
        self.preflight()
        for domain in ("Data", "UFS", "PMIC", "power", "PCIe", "milestone", "nodog", "flash", "../boot"):
            with self.subTest(domain=domain):
                manifest = self.write_json("fast.json", {
                    "changed_paths": [f"tools/elish-debug/{domain}/test.py"],
                    "touch_surface": "debug_tooling", "artifacts": self.digests,
                })
                self.stage3("--fast-manifest", manifest, code=1, text="rejects changed path")
        manifest.write_text("{")
        self.stage3("--fast-manifest", manifest, code=1, text="STAGE3_STATUS=FAIL")
        self.write_json("fast.json", {"touch_surface": "debug_tooling", "artifacts": {}})
        self.stage3("--fast-manifest", manifest, code=1, text="fast manifest must bind")

    def test_stage3_rejects_stale_status(self):
        self.preflight()
        self.status["ts"] = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
        self.stage3(code=1, text="status ts is stale")
        self.stage3("--max-status-age-sec", "720")
        self.status["ts"] = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()
        self.stage3(code=1, text="in the future")
        self.status["ts"] = "invalid"
        self.stage3(code=1, text="STAGE3_STATUS=FAIL")
        del self.status["ts"]
        self.stage3(code=1, text="status ts is missing")

    def test_stage3_requires_reachable_and_intact_trees(self):
        self.preflight()
        for field in EXPECTED_TREES:
            with self.subTest(field=field):
                self.status["trees"] = dict(EXPECTED_TREES, **{field: "drift"})
                self.stage3(code=1, text=f"DRIFT {field}")
        self.status["ssh"]["wsl"] = False
        self.stage3(code=1, text="status must be online")

    def dag(self, *flags, code=0, text=None):
        self.command(PYTHON, SCRIPTS / "validate-dag.py", "--root", self.path, *flags, code=code, text=text)

    def fixture_plan(self):
        (self.path / "AGENTS.md").touch()
        node = {
            "id": "NODE-A", "title": "任务", "status": "pending", "deps": [],
            "gate_tier": "strict_dual_gate", "model_tier": "auto/gpt-6.2-sol",
            "resource_locks": ["build:wsl"], "inputs": ["输入"], "outputs": ["产物"],
            "done_means": "记录结果", "evidence": ["AGENTS.md"],
        }
        return {
            "version": 1, "critical_path": ["NODE-A", "NODE-B"],
            "nodes": [node, dict(node, id="NODE-B", deps=["NODE-A"])],
        }

    def test_dag_and_docs_real_repository(self):
        self.command(PYTHON, SCRIPTS / "validate-dag.py", text="Markdown synchronized", cwd=self.path)
        self.command(SCRIPTS / "check-docs.sh", text="DOCS PASS", cwd=self.path)

    def test_dag_has_run45_remediation_before_run44_sampling(self):
        nodes = {node["id"]: node for node in json.loads((ROOT / "NEXT_DAG_PLAN.json").read_text())["nodes"]}
        self.assertEqual(nodes["R45-METRICS-BASELINE"]["status"], "blocked")
        self.assertEqual(nodes["R45-METRICS-WINDOW-FIX"]["status"], "ready")
        self.assertIn("R45-METRICS-WINDOW-FIX", nodes["R44-LIVE-HIL"]["deps"])
        self.assertIn("--start-ms", nodes["R44-LIVE-HIL"]["done_means"])
        self.assertIn("--end-ms", nodes["R44-LIVE-HIL"]["done_means"])

    def test_wsl_pull_archives_validate_before_writing(self):
        archive_path = self.path / "pull.tar.gz"
        dest = self.path / "extract"
        base = "sample dir's name"
        content = b"\x00\xff\x0d\x0a"
        regular = tarfile.TarInfo(f"{base}/data.bin")
        regular.size = len(content)
        for path, kind, link in (
            ("/absolute", tarfile.REGTYPE, ""),
            (r"C:\absolute", tarfile.REGTYPE, ""),
            (f"{base}/../escape", tarfile.REGTYPE, ""),
            (f"{base}/link", tarfile.SYMTYPE, "/outside"),
            (f"{base}/link", tarfile.LNKTYPE, f"{base}/data.bin"),
            (f"{base}/fifo", tarfile.FIFOTYPE, ""),
        ):
            with self.subTest(path=path, kind=kind):
                member = tarfile.TarInfo(path)
                member.type, member.linkname = kind, link
                with tarfile.open(archive_path, "w:gz") as tar:
                    tar.addfile(regular, io.BytesIO(content))
                    tar.addfile(member)
                self.command(PYTHON, SCRIPTS / "elish_wsl_extract.py", archive_path, dest, base, code=1)
                self.assertFalse(dest.exists())
        with tarfile.open(archive_path, "w:gz") as tar:
            tar.addfile(regular, io.BytesIO(content))
        self.command(PYTHON, SCRIPTS / "elish_wsl_extract.py", archive_path, dest, base)
        self.assertEqual((dest / base / "data.bin").read_bytes(), content)

    def test_dag_sync_detects_markdown_drift(self):
        self.write_json("NEXT_DAG_PLAN.json", self.fixture_plan())
        self.dag("--write-markdown", text="DAG PASS (2 nodes")
        self.dag()
        (self.path / "NEXT_DAG_PLAN.md").write_text("# Out of sync\n")
        self.dag(code=1, text="out of sync")

    def test_dag_rejects_cycles_and_invalid_contracts(self):
        cases = (
            ("deps", ["NODE-B"], "cycle"),
            ("deps", ["MISSING"], "unknown dependencies"),
            ("status", "wrong", "invalid status"),
            ("status", "blocked", "requires a blocker"),
            ("gate_tier", "wrong", "invalid gate_tier"),
            ("model_tier", "wrong", "invalid model_tier"),
            ("resource_locks", ["board"], "invalid resource lock"),
            ("inputs", [], "artifact contract"),
            ("outputs", [], "artifact contract"),
            ("done_means", "", "single-line text"),
            ("evidence", ["missing.md"], "missing or unsafe evidence"),
        )
        for field, value, message in cases:
            with self.subTest(field=field, value=value):
                plan = self.fixture_plan()
                plan["nodes"][0][field] = value
                self.write_json("NEXT_DAG_PLAN.json", plan)
                self.dag(code=1, text=message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
