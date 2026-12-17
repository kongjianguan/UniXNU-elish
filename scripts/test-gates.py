from argparse import Namespace
import hashlib
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

from elish_status_gate import EXPECTED_TREES, LIMITS, evaluate


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
PYTHON = sys.executable
SANDBOX = ROOT / ".local/dag-regression"


def setUpModule():
    SANDBOX.mkdir(parents=True, exist_ok=True)
    if os.environ.get('WSL_DISTRO_NAME'):
        os.environ.setdefault('PROJECT_DOC_LIBRARY_SCRIPTS', str(ROOT / '.local/wsl-tools/docs'))
    os.environ["TMPDIR"] = str(SANDBOX)
    os.environ["DEVELOPER_DIR"] = "/Library/Developer/CommandLineTools"


class Gates(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="test-gates-", dir=SANDBOX)
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.status = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "ssh": {"win": True, "wsl": True},
            "trees": dict(EXPECTED_TREES),
            "quota_bytes": dict(LIMITS),
            "hil": {
                "staging": "clean", "lock": "free", "staging_lock": "free",
                "device_lock": "free", "foreign_images": 0,
            },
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
        self.command(SCRIPTS / "elish-status.sh", "--gate", *flags, "--from-json", path, code=code, text=text)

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
                self.status["hil"] = {
                    "staging": "clean", "lock": "free", "staging_lock": "free",
                    "device_lock": "free", "foreign_images": 0,
                } | {field: value}
                self.gate(text="ELISH_GATE PASS")
                expected = "HIL lock=BUSY" if field == "lock" else f"HIL staging {value}"
                self.gate("--require-clean-hil", "--allow-offline", code=1, text=expected)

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

    def test_status_hil_consistency_on_normal_cli_path(self):
        cases = (
            ({"staging": "unknown"}, 2, "HIL staging unavailable"),
            ({"staging": "unreported"}, 2, "HIL staging unavailable"),
            ({"staging": None}, 2, "HIL staging unavailable"),
            ({"lock": None}, 2, "HIL lock unavailable"),
            ({"staging_lock": None}, 2, "HIL staging_lock unavailable"),
            ({"device_lock": None}, 2, "HIL device_lock unavailable"),
            ({"foreign_images": True}, 2, "HIL foreign_images unavailable"),
            ({"foreign_images": -1}, 2, "HIL foreign_images unavailable"),
            ({"staging": "clean", "staging_lock": "BUSY"}, 1, "contradicts held locks"),
            ({"owner_run": "test-run"}, 1, "contradicts run ownership"),
            ({"owner_attempt": "attempt"}, 1, "contradicts run ownership"),
            ({"owner_present": True}, 1, "contradicts run ownership"),
            ({"lock": "free", "device_lock": "BUSY"}, 1, "contradicts held sub-locks"),
            ({"lock": "BUSY"}, 1, "contradicts free sub-locks"),
            ({"staging": "DIRTY(owner)", "foreign_images": 1}, 1, "inconsistent with staging"),
        )
        for changes, code, message in cases:
            with self.subTest(changes=changes):
                self.status["hil"] = dict(self.status["hil"], **changes)
                self.gate("--require-clean-hil", code=code, text=message)
                self.status["hil"] = {
                    "staging": "clean", "lock": "free", "staging_lock": "free",
                    "device_lock": "free", "foreign_images": 0,
                }
        for field in ("staging", "lock", "staging_lock", "device_lock", "foreign_images"):
            with self.subTest(missing=field):
                self.status["hil"].pop(field)
                self.gate("--require-clean-hil", code=2, text=f"HIL {field} unavailable")
                self.status["hil"] = {
                    "staging": "clean", "lock": "free", "staging_lock": "free",
                    "device_lock": "free", "foreign_images": 0,
                }

    def test_status_hil_consistency_on_recovery_evaluator(self):
        owner = {
            "staging": "DIRTY(owner)", "lock": "free", "staging_lock": "free",
            "device_lock": "free", "owner_run": "test-run", "foreign_images": 0,
        }
        cases = (
            ({}, 0, "PASS"),
            ({"staging": "DIRTY(1img)"}, 0, "PASS"),
            ({"staging": "clean"}, 1, "contradicts run ownership"),
            ({"staging": "clean", "owner_run": None, "owner_attempt": "attempt"}, 1, "contradicts run ownership"),
            ({"staging": "clean", "owner_run": None, "owner_phase": "transfer"}, 1, "contradicts run ownership"),
            ({"staging": "clean", "owner_run": None, "owner_state": "transfer"}, 1, "contradicts run ownership"),
            ({"staging": "clean", "owner_run": None, "owner_present": True}, 1, "contradicts run ownership"),
            ({"staging": "DIRTY(2img)"}, 1, "inconsistent with staging"),
            ({"staging": "DIRTY(1img)", "foreign_images": 2}, 1, "inconsistent with staging"),
            ({"foreign_images": True}, 2, "HIL foreign_images unavailable"),
            ({"foreign_images": False}, 2, "HIL foreign_images unavailable"),
            ({"foreign_images": -1}, 2, "HIL foreign_images unavailable"),
            ({"lock": "unknown"}, 2, "HIL lock unavailable"),
            ({"staging_lock": "unknown"}, 2, "HIL staging_lock unavailable"),
            ({"device_lock": "unknown"}, 2, "HIL device_lock unavailable"),
            ({"device_lock": False}, 2, "HIL device_lock unavailable"),
        )
        for changes, expected_code, expected_message in cases:
            with self.subTest(changes=changes):
                self.status["hil"] = owner | changes
                code, messages = evaluate(self.status, require_clean_hil=True, recover_hil_run="test-run")
                self.assertEqual(code, expected_code)
                self.assertTrue(any(expected_message in message for message in messages), messages)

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
        self.command(SCRIPTS / "elish-ssh.sh", "win-ps", runner, code=1, text="HIL runs require win-hil")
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
        argv = ("env", "-u", "WSL_DISTRO_NAME", SCRIPTS / "elish-ssh.sh", "win-hil", "--img", image.name, "--dry-run", "--run", "test.run")
        output = self.command(*argv, cwd=self.path)
        self.assertEqual(self.command(*argv, cwd=self.path), output)
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        self.assertIn(f"DRY RUN SHA-256 {digest}", output)
        self.assertIn("--gate --require-clean-hil", output)
        self.assertIn("--recover-hil-run test.run", output)
        transfer = next(line for line in output.splitlines() if line.startswith("scp "))
        self.assertEqual(
            shlex.split(transfer),
            ["scp", "-s", "-B", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
             "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3", "--",
             str(image.resolve()), f"{os.environ.get('ELISH_WIN_HOST', 'Laptop-Misaka')}:/C:/hil-staging/test.run/ATTEMPT_ID/upload.part"],
        )
        self.assertIn(f"elish_win_hil.ps1 -Run test.run -AttemptId ATTEMPT_ID -ExpectedSha256 {digest} -MaxSeconds 900", output)
        self.assertIn(r"D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1", output)
        self.assertIn(r"-OutDir C:\hil-runs\test.run\ATTEMPT_ID", output)
        self.assertIn(r"-LockPath C:\hil-runs\hil.lock", output)
        self.assertIn("Send RUN after SCP succeeds, or ABORT if transfer fails", output)
        self.command(*argv, "--max-seconds", "600", cwd=self.path, text="-MaxSeconds 600")

    @unittest.skipUnless(os.environ.get('WSL_DISTRO_NAME') == 'Ubuntu', 'requires Windows interop')
    def test_local_win_hil_dry_run(self):
        image = self.path / 'local image-debug-hil.img'
        image.write_bytes(b'\x00\xff\x0d\x0a')
        argv = ('env', '-u', 'ELISH_WIN_HOST', SCRIPTS / 'elish-ssh.sh', 'win-hil', '--img', image,
                '--dry-run', '--run', 'test.run')
        output = self.command(*argv)
        self.assertIn('--gate --require-clean-hil\n', output)
        self.assertIn('windows_hil.py', output)
        self.assertNotIn('scp ', output)
        self.assertNotIn('--recover-hil-run', output)
        self.command(*argv, '--max-seconds', '600', code=2, text='requires R45 900')

    def test_win_hil_rejects_invalid_input(self):
        image = self.path / "local-debug-hil.img"
        image.write_bytes(b"\x00")
        argv = (SCRIPTS / "elish-ssh.sh", "win-hil", "--dry-run", "--img", image, "--run")
        for seconds in ("59", "901", "060", "600.5", "-60", ""):
            with self.subTest(seconds=seconds):
                self.command(*argv, "test-run", "--max-seconds", seconds, code=2)
        for name in (".", "..", "run.", "../escape", "name;write", "COM1", "nul.log",
                     "HIL.LOCK", "hil-staging.lock", "hil.owner.json", "run/other", ""):
            with self.subTest(name=name):
                self.command(*argv, name, code=2)
        self.command(SCRIPTS / "elish-ssh.sh", "win-hil", "--dry-run", "--run", "id", code=2)
        self.command(
            SCRIPTS / "elish-ssh.sh", "win-hil", "--run", "id", "--img", self.path / "r-nodog.img",
            "--dry-run", code=2, text="requires a -debug-hil.img",
        )
        image.unlink()
        self.command(*argv, "test-run", code=2, text="missing or empty image")

    def test_win_hil_cleanup_contract(self):
        shell = (SCRIPTS / "elish-ssh.sh").read_text()
        powershell = (SCRIPTS / "elish_win_hil.ps1").read_text()
        self.assertNotIn("OpenStandardInput", powershell)
        control = shell[shell.index("run_win_hil()"):shell.index("transfer_command()")]
        self.assertEqual(control.count('ssh -T "${hil_opts[@]}"'), 1)
        self.assertIn('pwsh -NoProfile -NonInteractive -EncodedCommand $bootstrap', control)
        self.assertIn("trap close_hil_control EXIT", control)
        self.assertIn("printf 'ABORT\\n' >&3", control)
        self.assertLess(control.index('control_ready=1'), control.index('"${upload[@]}" </dev/null'))
        self.assertLess(control.index('wait "$upload_pid" || result=$?'), control.index("printf 'RUN\\n' >&3"))
        self.assertIn("[IO.FileOptions]::DeleteOnClose", powershell)
        self.assertNotIn("Remove-Item -LiteralPath $stagingLock", powershell)
        self.assertLess(powershell.index("$reservation = [IO.FileStream]::new"), powershell.index('HIL_READY $Run'))
        self.assertLess(powershell.index('Assert-FastbootReturn $runnerResult.ExitCode'), powershell.index("$reservation.Dispose()"))
        self.assertIn("$control = [Console]::ReadLine()", powershell)
        self.assertIn("mode, OpenReparsePoint | BackupSemantics", powershell)
        self.assertIn("CreateFile(path, access, share", powershell)
        self.assertIn("GetFileInformationByHandle(handle, out info)", powershell)
        self.assertIn("info.NumberOfLinks != 1", powershell)
        self.assertIn("VolumeSerialNumber, FileIndexHigh, FileIndexLow", powershell)
        self.assertIn("SetFileInformationByHandle(handle, FileDispositionInfo", powershell)
        self.assertIn("info.Identity != identity", powershell)
        self.assertIn("Get-HilSha256 $readHold", powershell)
        self.assertLess(powershell.index("Get-HilSha256 $readHold"), powershell.index("Invoke-HilWatchdog $watchdog"))
        self.assertLess(powershell.index("Assert-FastbootReturn $runnerResult.ExitCode"), powershell.index("$readHold.Dispose()"))
        self.assertIn("OpenReparsePoint | BackupSemantics", powershell)
        self.assertIn("FileAttributes.ReparsePoint | FileAttributes.Directory", powershell)
        for directory in ("$stagingRoot", "$runsRoot", "$stageRun", "$outputRun"):
            self.assertIn(f"OpenDirectory([IO.Directory]::CreateDirectory({directory}).FullName)", powershell)
        for directory in ("$staging", "$outDir"):
            self.assertIn(f"CreateNewDirectory({directory})", powershell)
        self.assertIn("uuid.uuid4().hex", control)
        self.assertIn("$writeHandle = [ElishHilPath]::CreateNewFile($stageImg)", powershell)
        self.assertIn("$readHold = [ElishHilPath]::OpenReadHold($stageImg)", powershell)
        creation = powershell[powershell.index("$stageHandle = [ElishHilPath]::CreateNewDirectory($staging)"):]
        self.assertLess(creation.index("Write-HilOwner 'transfer'"), creation.index("HIL_READY"))
        candidate = creation[creation.index("$writeHandle = [ElishHilPath]::CreateNewFile($stageImg)"):]
        self.assertLess(candidate.index("Write-HilOwner 'transfer'"), candidate.index("$uploadStream.CopyTo"))
        cleanup = candidate[candidate.index("Remove-HilAttempt $staging $stageHandle $directoryIdentity $imageIdentity $uploadIdentity"):]
        self.assertLess(cleanup.index("Remove-HilAttempt"), cleanup.index("Remove-HilFile $ownerPath"))
        attempt_cleanup = powershell[powershell.index("function Remove-HilAttempt"):powershell.index("function Test-ActiveDeviceProcess")]
        self.assertLess(attempt_cleanup.index("AssertIdentity($Handle, $DirectoryIdentity)"), attempt_cleanup.index("-UnboundAttemptFile"))
        self.assertEqual(attempt_cleanup.count("-UnboundAttemptFile"), 2)

    def test_win_hil_metadata_provenance(self):
        powershell = (SCRIPTS / "elish_win_hil.ps1").read_text()
        metadata_check = powershell[powershell.index("function Assert-FastbootReturn"):powershell.index("function Remove-HilFile")]
        self.assertIn("if ($RunnerExit -ne 0)", metadata_check)
        self.assertLess(metadata_check.index("if ($RunnerExit -ne 0)"), metadata_check.index("OpenRead($metadata)"))
        self.assertEqual(metadata_check.count("OpenRead($metadata)"), 1)
        self.assertIn("Inspect($stream.SafeFileHandle).LastWriteTimeUtc", metadata_check)
        self.assertIn("$written -lt $RunStartUtc -or $written -gt $RunEndUtc", metadata_check)
        self.assertIn("Read-HilText $stream", metadata_check)
        self.assertIn("Read-HilSummary $RunnerSummary -FromRunner", metadata_check)
        self.assertIn("$reported[$key] -cne $recorded[$key]", metadata_check)
        self.assertIn("Assert-FastbootDevice", metadata_check)
        self.assertIn("$devices = & $fastboot devices", powershell)
        self.assertIn("Get-FileHash -LiteralPath $watchdog -Algorithm SHA256", powershell)
        self.assertIn("Read-HilSummary($Lines, [switch]$FromRunner)", powershell)
        launcher = powershell[powershell.index("function Invoke-HilWatchdog"):powershell.index("function Assert-HilDeviceLockReleased")]
        self.assertIn("Join-Path $PSHOME 'pwsh.exe'", launcher)
        self.assertIn(".StandardOutput.ReadToEndAsync()", launcher)
        self.assertIn(".StandardError.ReadToEndAsync()", launcher)
        self.assertIn("WaitAsync($deadline.Token)", launcher)
        self.assertIn("ExitCode = $runnerProcess.ExitCode", launcher)
        self.assertNotIn("BeginOutputReadLine", launcher)
        self.assertNotIn("BeginErrorReadLine", launcher)
        owner_writer = powershell[powershell.index("function Write-HilOwner"):powershell.index("function Get-HilOwnerIdentity")]
        self.assertIn("[IO.File]::Replace($temporary, $ownerPath, [NullString]::Value)", owner_writer)
        self.assertIn("$metadata = Join-Path $outDir 'run-meta.txt'", powershell)
        runner = powershell[powershell.index("Write-HilOwner 'runner'"):]
        self.assertLess(runner.index("$keepCandidate = $true"), runner.index("Invoke-HilWatchdog $watchdog"))
        self.assertLess(runner.index("$runStartUtc = [DateTime]::UtcNow"), runner.index("Invoke-HilWatchdog $watchdog"))
        self.assertLess(runner.index("Assert-FastbootReturn $runnerResult.ExitCode"), runner.index("$keepCandidate = $false"))
        self.assertIn("if (-not $keepCandidate -and", runner)
        self.assertIn("Get-ChildItem -LiteralPath $outDir -Force", powershell)

    def test_win_hil_summary_and_device_lock_contract(self):
        powershell = (SCRIPTS / "elish_win_hil.ps1").read_text()
        summary = powershell[powershell.index("function Read-HilSummary"):powershell.index("function Assert-FastbootReturn")]
        self.assertIn(r"\[hil-lock\]", summary)
        self.assertLess(summary.index("break"), summary.index("$summary.ContainsKey($Matches[1])"))
        self.assertIn("$summary.Count -ne $fields.Count", summary)
        returned = powershell[powershell.index("function Assert-FastbootReturn"):powershell.index("function Open-OwnedFileForDelete")]
        self.assertLess(returned.index("if ($RunnerExit -ne 0)"), returned.index("Assert-HilDeviceLockReleased"))
        lock = powershell[powershell.index("function Assert-HilDeviceLockReleased"):powershell.index("function Read-HilSummary")]
        self.assertIn("[IO.File]::GetAttributes($bootLock)", lock)
        self.assertIn("catch [IO.FileNotFoundException]", lock)
        self.assertIn("device lock remains", lock)
        runner = powershell[powershell.index("Write-HilOwner 'runner'"):]
        self.assertLess(runner.index("Write-HilOwner 'preserved_unverified'"), runner.index("if (-not $keepCandidate -and"))

    def test_win_hil_recovery_gate_and_owner(self):
        powershell = (SCRIPTS / "elish_win_hil.ps1").read_text()
        status_script = (SCRIPTS / "elish-status.sh").read_text()
        self.assertIn("hil-staging.lock' -ErrorAction Stop", status_script)
        self.assertIn("HIL_STAGING_LOCK=$stagingLock", status_script)
        self.assertIn("HIL_DEVICE_LOCK=$deviceLock", status_script)
        self.assertIn("$prior.run -ine $Run", powershell)
        self.assertIn("Remove-HilAttempt $priorDirectory $priorHandle $prior.directory_identity", powershell)
        self.assertIn("preserved_unverified", powershell)
        recovery = powershell[powershell.index("function Test-ActiveDeviceProcess"):powershell.index("$stagingRootHandle =")]
        self.assertIn("Get-CimInstance Win32_Process", recovery)
        self.assertIn("$process.StartTime.ToUniversalTime()", recovery)
        self.assertIn("run_win_hil\\.ps1", recovery)
        self.assertLess(recovery.index("Test-ActiveDeviceProcess $lockPid"), recovery.index("Assert-FastbootDevice"))
        self.assertLess(recovery.index("Assert-FastbootDevice"), recovery.index("::Delete($lockStream.SafeFileHandle"))
        self.assertIn("$procInfo.CreationDate.ToUniversalTime()", status_script)
        self.assertIn("$startUtc - $lockStart", status_script)
        self.assertIn("$procInfo.CommandLine -match '(?i)run_win_hil", status_script)
        self.status["hil"] = {
            "staging": "DIRTY(1img)", "lock": "free", "owner_run": "test-run",
            "staging_lock": "free", "device_lock": "free", "foreign_images": 0,
        }
        self.assertEqual(evaluate(self.status, require_clean_hil=True)[0], 1)
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="other")[0], 1)
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="TEST-RUN")[0], 0)
        self.status["hil"].update(lock="BUSY", device_lock="BUSY")
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="test-run")[0], 1)
        self.status["hil"]["device_lock"] = "stale"
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="test-run")[0], 0)
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="other")[0], 1)
        self.status["hil"]["staging_lock"] = "BUSY"
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="test-run")[0], 1)
        self.status["hil"].update(staging_lock="free", foreign_images=1)
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="test-run")[0], 1)
        self.status["hil"]["lock"] = "unknown"
        self.assertEqual(evaluate(self.status, require_clean_hil=True, recover_hil_run="test-run")[0], 2)

    def _init_mini_repo(self, name="mini-repo", *, changed_rel="scripts/elish-run-metrics.py",
                        initial_content="VAL = 10\n", updated_content="VAL = 20\n"):
        repo = self.path / name
        repo.mkdir(exist_ok=True)
        git_env = {**os.environ, "DEVELOPER_DIR": "/Library/Developer/CommandLineTools"}

        def run_git(*argv):
            proc = subprocess.run(
                ["git", *argv], cwd=repo, env=git_env,
                capture_output=True, text=True, check=True,
            )
            return proc.stdout.strip()

        run_git("init")
        run_git("config", "user.email", "test@example.com")
        run_git("config", "user.name", "Test")

        scripts_dir = repo / "scripts"
        scripts_dir.mkdir()
        (scripts_dir / "check-docs.sh").write_text("#!/usr/bin/env bash\nexit 0\n")
        (scripts_dir / "check-docs.sh").chmod(0o755)
        (scripts_dir / "validate-dag.py").write_text("import sys\nsys.exit(0)\n")
        (scripts_dir / "test-gates.py").write_text("import sys\nsys.exit(0)\n")

        target = repo / changed_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(initial_content)
        run_git("add", ".")
        run_git("commit", "-m", "init")
        base_sha = run_git("rev-parse", "HEAD")

        target.write_text(updated_content)
        run_git("add", changed_rel)
        run_git("commit", "-m", "update")
        head_sha = run_git("rev-parse", "HEAD")
        return repo, base_sha, head_sha

    def _write_recipe(self, name="release-recipe.toml", *, extra_input="", patches=None):
        patch_list = patches if patches is not None else ["sample-debug.patch"]
        patch_toml = json.dumps(patch_list)
        patch_sha = hashlib.sha256(b"sample patch\n").hexdigest()
        lines = [
            "schema_version = 1",
            "",
            "[safety]",
            "boot_args_max = 1000",
            f'core_diff_sha256 = "{hashlib.sha256(b"core").hexdigest()}"',
            f'darwinboot_transport_sha256 = "{hashlib.sha256(b"boot").hexdigest()}"',
            "",
            "[safety.android]",
            '"boot magic" = "ANDROID!"',
            "",
            "[payload]",
            'files = ["unixnu.toml", "Payloads/kernel.macho"]',
            "esp_bytes = 197132288",
            "",
            "[component.kernel]",
            f"patches = {patch_toml}",
            "scripts = []",
            "",
            '[boot_args.variant."-debug-hil.img"]',
            'elish-debug = "elish-debug=1"',
            "",
            '[boot_args.variant."-nodog.img"]',
            'elish-gui-probe-seconds = "elish-gui-probe-seconds=0"',
            'elish-usb-log = "elish-usb-log=0"',
            'elish-debug = "elish-debug=1"',
            "",
            "[boot_args.forbidden]",
            '-v = "Disallowed verbose release option"',
            "",
            '[input."sample-debug.patch"]',
            'path = "patches/sample-debug.patch"',
            f'sha256 = "{patch_sha}"',
        ]
        if extra_input:
            lines.extend(["", extra_input])
        path = self.path / name
        path.write_text("\n".join(lines) + "\n")
        return path

    def preflight(self):
        recipe_path = self._write_recipe()
        self.patch_dir = self.path / "patches"
        self.patch_dir.mkdir(exist_ok=True)
        (self.patch_dir / "sample-debug.patch").write_bytes(b"sample patch\n")
        self.mini_repo, self.diff_base, self.git_head = self._init_mini_repo()
        self.files = {
            "candidate": self.path / "candidate-debug-hil.img",
            "baseline": self.path / "baseline.img",
            "recipe": recipe_path,
        }
        self.digests = {}
        for role, path in self.files.items():
            if role != "recipe":
                path.write_bytes(role.encode())
            self.digests[role] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.stage1_md = self.path / "report.md"
        self.stage1_md.write_text(
            "**PASS (0 blocks)**\n"
            f"- Target `candidate-debug-hil.img` SHA-256 `{self.digests['candidate']}`\n"
            f"- Baseline `baseline` SHA-256 `{self.digests['baseline']}`\n"
            f"- Recipe SHA-256 `{self.digests['recipe']}`\n"
        )
        self.stage1_json = self.write_json("report.json", {
            "summary": "PASS (0 blocks)", "verdict": "PASS", "blocks": 0,
            "target": {
                "image": "candidate-debug-hil.img",
                "image_sha256": self.digests["candidate"],
                "boot_configuration": {
                    "boot": {"default": "xnu", "timeout": 0},
                    "entry": [{"id": "xnu", "type": "xnu", "args": "elish-gui-probe-seconds=600 elish-usb-log=1 elish-debug=1"}],
                },
                "binary_markers": {"adrenoprobed": {"elish-debug=1": True}},
            },
            "baseline": {"image_sha256": self.digests["baseline"]},
            "recipe_sha256": self.digests["recipe"],
            "changed_paths": ["scripts/elish-run-metrics.py"],
            "touch_surface": "debug_tooling",
        })
        self.provenance = self.write_json("build-receipt.json", {
            "image_sha256": self.digests["candidate"],
            "recipe_sha256": self.digests["recipe"],
            "components": {
                "kernel": {
                    "patches": [{
                        "id": "sample-debug.patch",
                        "sha256": hashlib.sha256(b"sample patch\n").hexdigest(),
                    }],
                    "scripts": [],
                },
            },
        })
        self.verdict = {"verdict": "PASS", "blocks": 0, "artifacts": self.digests}
        self.stage2 = self.write_json("verdict.json", self.verdict)
        self.stage2_md = self.path / "stage2-verdict.md"
        self.stage2_md.write_text(
            "# Stage 2 Verdict\n\n"
            "```json\n"
            + json.dumps(self.verdict, indent=2)
            + "\n```\n\n"
            "VERDICT: PASS (0 BLOCKs)\n"
        )

    def stage3(self, *flags, tier="tier_1", stage1=None, stage2=None, code=0, text="PASS",
               use_default_diff_base=True, use_default_patch_dir=True, use_default_provenance=True):
        out = self.path / "stage3.json"
        extra = list(flags)
        if "--repo-root" not in extra:
            extra.extend(["--repo-root", str(self.mini_repo)])
        if use_default_patch_dir and "--patch-dir" not in extra and "--patch-root" not in extra:
            extra.extend(["--patch-dir", str(self.patch_dir)])
        if tier == "tier_2" and use_default_provenance and "--provenance" not in extra:
            extra.extend(["--provenance", str(self.provenance)])
        if (
            tier == "tier_1"
            and use_default_diff_base
            and "--diff-base" not in extra
        ):
            extra.extend(["--diff-base", self.diff_base])
        self.command(
            PYTHON, SCRIPTS / "elish-preflight-stage3.py",
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", stage1 or self.stage1_json,
            "--tier", tier, "--status-json", self.write_json("status.json", self.status),
            "--out", out, *extra, *([] if stage2 is None else ["--stage2-verdict", stage2]),
            code=code, text=text,
        )
        report = json.loads(out.read_text())
        self.assertEqual(report["status"], "PASS" if code == 0 else "FAIL")
        return report

    def test_stage3_fast_and_strict(self):
        self.preflight()
        manifest = self.write_json("fast.json", {
            "changed_paths": ["scripts/elish-run-metrics.py"],
            "touch_surface": "debug_tooling",
            "git_head": self.git_head,
            "artifacts": self.digests,
        })
        self.assertEqual(self.stage3("--fast-manifest", manifest)["sha256"], self.digests)
        self.assertEqual(self.stage3()["tier1_eligibility"]["touch_surface"], "debug_tooling")
        report = self.stage3(tier="tier_2", stage2=self.stage2)
        self.assertEqual(report["protected_trees"], EXPECTED_TREES)
        self.assertEqual(report["stage2_verdict_sha256"], hashlib.sha256(self.stage2.read_bytes()).hexdigest())
        self.assertEqual(self.stage3(tier="tier_2", stage2=self.stage2_md)["phase"], "pre_boot")
        self.assertEqual(self.stage3("--pre-stage2", tier="tier_2")["phase"], "pre_stage2")

    def test_stage3_checks_every_artifact(self):
        self.preflight()
        for role, artifact in self.files.items():
            with self.subTest(role=role):
                original = artifact.read_bytes()
                artifact.write_bytes(b"changed")
                self.stage3(code=1, text="STAGE3_STATUS=FAIL")
                artifact.write_bytes(original)
        nodog = self.files["candidate"].rename(self.path / "release-nodog.img")
        self.files["candidate"] = nodog
        self.stage3(code=1, text="tier_1 requires")
        report = json.loads(self.stage1_json.read_text())
        report["target"]["image"] = nodog.name
        report["target"]["boot_configuration"]["entry"][0]["args"] = "elish-gui-probe-seconds=0 elish-usb-log=0"
        self.write_json("report.json", report)
        self.stage3(tier="tier_2", stage2=self.stage2)
        self.stage3(tier="tier_2", stage2=self.stage2, use_default_provenance=False, code=1, text="requires --provenance")

        # BLOCK 1: generic image name like release.img against -nodog.img Stage 1 JSON must fail
        generic = self.files["candidate"].rename(self.path / "release.img")
        self.files["candidate"] = generic
        self.stage3(tier="tier_2", stage2=self.stage2, code=1, text="must end with -debug-hil.img or -nodog.img")

    def test_stage3_rejects_incomplete_evidence(self):
        self.preflight()
        self.stage3(tier="tier_2", code=1, text="requires a Stage 2 verdict")
        self.write_json("verdict.json", dict(self.verdict, artifacts={}))
        self.stage3(tier="tier_2", stage2=self.stage2, code=1, text="must bind")
        swapped = dict(self.digests, candidate=self.digests["baseline"], baseline=self.digests["candidate"])
        self.write_json("verdict.json", dict(self.verdict, artifacts=swapped))
        self.stage3(tier="tier_2", stage2=self.stage2, code=1, text="must bind")
        self.write_json("verdict.json", dict(self.verdict, verdict="BLOCK", blocks=1))
        self.stage3(tier="tier_2", stage2=self.stage2, code=1, text="structured PASS")
        self.stage2.write_text("VERDICT: PASS (0 BLOCKs)\n" + " ".join(self.digests.values()))
        self.stage3(tier="tier_2", stage2=self.stage2, code=1, text="STAGE3_STATUS=FAIL")
        self.stage2_md.write_text("VERDICT: BLOCK (1 BLOCK)\n")
        self.stage3(tier="tier_2", stage2=self.stage2_md, code=1, text="Stage 2 Markdown must end")
        self.stage3(stage1=self.stage1_md, code=1, text="must be a .json file")
        self.stage3(tier="tier_2", stage1=self.stage1_md, stage2=self.stage2_md, code=1, text="must be a .json file")

        no_boot_cfg = json.loads(self.stage1_json.read_text())
        del no_boot_cfg["target"]["boot_configuration"]
        self.write_json("no-boot-cfg.json", no_boot_cfg)
        self.stage3(stage1=self.path / "no-boot-cfg.json", code=1, text="missing valid target.boot_configuration")

        no_markers = json.loads(self.stage1_json.read_text())
        del no_markers["target"]["binary_markers"]
        self.write_json("no-markers.json", no_markers)
        self.stage3(stage1=self.path / "no-markers.json", code=1, text="missing non-empty target.binary_markers")

    def test_stage3_rejects_renamed_nodog(self):
        self.preflight()
        nodog = self.files["candidate"].rename(self.path / "release-nodog.img")
        self.files["candidate"] = nodog.rename(self.path / "x-debug-hil.img")
        report = json.loads(self.stage1_json.read_text())
        report["target"]["image"] = nodog.name
        self.write_json("report.json", report)
        self.stage3(code=1, text="does not match -debug-hil.img")

    def test_stage3_fast_eligibility_rejects_restricted_domains(self):
        self.preflight()
        for domain in ("Data", "UFS", "PMIC", "power", "PCIe", "MMU", "IRQ", "milestone", "nodog", "flash"):
            with self.subTest(domain=domain):
                path = f"tools/elish-debug/{domain}/test.py"
                repo, base, head = self._init_mini_repo(f"restricted-{domain}", changed_rel=path)
                manifest = self.write_json("fast.json", {
                    "changed_paths": [path],
                    "touch_surface": "debug_tooling",
                    "git_head": head,
                    "artifacts": self.digests,
                })
                self.stage3(
                    "--fast-manifest", manifest, "--diff-base", base, "--repo-root", repo,
                    code=1, text="rejects changed path",
                )
        manifest.write_text("{")
        self.stage3("--fast-manifest", manifest, code=1, text="STAGE3_STATUS=FAIL")
        self.write_json("fast.json", {"touch_surface": "debug_tooling", "artifacts": {}})
        self.stage3("--fast-manifest", manifest, code=1, text="fast manifest must bind")
        self.write_json("fast.json", {
            "changed_paths": ["scripts/elish-run-metrics.py"],
            "touch_surface": "debug_tooling",
            "git_head": "0" * 40,
            "artifacts": self.digests,
        })
        self.stage3("--fast-manifest", manifest, code=1, text="must bind current git_head")

    def test_tier1_fast_manifest_must_match_frozen_git_paths(self):
        self.preflight()
        allowed = "scripts/elish-run-metrics.py"
        restricted = "kernel/power.c"
        manifest_data = {
            "changed_paths": [allowed],
            "touch_surface": "debug_tooling",
            "git_head": self.git_head,
            "artifacts": self.digests,
        }
        manifest = self.write_json("fast-paths.json", manifest_data)
        self.stage3("--fast-manifest", manifest, use_default_diff_base=False,
                    code=1, text="requires --diff-base")
        report = self.stage3("--fast-manifest", manifest)
        self.assertEqual(report["tier1_eligibility"]["changed_paths"], [allowed])
        out = self.path / "pregate-fast-manifest.json"
        pregate = (
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base, "--fast-manifest", manifest,
            "--status-json", self.write_json("status.json", self.status), "--out", out,
        )
        self.command(*pregate, text="PREGATE_STATUS=PASS")
        self.assertEqual(json.loads(out.read_text())["changed_paths"], [allowed])
        self.write_json("fast-paths.json", dict(manifest_data, changed_paths=[allowed, "debug/extra.py"]))
        self.stage3("--fast-manifest", manifest, code=1, text="extra=['debug/extra.py']")

        restricted_file = self.mini_repo / restricted
        restricted_file.parent.mkdir()
        restricted_file.write_text("int power_state = 0;\n")
        self.command("git", "-C", self.mini_repo, "add", restricted, text="")
        self.command("git", "-C", self.mini_repo, "commit", "-m", "Record restricted path", text="Record restricted path")
        head = subprocess.check_output(["git", "-C", str(self.mini_repo), "rev-parse", "HEAD"], text=True).strip()
        manifest_data["git_head"] = head
        self.write_json("fast-paths.json", manifest_data)
        self.stage3("--fast-manifest", manifest, code=1, text=f"missing=['{restricted}']")

        self.command(*pregate, code=1, text=f"missing=['{restricted}']")
        self.assertEqual(json.loads(out.read_text())["failed_step"], "stage3")

        self.write_json("fast-paths.json", dict(manifest_data, changed_paths=[allowed, restricted]))
        self.stage3("--fast-manifest", manifest, "--changed-paths", allowed,
                    code=1, text="--changed-paths does not match git diff")
        self.stage3("--fast-manifest", manifest, code=1, text=f"rejects changed path: {restricted}")

    def test_stage3_rejects_stale_status(self):
        self.preflight()
        self.status["ts"] = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
        self.stage3(code=1, text="status ts is stale")
        self.stage3("--max-status-age-sec", "86400", code=1, text="between 1 and 600")
        self.stage3("--max-status-age-sec", "601", code=1, text="between 1 and 600")
        self.stage3("--max-status-age-sec", "0", code=1, text="between 1 and 600")

        self.status["ts"] = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        self.stage3("--max-status-age-sec", "120", code=1, text="status ts is stale")
        self.stage3("--max-status-age-sec", "600", text="STAGE3_STATUS=PASS")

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
            "gate_tier": "tier_2", "model_tier": "auto/gpt-6.2-sol",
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
        archived = self.command("git", "show", "253be03b6e3ef612ce92c4a29d6f90898536851b:NEXT_DAG_PLAN.json")
        nodes = {node["id"]: node for node in json.loads(archived)["nodes"]}
        self.assertEqual(nodes["R45-METRICS-BASELINE"]["status"], "blocked")
        self.assertEqual(nodes["R45-METRICS-WINDOW-FIX"]["status"], "ready")
        self.assertIn("R45-METRICS-WINDOW-FIX", nodes["R44-LIVE-HIL"]["deps"])
        self.assertIn("--start-ms", nodes["R44-LIVE-HIL"]["done_means"])
        self.assertIn("--end-ms", nodes["R44-LIVE-HIL"]["done_means"])

        current = {node["id"]: node for node in json.loads((ROOT / "NEXT_DAG_PLAN.json").read_text())["nodes"]}
        release = current["REL-BANGDREAM-120"]
        self.assertEqual(release["gate_tier"], "tier_2")
        self.assertTrue({"P1-SLEEP-ALS", "P2-ZEROCOPY-SCANOUT", "P2-VIDEO-HWDEC"} <= set(release["deps"]))
        self.assertIn("P2-DISPLAY-120HZ", current["P2-ZEROCOPY-SCANOUT"]["deps"])
        for run in ("bd11-02", "bd12-direct", "bd13-direct"):
            with self.subTest(run=run):
                receipt = f"sprints/20261212/rel-bangdream-120/{run}/results.json"
                self.assertIn(receipt, release["evidence"])
                path = ROOT / receipt
                window, = json.loads(path.read_text())["windows"]
                start, end = window["start_us"], window["end_us"]
                self.assertGreaterEqual(end - start, 300_000_000)
                report = self.path / f"{run}.json"
                cmd = (PYTHON, SCRIPTS / "elish-run-metrics.py", path.with_name("telemetry.log"),
                       "--json", report, "--budget", "gpu_faults=0", "--start-ms", f"{start / 1000:.3f}", "--end-ms")
                self.command(*cmd, f"{end / 1000:.3f}")
                sample, = json.loads(report.read_text())["windows"]
                self.assertEqual(sample["frames_in_window"], window["frames"])
                self.assertEqual(sample["intervals"], window["frames"] - 1)
                self.assertEqual(sample["mean_us"], window["mean_us"])
                self.command(*cmd, f"{(end - 1) / 1000:.3f}", code=2, text="do not match a complete [c3-window]")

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
            ("gate_tier", "fast_iteration", "invalid gate_tier"),
            ("gate_tier", "strict_dual_gate", "invalid gate_tier"),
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

    def test_dag_accepts_three_gate_tiers(self):
        for tier in ("tier_0", "tier_1", "tier_2"):
            with self.subTest(tier=tier):
                plan = self.fixture_plan()
                plan["nodes"][0]["gate_tier"] = tier
                self.write_json("NEXT_DAG_PLAN.json", plan)
                self.dag("--write-markdown", text="DAG PASS (2 nodes")

    def test_daily_dag_preserves_hardware_evidence(self):
        archived = self.command(
            "env", "DEVELOPER_DIR=/Library/Developer/CommandLineTools", "git", "show",
            "b2ea73fd701e13395d56977451b6f914f4a18e45:NEXT_DAG_PLAN.json",
        )
        original = json.loads(archived)["nodes"]
        current = json.loads((ROOT / "NEXT_DAG_PLAN.json").read_text())
        nodes = {node["id"]: node for node in current["nodes"]}
        self.assertEqual(sum(node["status"] == "done" for node in original), 9)
        for node in original:
            name = node["id"]
            if (node["status"] != "done" and not name.startswith(("P2-", "UNITY-"))
                    and name not in {"REL-BANGDREAM-120", "AUDIT"}):
                continue
            with self.subTest(node=name):
                self.assertLessEqual(set(node["evidence"]), set(nodes[name]["evidence"]))
                if node["status"] == "done":
                    self.assertEqual(nodes[name]["status"], "done")
                if nodes[name]["status"] != "done" or node["status"] == "done":
                    self.assertEqual(nodes[name]["report"], node["report"])

    def daily_sandbox(self):
        plan = json.loads((ROOT / "NEXT_DAG_PLAN.json").read_text())
        files = {path for node in plan["nodes"] for path in node["evidence"]}
        for relative in files | {"NEXT_DAG_PLAN.json", "NEXT_DAG_PLAN.md"}:
            source = ROOT / relative
            self.assertTrue(source.resolve().is_relative_to(ROOT))
            self.assertNotIn("..", Path(relative).parts)
            target = self.path / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        self.dag(text="DAG PASS (50 nodes, Markdown synchronized)")
        return plan

    def test_daily_dag_topology_and_rendering(self):
        plan = self.daily_sandbox()
        nodes = plan["nodes"]
        lanes = {lane["id"] for lane in plan["lanes"]}
        suites = {suite["id"] for suite in plan["test_suites"]}
        self.assertEqual(sum(node["scope"] == "必需" for node in nodes), 46)
        self.assertEqual(len(lanes), 9)
        self.assertEqual({node["lane"] for node in nodes}, lanes)
        self.assertEqual({node["test_mode"] for node in nodes},
                         {"offline", "hil_auto", "hil_human", "manual_release"})
        self.assertEqual(suites, {
            "display-120", "bangdream-120", "media-audio", "wireless-audio",
            "core-daily", "camera-enc", "release-gate", "upstream",
        })
        self.assertEqual({s["id"] for s in plan["test_suites"] if not s["requires_human"]},
                         {"release-gate", "upstream"})
        self.assertEqual(len(plan["critical_path"]), 15)
        self.assertEqual(plan["critical_path"][-1], "DAILY")
        self.assertIn("REL-BANGDREAM-120", plan["critical_path"])
        markdown = self.path / "NEXT_DAG_PLAN.md"
        markdown.unlink()
        self.dag("--write-markdown")
        self.assertTrue(markdown.read_bytes() == (ROOT / markdown.name).read_bytes(), markdown.name)
        rendered = markdown.read_text()
        self.assertEqual(sorted(name for name in lanes | suites if name not in rendered), [])

    def test_daily_dag_rejects_invalid_lanes_modes_and_suites(self):
        plan = self.daily_sandbox()
        suites = {suite["id"]: suite for suite in plan["test_suites"]}
        nodes = {node["id"]: node for node in plan["nodes"]}
        game = suites["bangdream-120"]
        release = suites["release-gate"]
        cases = (
            (plan, "lanes", {}),
            (plan, "lanes", [*plan["lanes"], plan["lanes"][0]]),
            (plan, "test_suites", {}),
            (plan, "test_suites", [*plan["test_suites"], game]),
            (nodes["UNITY-DATA"], "lane", "UNKNOWN"),
            (nodes["UNITY-DATA"], "lane", "OPT-LIMITS"),
            (nodes["SKU-UNSUPPORTED"], "lane", "L3-CORE-POWER"),
            (nodes["UNITY-DATA"], "test_mode", "unknown"),
            (nodes["INSTALL"], "test_mode", "hil_auto"),
            (nodes["FIELD"], "gate_tier", "tier_1"),
            (nodes["UNITY-DATA"], "resource_locks", ["windows:hil"]),
            (nodes["UNITY-DATA"], "parallel_hint", "并行开发\n独占设备"),
            (nodes["UNITY-DATA"], "metric_rules", {}),
            (nodes["CACHE-PACK"], "resource_locks", ["build:wsl", "board:551038f4"]),
            (nodes["UNITY-DATA"], "suite", "unknown"),
            (nodes["UNITY-DATA"], "suite", "release-gate"),
            (game, "nodes", [name for name in game["nodes"] if name != "UNITY-DATA"]),
            (release, "nodes", [*release["nodes"], "UNITY-DATA"]),
            (game, "nodes", [*game["nodes"], "UNKNOWN"]),
            (game, "nodes", [*game["nodes"], "LOGIN"]),
            (game, "lane", "UNKNOWN"),
            (game, "image_profile", "nodog"),
            (game, "max_seconds", 179),
            (game, "max_seconds", 601),
            (game, "requires_human", False),
            (release, "requires_human", True),
            (game, "report_dir_template", "../live-{run_id}"),
        )
        for target, field, value in cases:
            with self.subTest(target=target.get("id"), field=field, value=value):
                original = target.get(field)
                target[field] = value
                self.write_json("NEXT_DAG_PLAN.json", plan)
                if original is None:
                    del target[field]
                else:
                    target[field] = original
                self.dag("--write-markdown", code=1, text="DAG FAIL")
                self.assertTrue((self.path / "NEXT_DAG_PLAN.md").read_bytes() ==
                                (ROOT / "NEXT_DAG_PLAN.md").read_bytes(), "校验失败时覆盖了计划文档")

    def offline_cli_sandbox(self):
        self.command("env", "DEVELOPER_DIR=/Library/Developer/CommandLineTools", "git",
                     "clone", "--quiet", "--local", "--shared", "--no-checkout", ROOT, self.path)
        plan = self.daily_sandbox()
        tools = self.path / "bin"
        tools.mkdir()
        for name in ("env", "git"):
            (tools / name).symlink_to(shutil.which(name))
        for directory, scripts in (
            ("scripts", ("validate-dag.py", "autonomous-loop.py", "elish-dag-dispatch.py")),
            ("cli/scripts/wsl", ("elish_watchdog.py",)),
            ("cli/scripts", ("validate-dag.py", "elish-live-test.py", "elish-run-metrics.py",
                             "elish_status_gate.py", "elish-preflight-stage3.py", "verify-release-invariants.py")),
        ):
            commands = self.path / directory
            commands.mkdir(parents=True, exist_ok=True)
            for script in scripts:
                source = SCRIPTS / "wsl" if commands.name == "wsl" else SCRIPTS
                shutil.copyfile(source / script, commands / script)
        return plan

    def offline_cli(self, script, *args, code=0):
        output = self.command(
            "env", f"PATH={self.path / 'bin'}", f"TMPDIR={self.path}",
            f"GIT_CEILING_DIRECTORIES={self.path.parent}",
            PYTHON, "-B", self.path / script, *args,
            code=code, cwd=self.path / "cli",
        )
        return json.loads(output)

    def live_cli(self, *args, code=0):
        result = self.offline_cli("cli/scripts/elish-live-test.py", "--root", self.path, *args,
                                  "--json", code=code)
        if code:
            self.assertTrue(result["error"])
        return result

    def test_daily_schedulers_isolate_manual_work_and_share_free_resources(self):
        plan = self.offline_cli_sandbox()
        nodes = {node["id"]: node for node in plan["nodes"]}
        preview = self.offline_cli("scripts/elish-dag-dispatch.py", "next", "--working-tree", "--offline")
        automatic = self.offline_cli("scripts/autonomous-loop.py", "--dry-run", "--offline")
        self.assertIs(preview["alma_checked"], False)
        self.assertIs(automatic["alma_checked"], False)
        for field in ("batch", "ready", "blocked", "manual"):
            self.assertEqual(automatic[field], preview[field])
        self.assertEqual(automatic["nudges"], [])
        self.assertEqual(preview["ready"], [item["id"] for item in preview["batch"]])
        selected = set(preview["ready"])
        lanes, locks = set(), set()
        for item in preview["batch"]:
            node = nodes[item["id"]]
            self.assertIn(item["test_mode"], {"offline", "hil_auto"})
            for field in ("lane", "test_mode", "model_tier", "resource_locks"):
                self.assertEqual(item[field], node[field])
            self.assertNotIn(node["lane"], lanes)
            self.assertTrue(locks.isdisjoint(node["resource_locks"]))
            lanes.add(node["lane"])
            locks.update(node["resource_locks"])
        completed = {name for name, node in nodes.items() if node["status"] in {"done", "offline_certified"}}
        for name, node in nodes.items():
            with self.subTest(node=name):
                if name in completed:
                    self.assertNotIn(name, selected)
                elif node["test_mode"] in {"hil_human", "manual_release"}:
                    self.assertNotIn(name, selected)
                    self.assertIn(name, preview["manual"])
                    if node["test_mode"] == "hil_human":
                        self.assertIn("elish-live-test.py", preview["manual"][name])
                elif node["status"] == "blocked" or set(node["deps"]) - completed:
                    self.assertNotIn(name, selected)
                elif name not in selected:
                    self.assertIn(name, preview["blocked"])
                    self.assertTrue(node["lane"] in lanes or locks.intersection(node["resource_locks"]))
        self.assertFalse((self.path / ".local/dag-dispatch").exists())
        self.assertFalse((self.path / ".alma").exists())

    def test_live_list_reports_current_dependencies(self):
        plan = self.offline_cli_sandbox()
        actual = {suite["id"]: suite for suite in self.live_cli("list")["suites"]}
        self.assertEqual(actual.keys(), {suite["id"] for suite in plan["test_suites"]})
        nodes = {node["id"]: node for node in plan["nodes"]}
        done = {name for name, node in nodes.items() if node["status"] in {"done", "offline_certified"}}
        for suite in plan["test_suites"]:
            with self.subTest(suite=suite["id"]):
                row = actual[suite["id"]]
                self.assertEqual(row["requires_human"], suite["requires_human"])
                self.assertEqual(row["human_steps"], suite["human_steps"])
                self.assertEqual(row["lane"], suite["lane"])
                self.assertEqual(set(row["done"]), done.intersection(suite["nodes"]))
                ready = set()
                for name in suite["nodes"]:
                    if nodes[name]["status"] not in {"ready", "pending"}:
                        continue
                    missing = set(nodes[name]["deps"]) - done
                    if missing:
                        self.assertEqual(set(row["missing_deps"][name]), missing)
                    else:
                        ready.add(name)
                self.assertEqual(set(row["ready"]), ready)

    def test_live_scaffold_and_finalize_require_actual_evidence(self):
        self.offline_cli_sandbox()
        suite = "release-gate"
        run_id = self.path.name
        relative = Path("sprints/20261214") / f"live-{suite}-{run_id}"
        run = self.path / relative
        self.assertFalse((ROOT / relative).exists())
        original = {path: path.read_bytes() for path in (
            self.path / "NEXT_DAG_PLAN.json", self.path / "NEXT_DAG_PLAN.md",
            ROOT / "NEXT_DAG_PLAN.json", ROOT / "NEXT_DAG_PLAN.md",
        )}
        scaffold = ("scaffold", suite, "--run-id", run_id, "--date", "20261214")
        result = self.live_cli(*scaffold)
        self.assertEqual(Path(result["run_dir"]), relative)
        for key, name in (("session", "session.json"), ("report", "REPORT.md"), ("results", "results.json")):
            self.assertEqual(Path(result[key]), relative / name)
            self.assertGreater((run / name).stat().st_size, 0)
        session_path = run / "session.json"
        session = json.loads(session_path.read_text())
        head = self.command("env", "DEVELOPER_DIR=/Library/Developer/CommandLineTools",
                            "git", "rev-parse", "HEAD", cwd=self.path).strip()
        self.assertEqual(session["commit"], head)
        plan_bytes = original[self.path / "NEXT_DAG_PLAN.json"]
        self.assertEqual(session["plan_sha256"], hashlib.sha256(plan_bytes).hexdigest())
        self.assertEqual(session["suite_id"], suite)
        self.assertEqual(session["run_id"], run_id)
        self.assertIsNone(session["image"])
        self.assertIs(session["attended_no_watchdog"], False)
        results = json.loads((run / "results.json").read_text())
        self.assertEqual(results["session_sha256"], hashlib.sha256(session_path.read_bytes()).hexdigest())
        with (run / "REPORT.md").open("a") as report:
            report.write("\n本次只验证命令行建档，尚未执行验收。\n")
        original.update({path: path.read_bytes() for path in run.iterdir() if path.is_file()})
        self.live_cli(*scaffold, code=2)
        finalize = ("finalize", suite, "--run-dir", relative)
        for flags in ((), ("--apply",), ("--pass-nodes", "CACHE-PACK"),
                      ("--pass-nodes", "CACHE-PACK", "--apply"),
                      ("--pass-nodes", "UNITY-DATA", "--apply"),
                      ("--pass-nodes", "INSTALL", "--apply")):
            with self.subTest(flags=flags):
                self.live_cli(*finalize, *flags, code=2)
        self.live_cli("finalize", "bangdream-120", "--run-dir", relative,
                      "--pass-nodes", "UNITY-DATA", "--apply", code=2)
        for path, content in original.items():
            self.assertTrue(path.read_bytes() == content, path)
        validation = self.command(PYTHON, "-B", self.path / "scripts/validate-dag.py",
                                  "--root", self.path, text="DAG PASS", cwd=self.path).strip()
        for name in session["ready"]:
            with self.subTest(unsubstantiated=name):
                results["nodes"][name].update(verdict="PASS", observation=validation)
                (run / "results.json").write_text(json.dumps(results))
                with (run / "REPORT.md").open("a") as report:
                    report.write(f"\n{name} 只有计划校验记录 {validation}\n")
                response = self.live_cli(*finalize, "--pass-nodes", name, "--apply", code=2)
                self.assertIn(".log", response["error"])
                for path, content in original.items():
                    if path.name.startswith("NEXT_DAG_PLAN."):
                        self.assertTrue(path.read_bytes() == content, path)
        self.assertFalse((ROOT / relative).exists())

    def test_live_parallel_sessions_register_real_window_replays(self):
        plan = self.offline_cli_sandbox()
        audit = next(node for node in plan["nodes"] if node["id"] == "AUDIT")
        jobs = {"bd11-02": "REPLAY-BD11", "bd12-direct": "REPLAY-BD12"}
        for tag, name in jobs.items():
            folder = f"sprints/20261212/rel-bangdream-120/{tag}"
            title = f"复算 {tag} 的完整帧窗口"
            audit["deps"].append(name)
            plan["nodes"].append({
                "id": name, "title": title, "status": "ready", "scope": "必需",
                "deps": ["P0-REPO-UNIFY"], "lane": "L6-APPS-GATE", "test_mode": "offline",
                "suite": tag, "resource_locks": ["build:wsl"], "gate_tier": "tier_0",
                "model_tier": "auto/deepseek-v4.1-flash", "inputs": [f"{folder}/telemetry.log"],
                "outputs": ["离线帧窗口复算记录"], "done_means": "复算帧数与原记录完全一致",
                "metric_rules": {"frame_difference": {"op": "==", "value": 0, "unit": "count"}},
                "report": f"sprints/<日期>/{tag}/REPORT.md", "evidence": [],
            })
            plan["test_suites"].append({
                "id": tag, "title": title, "lane": "L6-APPS-GATE", "nodes": [name],
                "image_profile": "debug-hil", "max_seconds": 300, "requires_human": False,
                "prereq_summary": "已存档的串口与帧统计", "human_steps": [], "auto_probes": [title],
                "report_dir_template": "sprints/{date}/live-{suite_id}-{run_id}/",
            })
        source = self.write_json("NEXT_DAG_PLAN.json", plan)
        self.dag("--write-markdown")
        runs = {tag: self.live_cli("scaffold", tag, "--run-id", "replay") for tag in jobs}
        for tag, name in jobs.items():
            folder = ROOT / "sprints/20261212/rel-bangdream-120" / tag
            original, = json.loads((folder / "results.json").read_bytes())["windows"]
            run = self.path / runs[tag]["run_dir"]
            log = run / "telemetry.log"
            shutil.copyfile(folder / "telemetry.log", log)
            output = run / "window.json"
            self.command(
                PYTHON, "-B", SCRIPTS / "elish-run-metrics.py", log,
                "--json", output, "--budget", "gpu_faults=0",
                "--start-ms", str(original["start_us"] / 1000), "--end-ms", str(original["end_us"] / 1000),
            )
            sample, = json.loads(output.read_bytes())["windows"]
            metrics = {"frame_difference": abs(sample["frames_in_window"] - original["frames"])}
            measured = self.write_json(run / "measured.json", {
                "metrics": metrics, "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
            })
            files = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (log, output, measured)}
            result = json.loads((run / "results.json").read_bytes())
            observation = f"{tag} 从原始串口复算得到 {sample['frames_in_window']} 帧"
            self.assertEqual(metrics["frame_difference"], 0)
            result["nodes"][name].update(verdict="PASS", observation=observation, metrics=metrics, evidence=files)
            self.write_json(run / "results.json", result)
            with (run / "REPORT.md").open("a") as report:
                report.write(f"{name} PASS {observation}\n\n" + "\n".join(files) + "\n")
            args = ("finalize", tag, "--run-dir", run, "--pass-nodes", name)
            before = source.read_bytes()
            self.assertFalse(self.live_cli(*args)["applied"])
            self.assertTrue(before == source.read_bytes())
            self.assertEqual(self.live_cli(*args, "--apply")["pass_nodes"], [name])
            self.dag()
            self.live_cli(*args, "--apply", code=2)
        saved = {node["id"]: node for node in json.loads(source.read_bytes())["nodes"]}
        for tag, name in jobs.items():
            self.assertEqual(saved[name]["status"], "done")
            self.assertIn(runs[tag]["report"], saved[name]["evidence"])

    def test_live_scaffold_rejects_unsafe_paths_and_unattended_override(self):
        self.offline_cli_sandbox()
        date = "20261214"
        directory = self.path / "sprints" / date
        before = set(directory.iterdir())
        for suite, run_id, flags, reason in (
            ("bangdream-120", "../outside", (), "run-id"),
            ("bangdream-120", "no-image", ("--attended-no-watchdog",), "-nodog.img"),
            ("bangdream-120", "no-consent", ("--img", "candidate-nodog.img"), "-debug-hil.img"),
            ("release-gate", "unattended", ("--attended-no-watchdog",), "看门狗"),
            ("release-gate", "no-consent", ("--img", "candidate-nodog.img"), "-debug-hil.img"),
        ):
            with self.subTest(suite=suite, run_id=run_id):
                response = self.live_cli("scaffold", suite, "--run-id", run_id, "--date", date, *flags, code=2)
                self.assertIn(reason, response["error"])
        self.assertEqual(set(directory.iterdir()), before)
        outside = self.path / "outside"
        outside.mkdir()
        (self.path / "sprints/20200101").symlink_to(outside, target_is_directory=True)
        self.live_cli("scaffold", "bangdream-120", "--run-id", "escape", "--date", "20200101", code=2)
        self.assertEqual(list(outside.iterdir()), [])

    def test_verify_release_invariants_real_and_synthetic(self):
        real_recipe = ROOT / "sprints/20261130/hil-run44-os-stability-perf/evidence/release-recipe.toml"
        real_patches = ROOT / "sprints/20261130/hil-run44-os-stability-perf/patches"
        real_prov = ROOT / "sprints/20261130/hil-run44-os-stability-perf/evidence/build-receipt-debug-hil.json"
        real_s1 = ROOT / "sprints/20261130/hil-run44-os-stability-perf/preflight-debug-hil/report.json"

        # Partial patches (3 of 164) must fail closed unless --allow-partial-patches is passed
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", real_recipe, "--patch-dir", real_patches,
            "--provenance", real_prov, "--stage1-report", real_s1,
            code=1, text="patches.complete_verification",
        )
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", real_recipe, "--patch-dir", real_patches,
            "--provenance", real_prov, "--stage1-report", real_s1,
            "--allow-partial-patches",
            text="inventory_patches=164, verified_patches=3",
        )

        patch_dir = self.path / "patches"
        patch_dir.mkdir()
        patch_file = patch_dir / "sample-debug.patch"
        patch_file.write_bytes(b"sample patch\n")
        recipe = self._write_recipe()
        out_dir = self.path / "inv-out"
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", recipe, "--patch-dir", patch_dir,
            "--output", out_dir,
            text="inventory_patches=1, verified_patches=1",
        )
        self.assertTrue((out_dir / "invariants-receipt.json").is_file())
        self.assertFalse((out_dir / "report.json").exists())

        # Missing patch source must fail closed
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", recipe, code=1, text="patches.sources_supplied",
        )

        # Missing 1 of 2 patches (incomplete patch directory) must fail closed
        extra = (
            '[input."second.patch"]\npath = "patches/second.patch"\nsha256 = "'
            + hashlib.sha256(b"second\n").hexdigest()
            + '"'
        )
        two_patch_recipe = self._write_recipe(
            "two-patch.toml",
            extra_input=extra,
            patches=["sample-debug.patch", "second.patch"],
        )
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", two_patch_recipe, "--patch-dir", patch_dir,
            code=1, text="patches.complete_verification",
        )

        patch_file.write_bytes(b"tampered patch\n")
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", recipe, "--patch-dir", patch_dir,
            code=1, text="patch.sha256.sample-debug.patch",
        )
        patch_file.write_bytes(b"sample patch\n")

        rogue_patch = patch_dir / "rogue.patch"
        rogue_patch.write_bytes(b"rogue\n")
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", recipe, "--patch-dir", patch_dir,
            code=1, text="patches.closed_inventory.unlisted.rogue.patch",
        )
        rogue_patch.unlink()

        bad_recipe = self._write_recipe("bad-recipe.toml", extra_input=extra)
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", bad_recipe, "--patch-dir", patch_dir,
            code=1, text="patches.closed_inventory",
        )

        dup_recipe = self._write_recipe("dup-recipe.toml", patches=["sample-debug.patch", "sample-debug.patch"])
        self.command(
            PYTHON, SCRIPTS / "verify-release-invariants.py",
            "--recipe", dup_recipe, "--patch-dir", patch_dir,
            code=1, text="patches.component_refs",
        )

    def test_stage3_rejects_watchdog_marker_mismatch(self):
        self.preflight()
        report = json.loads(self.stage1_json.read_text())
        report["target"]["boot_configuration"]["entry"][0]["args"] = "elish-gui-probe-seconds=0 elish-usb-log=0"
        self.write_json("report.json", report)
        self.stage3(code=1, text="must enable watchdog")

        report = json.loads(self.stage1_json.read_text())
        report["target"]["binary_markers"] = {"DarwinBoot": {"watchdog": False}}
        self.write_json("report.json", report)
        self.stage3(code=1, text="watchdog=false rejects -debug-hil.img")

        report = json.loads(self.stage1_json.read_text())
        report["target"]["binary_markers"] = {"kernel": {"elish-gui-probe-seconds=0": True}}
        self.write_json("report.json", report)
        self.stage3(code=1, text="indicates -nodog watchdog disabled")

        nodog = self.files["candidate"].rename(self.path / "candidate-nodog.img")
        self.files["candidate"] = nodog
        report = json.loads(self.stage1_json.read_text())
        report["target"]["image"] = nodog.name
        report["target"]["boot_configuration"]["entry"][0]["args"] = "elish-gui-probe-seconds=600"
        self.write_json("report.json", report)
        self.stage3(tier="tier_2", stage2=self.stage2, code=1, text="must disable watchdog")

    def test_stage3_tier1_changed_paths_and_diff_base(self):
        self.preflight()
        # Self-declared --changed-paths without --diff-base must fail
        self.stage3(
            "--changed-paths", "scripts/elish-run-metrics.py",
            use_default_diff_base=False, code=1, text="requires --diff-base",
        )
        # Valid --diff-base passes, mismatched --changed-paths fails
        self.stage3("--changed-paths", "scripts/elish-run-metrics.py", text="STAGE3_STATUS=PASS")
        self.stage3("--changed-paths", "tools/elish-debug/other.py", code=1, text="does not match git diff")

        # Dirty working tree must fail closed and --allow-dirty-for-test bypass must not exist
        (self.mini_repo / "dirty.txt").write_text("uncommitted\n")
        self.stage3(code=1, text="working tree is dirty")
        self.command(
            PYTHON, SCRIPTS / "elish-preflight-stage3.py",
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--tier", "tier_1", "--status-json", self.write_json("status.json", self.status),
            "--out", self.path / "unused.json", "--allow-dirty-for-test",
            code=2, text="unrecognized arguments: --allow-dirty-for-test",
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--out", self.path / "unused.json", "--allow-dirty-for-test",
            code=2, text="unrecognized arguments: --allow-dirty-for-test",
        )
        (self.mini_repo / "dirty.txt").unlink()
        self.stage3(text="STAGE3_STATUS=PASS")

        repo, base_sha, _ = self._init_mini_repo("restricted-repo", changed_rel="kernel/irq.c")
        self.stage3(
            "--diff-base", base_sha, "--repo-root", repo,
            code=1, text="rejects changed path",
        )

    def test_check_docs_bans_legacy_terms(self):
        self.command(SCRIPTS / "check-docs.sh", text="DOCS PASS", cwd=self.path)
        doc_repo = self.path / "doc-repo"
        doc_repo.mkdir()
        for rel in (
            ".agents/notes/AGENTS.md",
            ".agents/notes/README.md",
            ".agents/notes/archived/AGENTS.md",
            ".agents/notes/implemented/AGENTS.md",
            "docs/AGENTS.md",
            "docs/postmortem/README.md",
        ):
            dest = doc_repo / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dest)
        (doc_repo / "docs/subsystems").mkdir(parents=True, exist_ok=True)
        (doc_repo / "docs/subsystems/README.md").write_text("# 子系统\n\n索引。\n")
        for d in (
            ".agents/skills",
            "docs/cookbook",
            "docs/user/guide",
            "docs/user/develop/basic",
            "docs/user/develop/framework",
            "docs/user/develop/practice",
        ):
            (doc_repo / d).mkdir(parents=True, exist_ok=True)
        for lc in ("proposed", "implemented", "rejected", "archived"):
            for cls in ("feature", "bug-fix", "simplification", "architecture", "process", "testing"):
                (doc_repo / ".agents/notes" / lc / cls).mkdir(parents=True, exist_ok=True)
        (doc_repo / ".agents/notes/archived/manifest.json").write_text('{"version": 1, "files": {}}\n')
        (doc_repo / "AGENTS.md").write_text("# 规则\n\n正文。\n")
        (doc_repo / "README.md").write_text("# 说明\n\n正文。\n")
        (doc_repo / "NEXT_DAG_PLAN.md").write_text("# 计划\n\n正文。\n")
        (doc_repo / "NEXT_DAG_PLAN.json").write_text('{"version": 1, "nodes": []}\n')
        (doc_repo / "notes").mkdir(exist_ok=True)
        (doc_repo / "notes/sample.md").write_text("# 记录\n\n正文。\n")
        (doc_repo / "specs").mkdir(exist_ok=True)
        spec_file = doc_repo / "specs/widget-and-safari-rendering-spec.md"
        spec_file.write_text("# 规格\n\n门禁正常。\n")
        (doc_repo / "scripts").mkdir()
        shutil.copy2(SCRIPTS / "check-docs.sh", doc_repo / "scripts/check-docs.sh")
        (doc_repo / "scripts/check-docs.sh").chmod(0o755)

        git_env = {**os.environ, "DEVELOPER_DIR": "/Library/Developer/CommandLineTools"}
        def run_git(*argv):
            subprocess.run(["git", *argv], cwd=doc_repo, env=git_env, capture_output=True, text=True, check=True)

        run_git("init", "-b", "main")
        run_git("config", "user.email", "test@example.com")
        run_git("config", "user.name", "Test")
        run_git("add", ".")
        run_git("commit", "-m", "clean docs")
        self.command(doc_repo / "scripts/check-docs.sh", text="DOCS PASS", cwd=doc_repo)

        for legacy in ("codex exec", "fast_iteration", "strict_dual_gate"):
            with self.subTest(legacy=legacy):
                original = spec_file.read_text(encoding="utf-8")
                spec_file.write_text(original + f"\nlegacy {legacy}\n", encoding="utf-8")
                self.command(doc_repo / "scripts/check-docs.sh", code=1, text="DOCS FAIL", cwd=doc_repo)
                spec_file.write_text(original, encoding="utf-8")

    def test_pregate_fail_fast_across_tiers(self):
        # tier_0 passes on clean doc-only commit and rejects gate-script edits
        doc_only_repo, doc_base, _ = self._init_mini_repo(
            "doc-only-repo",
            changed_rel="docs/notes.md",
            initial_content="# v1\n",
            updated_content="# v2\n",
        )
        out_t0_inc = self.path / "pregate-t0-inc.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", doc_only_repo, "--diff-base", doc_base,
            "--skip-repo-tests", "--out", out_t0_inc,
            code=2, text="PREGATE_STATUS=INCOMPLETE",
        )
        self.assertEqual(json.loads(out_t0_inc.read_text())["pregate_status"], "INCOMPLETE")

        out_t0 = self.path / "pregate-t0.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", doc_only_repo, "--diff-base", doc_base,
            "--out", out_t0,
            text="PREGATE_STATUS=PASS",
        )
        t0 = json.loads(out_t0.read_text())
        self.assertFalse(t0["reviewer_required"])
        self.assertIsNone(t0["recommended_model"])
        self.assertEqual(t0["diff_base"], doc_base)

        gate_repo, gate_base, _ = self._init_mini_repo(
            "gate-script-repo",
            changed_rel="scripts/elish-pregate.py",
            initial_content="# gate v1\n",
            updated_content="# gate v2\n",
        )
        out_t0_gate = self.path / "pregate-t0-gate.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", gate_repo, "--diff-base", gate_base,
            "--out", out_t0_gate,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_t0_gate.read_text())["failed_step"], "tier0_gate_script_guard")
        # Default HEAD~1 check also rejects gate script edit without --diff-base
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", gate_repo, "--out", out_t0_gate,
            code=1, text="tier0_gate_script_guard",
        )

        self.preflight()
        status_file = self.write_json("status.json", self.status)

        # tier_0 rejects --status-json instead of silently ignoring it
        out_t0_status = self.path / "pregate-t0-status.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", doc_only_repo, "--diff-base", doc_base,
            "--status-json", status_file, "--out", out_t0_status,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_t0_status.read_text())["failed_step"], "inputs")

        # --max-status-age-sec > 600 rejected in pregate
        out_age = self.path / "pregate-bad-age.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--max-status-age-sec", "86400",
            "--status-json", status_file, "--out", out_age,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_age.read_text())["failed_step"], "max_status_age_sec")

        # Missing --patch-dir / --patch-root fails fast in tier_1 and tier_2
        out_no_patch = self.path / "pregate-nopatch.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--diff-base", self.diff_base, "--status-json", status_file, "--out", out_no_patch,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_no_patch.read_text())["failed_step"], "patch_sources")

        # Markdown --stage1-report fails fast in pregate
        out_md_s1 = self.path / "pregate-mds1.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_md,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--status-json", status_file, "--out", out_md_s1,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_md_s1.read_text())["failed_step"], "stage1_report_format")

        # tier_1 pre_review PASS (full non-skipped repo checks in mini_repo)
        out_t1 = self.path / "pregate-t1.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--status-json", status_file, "--out", out_t1,
            text="PREGATE_STATUS=PASS",
        )
        t1 = json.loads(out_t1.read_text())
        self.assertTrue(t1["reviewer_required"])
        self.assertEqual(t1["review_mode"], "delta_diff")
        self.assertEqual(t1["recommended_model"], "auto/gpt-6-luna")
        self.assertEqual(t1["verified_patch_count"], 1)
        self.assertFalse(t1["skippable"])
        self.assertEqual(t1["status_ts"], self.status["ts"])
        self.assertEqual(t1["status_sha256"], hashlib.sha256(status_file.read_bytes()).hexdigest())

        self.assertEqual(t1["review_binding"]["artifacts"], self.digests)
        self.assertEqual(t1["review_binding"]["diff_range"], f"{self.diff_base}..{self.git_head}")
        out_t1_noverdict = self.path / "pregate-t1-noverdict.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--status-json", status_file, "--out", out_t1_noverdict,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        out_t1_nomsg = self.path / "pregate-t1-nomsg.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--delta-verdict", self.stage2_md,
            "--status-json", status_file, "--out", out_t1_nomsg,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_t1_nomsg.read_text())["failed_step"], "alma_review")

        # Verified --numeric-only-tweak on pre_review sets reviewer_required=false and next_action=skip_reviewer_numeric_tweak
        out_t1_num_pre = self.path / "pregate-t1-num-pre.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review", "--numeric-only-tweak",
            "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--status-json", status_file, "--out", out_t1_num_pre,
            text="PREGATE_STATUS=PASS",
        )
        t1_num_pre = json.loads(out_t1_num_pre.read_text())
        self.assertFalse(t1_num_pre["reviewer_required"])
        self.assertEqual(t1_num_pre["next_action"], "skip_reviewer_numeric_tweak")
        self.assertTrue(t1_num_pre["skippable"])
        self.assertTrue(t1_num_pre["numeric_only_tweak_verified"])

        # Verified --numeric-only-tweak on pre_boot passes without review_message_id; non-numeric tweak fails
        out_t1_num = self.path / "pregate-t1-num.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot", "--numeric-only-tweak",
            "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", self.diff_base,
            "--status-json", status_file, "--out", out_t1_num,
            text="PREGATE_STATUS=PASS",
        )
        t1_num = json.loads(out_t1_num.read_text())
        self.assertTrue(t1_num["skippable"])
        self.assertTrue(t1_num["numeric_only_tweak_verified"])

        code_repo, code_base, _ = self._init_mini_repo(
            "non-numeric-repo",
            initial_content="VAL1 = 10\n",
            updated_content="VAL2 = 20\n",
        )
        out_t1_badnum = self.path / "pregate-t1-badnum.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--numeric-only-tweak",
            "--repo-root", code_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", code_base,
            "--status-json", status_file, "--out", out_t1_badnum,
            code=1, text="non-numeric code edit rejected",
        )

        # Metal surface recommends auto/gpt-6.2-sol
        metal_repo, metal_base, _ = self._init_mini_repo(
            "metal-repo",
            changed_rel="drivers/AdrenoMetal/bridge/NativeMetalObjects.rs",
        )
        out_t1_metal = self.path / "pregate-t1-metal.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--repo-root", metal_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--diff-base", metal_base,
            "--touch-surface", "userspace_metal",
            "--status-json", status_file, "--out", out_t1_metal,
            text="model=auto/gpt-6.2-sol",
        )

        # tier_2 requires --provenance
        out_t2_noprov = self.path / "pregate-t2-noprov.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_2", "--phase", "pre_review", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--patch-dir", self.patch_dir, "--status-json", status_file, "--out", out_t2_noprov,
            code=1, text="tier_2 requires: --provenance",
        )

        # tier_2 pre_review and pre_boot
        out_t2_pre = self.path / "pregate-t2-pre.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_2", "--phase", "pre_review", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--provenance", self.provenance, "--patch-dir", self.patch_dir,
            "--status-json", status_file, "--out", out_t2_pre,
            text="PREGATE_STATUS=PASS",
        )
        t2_pre = json.loads(out_t2_pre.read_text())
        self.assertTrue(t2_pre["reviewer_required"])
        self.assertEqual(t2_pre["review_mode"], "full_stage2")
        self.assertEqual(t2_pre["recommended_model"], "auto/gpt-6.2-sol")
        self.assertEqual(t2_pre["next_action"], "request_alma_review")
        self.assertEqual(t2_pre["review_binding"]["artifacts"], self.digests)
        self.assertEqual(t2_pre["review_binding"]["git_head"], self.git_head)

        out_t2_fail_verdict = self.path / "pregate-t2-noverdict.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_2", "--phase", "pre_boot", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--provenance", self.provenance, "--patch-dir", self.patch_dir,
            "--status-json", status_file, "--out", out_t2_fail_verdict,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertFalse(json.loads(out_t2_fail_verdict.read_text())["reviewer_required"])

        out_t2_nomsg = self.path / "pregate-t2-nomsg.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_2", "--phase", "pre_boot", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--provenance", self.provenance, "--patch-dir", self.patch_dir,
            "--stage2-verdict", self.stage2_md,
            "--status-json", status_file, "--out", out_t2_nomsg,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_t2_nomsg.read_text())["failed_step"], "alma_review")

        # --skip-repo-tests on tier_1/tier_2 emits INCOMPLETE (exit 2)
        out_t2_inc = self.path / "pregate-t2-inc.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_2", "--phase", "pre_review", "--skip-repo-tests",
            "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--provenance", self.provenance, "--patch-dir", self.patch_dir,
            "--status-json", status_file, "--out", out_t2_inc,
            code=2, text="PREGATE_STATUS=INCOMPLETE",
        )
        self.assertEqual(json.loads(out_t2_inc.read_text())["pregate_status"], "INCOMPLETE")

        # Dirty HIL staging fails closed before reviewer wake
        self.status["hil"]["staging"] = "DIRTY(1img)"
        dirty_status = self.write_json("dirty.json", self.status)
        out_t2_dirty = self.path / "pregate-t2-dirty.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_2", "--phase", "pre_review", "--repo-root", self.mini_repo,
            "--candidate", self.files["candidate"], "--baseline", self.files["baseline"],
            "--recipe", self.files["recipe"], "--stage1-report", self.stage1_json,
            "--provenance", self.provenance, "--patch-dir", self.patch_dir,
            "--status-json", dirty_status, "--out", out_t2_dirty,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        dirty_receipt = json.loads(out_t2_dirty.read_text())
        self.assertEqual(dirty_receipt["failed_step"], "status_gate")
        self.assertFalse(dirty_receipt["reviewer_required"])

    def test_tier0_baseline_and_complete_gate_scripts(self):
        repo = self.path / "three-commit-repo"
        repo.mkdir()
        git_env = {**os.environ, "DEVELOPER_DIR": "/Library/Developer/CommandLineTools"}

        def run_git(*argv):
            proc = subprocess.run(
                ["git", *argv], cwd=repo, env=git_env,
                capture_output=True, text=True, check=True,
            )
            return proc.stdout.strip()

        run_git("init", "-b", "main")
        run_git("config", "user.email", "test@example.com")
        run_git("config", "user.name", "Test")
        (repo / "scripts").mkdir()
        (repo / "scripts/check-docs.sh").write_text("#!/usr/bin/env bash\nexit 0\n")
        (repo / "scripts/check-docs.sh").chmod(0o755)
        (repo / "scripts/validate-dag.py").write_text("import sys\nsys.exit(0)\n")
        (repo / "scripts/test-gates.py").write_text("import sys\nsys.exit(0)\n")
        (repo / "scripts/elish-pregate.py").write_text("# v1\n")
        (repo / "docs").mkdir()
        (repo / "docs/note.md").write_text("# v1\n")
        run_git("add", ".")
        run_git("commit", "-m", "init")
        main_sha = run_git("rev-parse", "HEAD")

        run_git("checkout", "-b", "feat")
        (repo / "scripts/elish-pregate.py").write_text("# v2\n")
        run_git("add", "scripts/elish-pregate.py")
        run_git("commit", "-m", "edit pregate")

        (repo / "docs/note.md").write_text("# v2\n")
        run_git("add", "docs/note.md")
        run_git("commit", "-m", "edit docs only")

        # 3-commit branch: tier_0 without --diff-base must detect commit 1 via merge-base main HEAD
        out = self.path / "t0-3commit.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", repo, "--out", out,
            code=1, text="tier0_gate_script_guard",
        )
        # Narrowing --diff-base to HEAD must also fail closed
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", repo, "--diff-base", "HEAD", "--out", out,
            code=1, text="narrows scan past authoritative baseline",
        )
        # Explicit --diff-base main also detects commit 1 and fails
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", repo, "--diff-base", main_sha, "--out", out,
            code=1, text="tier0_gate_script_guard",
        )

        # Repo WITHOUT a main branch (3 commits: init -> gate edit -> doc edit) must fall back to root commit and fail
        nomain = self.path / "no-main-repo"
        nomain.mkdir()
        def run_nomain(*argv):
            return subprocess.run(
                ["git", *argv], cwd=nomain, env=git_env,
                capture_output=True, text=True, check=True,
            ).stdout.strip()

        run_nomain("init", "-b", "feature")
        run_nomain("config", "user.email", "test@example.com")
        run_nomain("config", "user.name", "Test")
        (nomain / "scripts").mkdir()
        (nomain / "scripts/check-docs.sh").write_text("#!/usr/bin/env bash\nexit 0\n")
        (nomain / "scripts/check-docs.sh").chmod(0o755)
        (nomain / "scripts/validate-dag.py").write_text("import sys\nsys.exit(0)\n")
        (nomain / "scripts/test-gates.py").write_text("import sys\nsys.exit(0)\n")
        (nomain / "scripts/elish-pregate.py").write_text("# v1\n")
        (nomain / "docs").mkdir()
        (nomain / "docs/note.md").write_text("# v1\n")
        run_nomain("add", ".")
        run_nomain("commit", "-m", "init")
        (nomain / "scripts/elish-pregate.py").write_text("# v2\n")
        run_nomain("add", "scripts/elish-pregate.py")
        run_nomain("commit", "-m", "gate edit")
        (nomain / "docs/note.md").write_text("# v2\n")
        run_nomain("add", "docs/note.md")
        run_nomain("commit", "-m", "doc edit")
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", nomain, "--out", self.path / "t0-nomain.json",
            code=1, text="tier0_gate_script_guard",
        )

        # Every file in GATE_SCRIPTS (including test-gates.py, elish_win_hil.ps1, .agents/hooks.json, .codex/hooks.json)
        for gate_file in ("scripts/test-gates.py", "scripts/elish_win_hil.ps1", ".agents/hooks.json", ".codex/hooks.json"):
            with self.subTest(gate_file=gate_file):
                r, base_sha, _ = self._init_mini_repo(
                    f"gate-{gate_file.replace('/', '_').replace('.', '_')}",
                    changed_rel=gate_file,
                    initial_content="import sys\nsys.exit(0)\n" if gate_file.endswith(".py") else "# v1\n",
                    updated_content="import sys\n# edit\nsys.exit(0)\n" if gate_file.endswith(".py") else "# v2\n",
                )
                self.command(
                    PYTHON, SCRIPTS / "elish-pregate.py",
                    "--tier", "tier_0", "--repo-root", r, "--out", self.path / "t0-sub.json",
                    code=1, text="tier0_gate_script_guard",
                )

        # Untracked/porcelain -z file with space in docs passes; untracked hook file in subdir fails
        doc_repo, _, _ = self._init_mini_repo("porcelain-z-repo", changed_rel="docs/a b.md")
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", doc_repo, "--out", self.path / "t0-space.json",
            text="PREGATE_STATUS=PASS",
        )
        (doc_repo / ".agents").mkdir(exist_ok=True)
        (doc_repo / ".agents/hooks.json").write_text("{}\n")
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_0", "--repo-root", doc_repo, "--out", self.path / "t0-hook.json",
            code=1, text="tier0_gate_script_guard",
        )

    def test_tier1_gate_scripts_incremental_review(self):
        self.preflight()
        status_file = self.write_json("status.json", self.status)
        gate_repo, gate_base, gate_head = self._init_mini_repo(
            "t1-gate-repo",
            changed_rel="scripts/elish-pregate.py",
            initial_content="# g1\n",
            updated_content="# g2\n",
        )
        # Stage 3 tier_1 accepts scripts/elish-pregate.py and scripts/test-gates.py under gate_scripts
        s1_gs = json.loads(self.stage1_json.read_text())
        s1_gs["touch_surface"] = "gate_scripts"
        s1_gs_path = self.write_json("report-gs.json", s1_gs)
        self.stage3(
            "--diff-base", gate_base, "--repo-root", gate_repo,
            stage1=s1_gs_path, text="STAGE3_STATUS=PASS",
        )

        # pregate tier_1 gate_scripts mode without --candidate passes pre_review
        out_pre = self.path / "t1-gs-pre.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--status-json", status_file, "--out", out_pre,
            text="PREGATE_STATUS=PASS",
        )
        pre_data = json.loads(out_pre.read_text())
        self.assertTrue(pre_data["reviewer_required"])
        self.assertEqual(pre_data["review_mode"], "delta_diff")
        self.assertEqual(pre_data["recommended_model"], "auto/gpt-6.2-sol")
        self.assertEqual(pre_data["touch_surface"], "gate_scripts")
        self.assertEqual(pre_data["changed_paths"], ["scripts/elish-pregate.py"])
        self.assertEqual(pre_data["authoritative_base"], gate_base)
        self.assertEqual(pre_data["diff_range"], f"{gate_base}..HEAD")
        self.assertTrue(pre_data["status_ts"])
        self.assertEqual(pre_data["status_sha256"], hashlib.sha256(status_file.read_bytes()).hexdigest())

        # Stale 2-hour-old status snapshot must fail closed in gate_scripts mode (failed_step=status_age)
        stale_status = json.loads(json.dumps(self.status))
        stale_status["ts"] = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%MZ")
        stale_status_file = self.write_json("status-stale-2h.json", stale_status)
        out_stale_gs = self.path / "t1-gs-stale-status.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--max-status-age-sec", "60",
            "--status-json", stale_status_file, "--out", out_stale_gs,
            code=1, text="PREGATE_STATUS=FAIL",
        )
        self.assertEqual(json.loads(out_stale_gs.read_text())["failed_step"], "status_age")

        out_noverdict = self.path / "t1-gs-noverdict.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--status-json", status_file, "--out", out_noverdict,
            code=1, text="delta_verdict_input",
        )
        self.assertEqual(json.loads(out_noverdict.read_text())["failed_step"], "delta_verdict_input")

        # Verdict missing git_head or diff_range must fail
        stale_verdict = self.path / "delta-stale.md"
        stale_verdict.write_text("# Delta\nVERDICT: PASS (0 BLOCKs)\n")
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--delta-verdict", stale_verdict,
            "--status-json", status_file, "--out", self.path / "t1-gs-stale.json",
            code=1, text="must bind current git_head",
        )

        nomsg_verdict = self.path / "delta-nomsg.md"
        nomsg_verdict.write_text(
            f"# Delta Review\n- git_head: {gate_head}\n- diff_range: {gate_base}..HEAD\n\nVERDICT: PASS (0 BLOCKs)\n"
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--delta-verdict", nomsg_verdict,
            "--status-json", status_file, "--out", self.path / "t1-gs-nomsg.json",
            code=1, text="alma_review",
        )

        # JSON delta verdict enforces strict field equality (not substring match in arbitrary notes)
        spoof_json_verdict = self.write_json(
            "delta-spoof.json",
            {
                "verdict": "PASS",
                "blocks": 0,
                "git_head": "0" * 40,
                "diff_range": f"{gate_base}..HEAD",
                "notes": f"mentions {gate_head} in prose",
            },
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--delta-verdict", spoof_json_verdict,
            "--status-json", status_file, "--out", self.path / "t1-gs-json-spoof.json",
            code=1, text="must bind current git_head",
        )
        bad_range_json_verdict = self.write_json(
            "delta-bad-range.json",
            {
                "verdict": "PASS",
                "blocks": 0,
                "git_head": gate_head,
                "diff_range": f"{'0' * 40}..HEAD",
                "notes": f"mentions {gate_base}..HEAD",
            },
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--delta-verdict", bad_range_json_verdict,
            "--status-json", status_file, "--out", self.path / "t1-gs-json-badrange.json",
            code=1, text="must bind diff_range",
        )
        valid_json_verdict = self.write_json(
            "delta-valid.json",
            {
                "verdict": "PASS",
                "blocks": 0,
                "git_head": gate_head,
                "diff_range": f"{gate_base}..HEAD",
                "artifacts": {},
                "tier": "tier_1",
            },
        )
        out_json_post = self.path / "t1-gs-json-post.json"
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--delta-verdict", valid_json_verdict,
            "--status-json", status_file, "--out", out_json_post,
            code=1, text="alma_review",
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_boot",
            "--repo-root", gate_repo, "--diff-base", gate_base,
            "--delta-verdict", valid_json_verdict,
            "--alma-lead", "alma:release-lead", "--alma-review-thread", "alma:release-lead",
            "--status-json", status_file, "--out", out_json_post,
            code=1, text="independent --alma-review-thread",
        )
        self.assertEqual(json.loads(out_json_post.read_text())["failed_step"], "alma_review")

        # gate_scripts pre_review rejects narrowing --diff-base past merge-base main HEAD
        branch_repo = self.path / "t1-gs-branch"
        branch_repo.mkdir()
        git_env = {**os.environ, "DEVELOPER_DIR": "/Library/Developer/CommandLineTools"}
        def run_br(*argv):
            return subprocess.run(["git", *argv], cwd=branch_repo, env=git_env, capture_output=True, text=True, check=True).stdout.strip()
        run_br("init", "-b", "main")
        run_br("config", "user.email", "t@e.com")
        run_br("config", "user.name", "T")
        (branch_repo / "scripts").mkdir()
        (branch_repo / "scripts/elish-pregate.py").write_text("# v1\n")
        run_br("add", ".")
        run_br("commit", "-m", "init")
        run_br("checkout", "-b", "feat")
        (branch_repo / "scripts/elish-pregate.py").write_text("# v2\n")
        run_br("add", ".")
        run_br("commit", "-m", "c1")
        mid_sha = run_br("rev-parse", "HEAD")
        (branch_repo / "scripts/elish-pregate.py").write_text("# v3\n")
        run_br("add", ".")
        run_br("commit", "-m", "c2")
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review",
            "--repo-root", branch_repo, "--diff-base", mid_sha,
            "--status-json", status_file, "--out", self.path / "t1-gs-narrow.json",
            code=1, text="narrows scan past authoritative baseline",
        )

        # Co-edited .md files under .agents/skills/ pass tier_1 gate_scripts; non-.md files under .agents/skills/ fail
        skill_md_repo, skill_md_base, _ = self._init_mini_repo(
            "skill-md-repo", changed_rel=".agents/skills/ipados-use/SKILL.md",
        )
        self.stage3(
            "--diff-base", skill_md_base, "--repo-root", skill_md_repo,
            stage1=s1_gs_path, text="STAGE3_STATUS=PASS",
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review",
            "--repo-root", skill_md_repo, "--diff-base", skill_md_base,
            "--status-json", status_file, "--out", self.path / "t1-skill-md-pass.json",
            text="PREGATE_STATUS=PASS",
        )
        skill_py_repo, skill_py_base, _ = self._init_mini_repo(
            "skill-py-repo", changed_rel=".agents/skills/evil.py",
        )
        self.stage3(
            "--diff-base", skill_py_base, "--repo-root", skill_py_repo,
            stage1=s1_gs_path, code=1, text="rejects changed path",
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review",
            "--repo-root", skill_py_repo, "--diff-base", skill_py_base,
            "--status-json", status_file, "--out", self.path / "t1-skill-py-fail.json",
            code=1, text="gate_scripts_scope",
        )

        # Non-allowed kernel path like kernel/core/kern_power.c must still fail in both tools
        kern_repo, kern_base, _ = self._init_mini_repo("kern-power-repo", changed_rel="kernel/core/kern_power.c")
        self.stage3(
            "--diff-base", kern_base, "--repo-root", kern_repo,
            stage1=s1_gs_path, code=1, text="rejects changed path",
        )
        self.command(
            PYTHON, SCRIPTS / "elish-pregate.py",
            "--tier", "tier_1", "--phase", "pre_review",
            "--repo-root", kern_repo, "--diff-base", kern_base,
            "--status-json", status_file, "--out", self.path / "t1-kern-fail.json",
            code=1, text="PREGATE_STATUS=FAIL",
        )

    def test_independent_review_receipts(self):
        pregate = runpy.run_path(str(SCRIPTS / "elish-pregate.py"))
        failure = pregate["PregateFailure"]
        lead = "alma:release-lead"
        review = "herdr:hc:t10"
        binding = {
            "tier": "tier_1",
            "git_head": "a" * 40,
            "diff_range": f"{'b' * 40}..{'a' * 40}",
            "diff_sha256": "c" * 64,
            "artifacts": {},
        }
        request_text = f"ELISH_REVIEW_BINDING={json.dumps(binding)}\nReview the frozen diff."
        request_file = self.path / "review-request.md"
        request_file.write_text(request_text + "\n", encoding="utf-8")
        request_sha256 = hashlib.sha256(request_text.encode("utf-8")).hexdigest()
        payload = binding | {"verdict": "PASS", "blocks": 0, "findings": []}
        original = json.dumps(payload, indent=2) + "\n"
        latest = json.dumps(payload | {"findings": ["Checked the clarification."]}, indent=2) + "\n"
        verdict_file = self.path / "review.json"
        verdict_file.write_bytes(latest.encode("utf-8"))
        digest = hashlib.sha256(verdict_file.read_bytes()).hexdigest()
        child = {
            "ref": review, "kind": "herdr", "agent": "codex", "origin": "spawn",
            "state": "done", "title": "Release review",
        }
        status = {"lead": {"ref": lead}, "children": [child]}
        self.assertEqual(pregate["_alma_review_child"](status, lead, review), child)
        dispatch = {
            "lead": lead, "thread_ref": review, "title": child["title"],
            "session_id": "session-1", "request_id": "request", "request_sha256": request_sha256,
            "created_at": 1796826000000,
        }
        dispatch_file = self.write_json("review-dispatch.json", dispatch)
        self.assertEqual(pregate["_load_review_dispatch"](dispatch_file, lead, review), dispatch)
        args = Namespace(
            alma_lead=lead, alma_review_thread=review, stage2_verdict=verdict_file,
            review_dispatch=dispatch_file, review_request=request_file,
        )
        self.assertEqual(pregate["_require_alma_review"](args), review)
        pregate["_check_herdr_session"]("session-1", "session-1")
        with self.assertRaisesRegex(ValueError, "session does not match"):
            pregate["_check_herdr_session"]("other-session", "session-1")
        pregate["_check_review_freshness"](
            {"time": "2026-12-09T14:20:00.000Z"}, 1796826000000
        )
        with self.assertRaisesRegex(failure, "predates or postdates the dispatch"):
            pregate["_check_review_freshness"](
                {"time": "2026-12-09T13:00:00.000Z"}, 1796826000000
            )

        turns = [
            {"id": "request", "kind": "user", "text": request_text},
            {"id": "first", "kind": "assistant", "text": original},
            {"id": "follow-up", "kind": "user", "text": "Please clarify the result."},
            {"id": "typo", "kind": "assistant", "text": '{"verdict": "PASS",'},
            {"id": "format-request", "kind": "user", "text": "Please fix the JSON formatting."},
            {"id": "latest", "kind": "assistant", "text": f"```json\n{latest}```"},
        ]
        for history, selected_id, expected_digest in (
            (turns[:2], "first", hashlib.sha256(original.encode()).hexdigest()),
            (turns, "latest", digest),
            ([*turns[:-1], {"id": "latest", "kind": "assistant", "text": f"```json\n{latest}```\n\n"}], "latest", digest),
        ):
            with self.subTest(codex_message=selected_id):
                request_id, prompt, replies = pregate["_herdr_review_record"](history, request_file, "request")
                self.assertEqual(request_id, "request")
                self.assertEqual(
                    pregate["_alma_verdict_reply"](prompt, replies, binding, expected_digest), selected_id
                )

        native_id = "review-thread"
        native_messages = []
        for row in turns:
            role = row["kind"]
            metadata = {"versionCount": 1}
            if not native_messages:
                metadata.update(fromThreadId="release-lead", source="thread-send", automated=True)
            if role == "assistant":
                metadata.update(turnEndReason="stop", usage={})
            native_messages.append({
                "id": row["id"],
                "parentId": native_messages[-1]["id"] if native_messages else None,
                "threadId": native_id,
                "message": {"role": role, "parts": [{"type": "text", "text": row["text"]}]},
                "metadata": metadata,
            })
        native = {"id": native_id, "isGenerating": False, "messages": native_messages}
        native_child = child | {"ref": f"alma:{native_id}", "kind": "alma", "agent": "alma"}
        native_status = status | {"children": [native_child]}
        self.assertEqual(pregate["_alma_review_child"](native_status, lead, native_child["ref"]), native_child)
        _, prompt, replies = pregate["_alma_review_turns"](lead, native_id, native)
        self.assertEqual(pregate["_alma_verdict_reply"](prompt, replies, binding, digest), "latest")
        with self.assertRaisesRegex(ValueError, "completed final reply"):
            pregate["_herdr_review_record"](turns[:-1], request_file, "request")

        replacement = turns.copy()
        replacement[0] = {"id": "request", "kind": "user", "text": "A different review request."}
        for rejected_history, expected_request, expected_error in (
            (turns, "other-request", "first request differs"),
            (replacement, "request", "does not match the dispatched review request"),
        ):
            with self.subTest(expected_request=expected_request):
                with self.assertRaisesRegex(ValueError, expected_error):
                    pregate["_herdr_review_record"](rejected_history, request_file, expected_request)
        for rejected_dispatch in (
            dispatch | {"lead": "alma:other-lead"},
            dispatch | {"thread_ref": "herdr:other-pane"},
            dispatch | {"session_id": ""},
            dispatch | {"created_at": 0},
        ):
            with self.subTest(dispatch=rejected_dispatch), self.assertRaises(failure) as rejected:
                pregate["_load_review_dispatch"](self.write_json("bad-dispatch.json", rejected_dispatch), lead, review)
            self.assertEqual(rejected.exception.code, 1)
        missing_dispatch = Namespace(
            alma_lead=lead, alma_review_thread=review, stage2_verdict=verdict_file,
            review_dispatch=None, review_request=request_file,
        )
        with self.assertRaises(failure) as rejected:
            pregate["_require_alma_review"](missing_dispatch)
        self.assertEqual(rejected.exception.code, 1)
        mismatched_request = Namespace(
            alma_lead=lead, alma_review_thread=review, stage2_verdict=verdict_file,
            review_dispatch=self.write_json("stale-dispatch.json", dispatch | {"request_sha256": "e" * 64}),
            review_request=request_file,
        )
        with self.assertRaisesRegex(failure, "differs from the dispatch receipt") as rejected:
            pregate["_require_alma_review"](mismatched_request)
        self.assertEqual(rejected.exception.code, 1)

        for rejected_status in (
            status | {"lead": {"ref": "alma:other-lead"}},
            status | {"children": [child | {"origin": "attach"}]},
            status | {"children": [child | {"agent": "pi"}]},
            status | {"children": [child | {"state": "working"}]},
        ):
            with self.subTest(status=rejected_status), self.assertRaises(failure) as rejected:
                pregate["_alma_review_child"](rejected_status, lead, review)
            self.assertEqual(rejected.exception.code, 1)

        old_digest = hashlib.sha256(original.encode()).hexdigest()
        reserialized = hashlib.sha256(json.dumps(json.loads(latest)).encode()).hexdigest()
        old_binding = binding | {"diff_sha256": "d" * 64}
        blocked = json.dumps(payload | {"verdict": "BLOCK", "blocks": 1})
        stale = json.dumps(payload | old_binding)
        for rejected_prompt, rejected_replies, rejected_digest in (
            (f"ELISH_REVIEW_BINDING={json.dumps(old_binding)}", replies, digest),
            (prompt, [*replies, ("latest-block", blocked)], digest),
            (prompt, [*replies, ("stale", stale)], digest),
            (prompt, replies, old_digest),
            (prompt, replies, reserialized),
        ):
            with self.subTest(reply=rejected_replies[-1][0], digest=rejected_digest):
                with self.assertRaises(failure) as rejected:
                    pregate["_alma_verdict_reply"](rejected_prompt, rejected_replies, binding, rejected_digest)
                self.assertEqual(rejected.exception.code, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
