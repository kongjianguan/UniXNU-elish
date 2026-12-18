param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]{1,64}\z')][string]$Run,
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9_-]{1,64}\z')][string]$AttemptId,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}\z')][string]$ExpectedSha256,
    [Parameter(Mandatory)][ValidateRange(60, 900)][int]$MaxSeconds,
    [switch]$LocalOnly
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($LocalOnly) { [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false) }
if ($PSVersionTable.PSEdition -ne 'Core' -or $PSVersionTable.PSVersion -lt [version]'7.4') {
    throw 'Windows HIL requires PowerShell 7.4 or newer'
}
if ($Run -match '\.$|^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(\.|$)|^hil(-staging)?\.lock$|^hil\.owner\.json$') {
    throw "Invalid HIL run identifier: $Run"
}
if ($AttemptId -match '^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$') {
    throw "Invalid HIL attempt identifier: $AttemptId"
}

$stagingRoot = 'C:\hil-staging'
$runsRoot = 'C:\hil-runs'
$stageRun = Join-Path $stagingRoot $Run
$outputRun = Join-Path $runsRoot $Run
$staging = Join-Path $stageRun $AttemptId
$outDir = Join-Path $outputRun $AttemptId
$stageImg = Join-Path $staging 'candidate.img'
$uploadPath = Join-Path $staging 'upload.part'
$metadata = Join-Path $outDir 'run-meta.txt'
$bootLock = Join-Path $runsRoot 'hil.lock'
$stagingLock = Join-Path $runsRoot 'hil-staging.lock'
$ownerPath = Join-Path $runsRoot 'hil.owner.json'
$serial = '551038f4'
$watchdog = 'D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1'
$watchdogSha256 = 'E7CA2090F20A904D90768EE6D490FAC6A545E56DE1590FB8BC599C495FAA8A36'
$fastboot = 'D:\devv\platform-tools-latest-windows\platform-tools\fastboot.exe'
$processStartUtc = (Get-Process -Id $PID).StartTime.ToUniversalTime().ToString('o')

Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class ElishHilPath {
    private const uint ReadAttributes = 0x80;
    private const uint GenericRead = 0x80000000;
    private const uint GenericWrite = 0x40000000;
    private const uint DeleteAccess = 0x10000;
    private const uint OpenReparsePoint = 0x00200000;
    private const uint BackupSemantics = 0x02000000;

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFile(
        string path, uint access, FileShare share, IntPtr security,
        FileMode mode, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetFileInformationByHandle(
        SafeFileHandle handle, out BY_HANDLE_FILE_INFORMATION info);

    [StructLayout(LayoutKind.Sequential)]
    public struct BY_HANDLE_FILE_INFORMATION {
        public FileAttributes Attributes;
        public System.Runtime.InteropServices.ComTypes.FILETIME CreationTime, LastAccessTime, LastWriteTime;
        public uint VolumeSerialNumber, FileSizeHigh, FileSizeLow, NumberOfLinks, FileIndexHigh, FileIndexLow;

        public DateTime LastWriteTimeUtc {
            get {
                return DateTime.FromFileTimeUtc(((long)LastWriteTime.dwHighDateTime << 32) |
                    (uint)LastWriteTime.dwLowDateTime);
            }
        }

        public string Identity {
            get { return String.Format("{0:x8}:{1:x8}{2:x8}", VolumeSerialNumber, FileIndexHigh, FileIndexLow); }
        }
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateDirectory(string path, IntPtr security);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetFileInformationByHandle(
        SafeFileHandle handle, int infoClass, ref byte info, uint size);

    public static SafeFileHandle CreateNewDirectory(string path) {
        if (!CreateDirectory(path, IntPtr.Zero))
            throw new Win32Exception(Marshal.GetLastWin32Error(), path);
        return OpenDirectory(path);
    }

    public static SafeFileHandle OpenDirectory(string path) {
        return Open(path, ReadAttributes, FileAttributes.Directory, false);
    }

    public static SafeFileHandle FindDirectory(string path) {
        return Open(path, ReadAttributes, FileAttributes.Directory, true);
    }

    public static FileStream OpenRead(string path) {
        return new FileStream(Open(path, GenericRead, 0, false), FileAccess.Read);
    }

    public static FileStream OpenReadHold(string path) {
        return new FileStream(Open(path, GenericRead, 0, false, FileShare.Read), FileAccess.Read);
    }

    public static FileStream CreateNewFile(string path) {
        SafeFileHandle handle = Open(path, GenericWrite | ReadAttributes, 0, false, FileShare.None, FileMode.CreateNew);
        return new FileStream(handle, FileAccess.Write);
    }

    public static SafeFileHandle FindForDelete(string path) {
        return Open(path, ReadAttributes | DeleteAccess, 0, true, FileShare.None);
    }

    public static FileStream FindLockForDelete(string path) {
        SafeFileHandle handle = Open(path, GenericRead | DeleteAccess, 0, true, FileShare.None);
        return handle == null ? null : new FileStream(handle, FileAccess.Read);
    }

    public static FileStream FindRead(string path) {
        SafeFileHandle handle = Open(path, GenericRead, 0, true);
        return handle == null ? null : new FileStream(handle, FileAccess.Read);
    }

    public static BY_HANDLE_FILE_INFORMATION Inspect(SafeFileHandle handle) {
        BY_HANDLE_FILE_INFORMATION info;
        if (!GetFileInformationByHandle(handle, out info))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        return info;
    }

    public static void AssertIdentity(SafeFileHandle handle, string identity) {
        var info = Inspect(handle);
        if ((info.Attributes & FileAttributes.ReparsePoint) != 0 ||
            ((info.Attributes & FileAttributes.Directory) == 0 && info.NumberOfLinks != 1) ||
            String.IsNullOrEmpty(identity) || info.Identity != identity)
            throw new IOException("HIL path file identity changed");
    }

    public static void Delete(SafeFileHandle handle, string identity) {
        AssertIdentity(handle, identity);
        const int FileDispositionInfo = 4;
        byte deleteFile = 1;
        if (!SetFileInformationByHandle(handle, FileDispositionInfo, ref deleteFile, 1))
            throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    public static void DeleteDirectory(string path, string identity) {
        using (SafeFileHandle handle = Open(path, ReadAttributes | DeleteAccess, FileAttributes.Directory, false, FileShare.None))
            Delete(handle, identity);
    }

    private static SafeFileHandle Open(string path, uint access, FileAttributes type, bool allowMissing,
                                       FileShare share = FileShare.Read, FileMode mode = FileMode.Open) {
        SafeFileHandle handle = CreateFile(path, access, share, IntPtr.Zero,
            mode, OpenReparsePoint | BackupSemantics, IntPtr.Zero);
        if (handle.IsInvalid) {
            int error = Marshal.GetLastWin32Error();
            handle.Dispose();
            if (allowMissing && (error == 2 || error == 3))
                return null;
            throw new Win32Exception(error, path);
        }
        try {
            var info = Inspect(handle);
            if ((info.Attributes & (FileAttributes.ReparsePoint | FileAttributes.Directory)) != type ||
                (type == 0 && info.NumberOfLinks != 1))
                throw new IOException("Unexpected HIL path or hardlink: " + path);
            return handle;
        } catch {
            handle.Dispose();
            throw;
        }
    }
}
'@

function Read-HilText($Stream) {
    $reader = [IO.StreamReader]::new($Stream, [Text.Encoding]::UTF8, $true, 1024, $true)
    try { $reader.ReadToEnd() } finally { $reader.Dispose() }
}

function Write-HilOwner($Phase) {
    $temporary = Join-Path $runsRoot ('.hil-owner-' + [guid]::NewGuid().ToString('N') + '.tmp')
    $value = @{
        run = $Run; phase = $Phase; attempt_id = $AttemptId
        directory_identity = $directoryIdentity; image_identity = $imageIdentity; upload_identity = $uploadIdentity
        pid = $PID; process_start_utc = $processStartUtc
    } | ConvertTo-Json -Compress
    try {
        [IO.File]::WriteAllText($temporary, $value)
        if (Test-Path -LiteralPath $ownerPath) {
            [IO.File]::Replace($temporary, $ownerPath, [NullString]::Value)
        } else {
            [IO.File]::Move($temporary, $ownerPath)
        }
    } finally {
        [IO.File]::Delete($temporary)
    }
}

function Get-HilOwnerIdentity {
    $stream = [ElishHilPath]::FindRead($ownerPath)
    if ($null -eq $stream) { throw 'HIL owner record disappeared' }
    try { [ElishHilPath]::Inspect($stream.SafeFileHandle).Identity }
    finally { $stream.Dispose() }
}

function Get-HilSha256($Stream) {
    $Stream.Position = 0
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash($Stream)).Replace('-', '') }
    finally { $sha.Dispose(); $Stream.Position = 0 }
}

function Assert-FastbootDevice {
    $devices = & $fastboot devices
    if ($LASTEXITCODE -ne 0 -or ($LocalOnly -and @($devices).Count -ne 1) -or -not ($devices -cmatch "^$serial\s+fastboot(\s|$)")) {
        throw "Device $serial was not confirmed in Fastboot"
    }
}

function Invoke-HilWatchdog($Watchdog, [string[]]$Arguments, [int]$TimeoutSeconds) {
    $runnerProcess = [Diagnostics.Process]::new()
    $deadline = [Threading.CancellationTokenSource]::new([TimeSpan]::FromSeconds($TimeoutSeconds))
    try {
        $startInfo = $runnerProcess.StartInfo
        $startInfo.FileName = Join-Path $PSHOME 'pwsh.exe'
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        foreach ($argument in @('-NoProfile', '-NonInteractive', '-File', $Watchdog) + $Arguments) {
            $startInfo.ArgumentList.Add($argument)
        }
        if (-not $runnerProcess.Start()) { throw 'HIL watchdog process did not start' }

        $stdout = $runnerProcess.StandardOutput.ReadToEndAsync()
        $stderr = $runnerProcess.StandardError.ReadToEndAsync()
        $exited = $runnerProcess.WaitForExitAsync($deadline.Token)
        try {
            $all = [Threading.Tasks.Task]::WhenAll([Threading.Tasks.Task[]]@($stdout, $stderr, $exited))
            $all.WaitAsync($deadline.Token).GetAwaiter().GetResult()
        } catch [OperationCanceledException] {
            if (-not $runnerProcess.HasExited) {
                $runnerProcess.Kill($true)
                [void]$runnerProcess.WaitForExit(5000)
            }
            throw "HIL watchdog output or process exceeded the ${TimeoutSeconds}s deadline"
        }
        [Console]::Out.Write($stdout.Result)
        [Console]::Error.Write($stderr.Result)
        return @{ ExitCode = $runnerProcess.ExitCode; Lines = $stdout.Result -split '\r?\n' }
    } finally {
        $deadline.Dispose()
        $runnerProcess.Dispose()
    }
}

function Assert-HilDeviceLockReleased {
    try {
        [void][IO.File]::GetAttributes($bootLock)
    } catch [IO.FileNotFoundException] {
        return
    }
    throw "HIL watchdog exited 0 but device lock remains: $bootLock"
}

function Read-HilSummary($Lines, [switch]$FromRunner) {
    $fields = @('serial', 'image', 'port', 'total_bytes', 'elapsed_sec', 'fastboot_back')
    $summary = @{}
    if ($FromRunner) {
        $marker = [Array]::IndexOf([string[]]$Lines, '---SUMMARY---')
        if ($marker -lt 0) { throw 'HIL runner stdout omitted ---SUMMARY---' }
        $Lines = @($Lines | Select-Object -Skip ($marker + 1))
    }
    foreach ($line in $Lines) {
        if ($FromRunner -and ($line -ceq '' -or $line -cmatch '^(?:\[[^\]]+\] )?\[hil-lock\](?: |$)')) { break }
        if ($line -ceq '') { continue }
        if ($line -cnotmatch '\A([a-z_]+)=(.*)\z' -or $Matches[1] -cnotin $fields -or
            $summary.ContainsKey($Matches[1])) {
            throw 'Invalid or duplicate HIL summary field'
        }
        $summary[$Matches[1]] = $Matches[2]
    }
    if ($summary.Count -ne $fields.Count -or $summary.serial -cne $serial -or $summary.image -cne $stageImg -or
        $summary.port -cnotmatch '\A(?:COM[0-9]+)?\z' -or
        $summary.total_bytes -cnotmatch '\A[0-9]+\z' -or $summary.elapsed_sec -cnotmatch '\A[0-9]+\z' -or
        $summary.fastboot_back -cne 'True') {
        throw 'HIL summary did not confirm this candidate and fastboot return'
    }
    return $summary
}

function Assert-FastbootReturn($RunnerExit, $RunStartUtc, $RunEndUtc, $RunnerSummary) {
    if ($RunnerExit -ne 0) {
        throw "HIL runner exited $RunnerExit"
    }
    Assert-HilDeviceLockReleased
    $reported = Read-HilSummary $RunnerSummary -FromRunner
    $stream = [ElishHilPath]::OpenRead($metadata)
    try {
        $written = [ElishHilPath]::Inspect($stream.SafeFileHandle).LastWriteTimeUtc
        if ($written -lt $RunStartUtc -or $written -gt $RunEndUtc) {
            throw 'HIL run metadata timestamp is outside the runner interval'
        }
        $recorded = Read-HilSummary ((Read-HilText $stream) -split '\r?\n')
        foreach ($key in $reported.Keys) {
            if ($reported[$key] -cne $recorded[$key]) {
                throw "HIL stdout and run metadata disagree on $key"
            }
        }
    } finally {
        $stream.Dispose()
    }
    Assert-FastbootDevice
}

function Open-OwnedFileForDelete($Path, $Identity, [switch]$UnboundAttemptFile) {
    $handle = [ElishHilPath]::FindForDelete($Path)
    if ($null -ne $handle) {
        try {
            if (-not $Identity -and $UnboundAttemptFile) {
                $Identity = [ElishHilPath]::Inspect($handle).Identity
            }
            [ElishHilPath]::AssertIdentity($handle, $Identity)
        }
        catch {
            $handle.Dispose()
            throw
        }
    }
    if ($null -ne $handle) { return @{ Handle = $handle; Identity = $Identity } }
}

function Remove-HilFile($Path, $Identity) {
    $file = Open-OwnedFileForDelete $Path $Identity
    if ($null -ne $file) {
        try { [ElishHilPath]::Delete($file.Handle, $file.Identity) }
        finally { $file.Handle.Dispose() }
    }
}

function Remove-EmptyHilDirectory($Path, $Handle) {
    try {
        $identity = [ElishHilPath]::Inspect($Handle).Identity
        $empty = -not (Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1)
    } finally {
        $Handle.Dispose()
    }
    if ($empty) { [ElishHilPath]::DeleteDirectory($Path, $identity) }
}

function Remove-HilAttempt($Directory, $Handle, $DirectoryIdentity, $ImageIdentity, $UploadIdentity, [switch]$Recovering) {
    $image = $upload = $null
    try {
        [ElishHilPath]::AssertIdentity($Handle, $DirectoryIdentity)
        $imagePath = Join-Path $Directory 'candidate.img'
        $image = Open-OwnedFileForDelete $imagePath $ImageIdentity -UnboundAttemptFile
        $upload = Open-OwnedFileForDelete (Join-Path $Directory 'upload.part') $UploadIdentity -UnboundAttemptFile
        if ($Recovering) {
            Clear-StaleDeviceLock $imagePath
            Assert-FastbootDevice
        }
        if ($null -ne $image) { [ElishHilPath]::Delete($image.Handle, $image.Identity) }
        if ($null -ne $upload) { [ElishHilPath]::Delete($upload.Handle, $upload.Identity) }
    } finally {
        if ($null -ne $upload) { $upload.Handle.Dispose() }
        if ($null -ne $image) { $image.Handle.Dispose() }
        $Handle.Dispose()
    }
    [ElishHilPath]::DeleteDirectory($Directory, $DirectoryIdentity)
}

function Test-ActiveDeviceProcess($LockPid, $LockStartUtc) {
    $processes = @(Get-CimInstance Win32_Process -ErrorAction Stop)
    $holder = $processes | Where-Object ProcessId -eq $LockPid
    $process = if ($LockPid) { Get-Process -Id $LockPid -ErrorAction SilentlyContinue }
    if ($process) {
        $started = $process.StartTime.ToUniversalTime()
        if ([Math]::Abs(($started - $LockStartUtc).TotalSeconds) -lt 1) {
            if (-not $holder -or -not $holder.CreationDate -or
                [Math]::Abs(($holder.CreationDate.ToUniversalTime() - $started).TotalSeconds) -ge 1 -or
                $holder.Name -notmatch '^(pwsh|powershell)\.exe$' -or
                -not $holder.CommandLine) {
                throw 'HIL watchdog PID provenance unavailable'
            }
            if ($holder.CommandLine -match '(?i)run_win_hil\.ps1\b') { return $true }
        }
    }
    return [bool]($processes | Where-Object {
        $_.Name -ieq 'fastboot.exe' -or
        ($_.Name -match '^(pwsh|powershell)\.exe$' -and $_.CommandLine -match '(?i)run_win_hil\.ps1\b')
    } | Select-Object -First 1)
}

function Clear-StaleDeviceLock($PriorImage) {
    $lockStream = [ElishHilPath]::FindLockForDelete($bootLock)
    if ($null -eq $lockStream) {
        return
    }
    try {
        $raw = Read-HilText $lockStream
        if (-not $PriorImage -or $raw -notmatch '\Apid=([1-9][0-9]{0,9}) image=(\S+) start=(\S+)\r?\n\z' -or
            $Matches[2] -ine $PriorImage) {
            throw 'HIL watchdog lock is busy or has unverified ownership'
        }
        $lockPid = [long]$Matches[1]
        $lockStartUtc = [datetimeoffset]::Parse($Matches[3], [Globalization.CultureInfo]::InvariantCulture).UtcDateTime
        if (Test-ActiveDeviceProcess $lockPid $lockStartUtc) {
            throw 'HIL watchdog lock is busy (active process)'
        }
        Assert-FastbootDevice
        $lockStream.Position = 0
        if ((Read-HilText $lockStream) -cne $raw) { throw 'HIL watchdog lock text changed' }
        $identity = [ElishHilPath]::Inspect($lockStream.SafeFileHandle).Identity
        [ElishHilPath]::Delete($lockStream.SafeFileHandle, $identity)
    } finally {
        $lockStream.Dispose()
    }
}

$stagingRootHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($stagingRoot).FullName)
try {
    $runsRootHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($runsRoot).FullName)
    try {
        $reservation = [IO.FileStream]::new($stagingLock, [IO.FileMode]::CreateNew, [IO.FileAccess]::ReadWrite,
            [IO.FileShare]::Read, 4096, [IO.FileOptions]::DeleteOnClose)
        try {
            $reservationBytes = [Text.Encoding]::UTF8.GetBytes("pid=$PID process_start_utc=$processStartUtc`n")
            $reservation.Write($reservationBytes, 0, $reservationBytes.Length)
            $reservation.Flush($true)
            $prior = $ownerStream = $null
            $priorDirectory = $priorImage = $null
            $ownerIdentity = $null
            $ownerStream = [ElishHilPath]::FindRead($ownerPath)
            if ($null -ne $ownerStream) {
                try {
                    if ($LocalOnly) { throw 'Local HIL cannot take over a prior reservation' }
                    $ownerIdentity = [ElishHilPath]::Inspect($ownerStream.SafeFileHandle).Identity
                    $prior = Read-HilText $ownerStream | ConvertFrom-Json
                } finally { $ownerStream.Dispose() }
                if ($prior.run -ine $Run -or
                    $prior.phase -cnotin @('transfer', 'aborted_pre_boot', 'runner', 'preserved_unverified') -or
                    $prior.attempt_id -cnotmatch '^[A-Za-z0-9_-]{1,64}\z' -or
                    $prior.attempt_id -match '^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$' -or
                    $prior.attempt_id -ieq $AttemptId -or
                    $prior.directory_identity -cnotmatch '^[0-9a-f]{8}:[0-9a-f]{16}\z' -or
                    ($prior.image_identity -and $prior.image_identity -cnotmatch '^[0-9a-f]{8}:[0-9a-f]{16}\z') -or
                    ($prior.upload_identity -and $prior.upload_identity -cnotmatch '^[0-9a-f]{8}:[0-9a-f]{16}\z')) {
                    throw 'HIL recovery belongs to a different run or has invalid ownership data'
                }
                if ($prior.phase -cin @('runner', 'preserved_unverified')) {
                    throw 'HIL runner candidate requires manual disposition'
                }
                $priorDirectory = Join-Path (Join-Path $stagingRoot $prior.run) $prior.attempt_id
                $priorImage = Join-Path $priorDirectory 'candidate.img'
            }
            $foreignStaging = @(Get-ChildItem -LiteralPath $stagingRoot -Recurse -Force -File -Filter '*.img' |
                Where-Object { $_.FullName -ine $priorImage })
            if ($foreignStaging) { throw 'HIL staging directory is dirty' }
            if ($LocalOnly -and ($MaxSeconds -ne 900 -or (Test-Path -LiteralPath $stageRun) -or
                (Test-Path -LiteralPath $outputRun) -or (Test-Path -LiteralPath $bootLock))) {
                throw 'Local HIL requires a fresh run and free device'
            }

            $stageRunHandle = $outputRunHandle = $outHandle = $stageHandle = $readHold = $uploadStream = $writeHandle = $null
            $directoryIdentity = $imageIdentity = $uploadIdentity = $null
            $keepCandidate = $false
            $runnerStarted = $false
            try {
                $stageRunHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($stageRun).FullName)
                $outputRunHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($outputRun).FullName)
                if ($null -ne $prior) {
                    $priorHandle = [ElishHilPath]::FindDirectory($priorDirectory)
                    if ($null -ne $priorHandle) {
                        Remove-HilAttempt $priorDirectory $priorHandle $prior.directory_identity `
                            $prior.image_identity $prior.upload_identity -Recovering
                    } else {
                        Clear-StaleDeviceLock $priorImage
                        Assert-FastbootDevice
                    }
                    Remove-HilFile $ownerPath $ownerIdentity
                    $ownerIdentity = $null
                }
                $stageHandle = [ElishHilPath]::CreateNewDirectory($staging)
                $directoryIdentity = [ElishHilPath]::Inspect($stageHandle).Identity
                $outHandle = [ElishHilPath]::CreateNewDirectory($outDir)
                Write-HilOwner 'transfer'
                $ownerIdentity = Get-HilOwnerIdentity
                [Console]::WriteLine("HIL_READY $Run $AttemptId")
                $control = [Console]::ReadLine()
                if ($null -eq $control -or $control -ceq 'ABORT') {
                    throw 'HIL transfer aborted'
                }
                if ($control -cne 'RUN') { throw 'Invalid HIL control command' }

                $uploadStream = [ElishHilPath]::OpenRead($uploadPath)
                $uploadIdentity = [ElishHilPath]::Inspect($uploadStream.SafeFileHandle).Identity
                $writeHandle = [ElishHilPath]::CreateNewFile($stageImg)
                $imageIdentity = [ElishHilPath]::Inspect($writeHandle.SafeFileHandle).Identity
                Write-HilOwner 'transfer'
                $ownerIdentity = Get-HilOwnerIdentity
                $uploadStream.CopyTo($writeHandle)
                $writeHandle.Flush($true)
                $writeHandle.Dispose()
                $writeHandle = $null
                $readHold = [ElishHilPath]::OpenReadHold($stageImg)
                [ElishHilPath]::AssertIdentity($readHold.SafeFileHandle, $imageIdentity)
                if ((Get-HilSha256 $readHold) -ine $ExpectedSha256) {
                    throw 'HIL image SHA-256 mismatch after exclusive copy'
                }
                $uploadStream.Dispose()
                $uploadStream = $null
                Remove-HilFile $uploadPath $uploadIdentity
                if (Get-ChildItem -LiteralPath $outDir -Force | Select-Object -First 1) {
                    throw "HIL runner output directory is not empty: $outDir"
                }
                if (Test-Path -LiteralPath $bootLock) { throw 'HIL watchdog lock is busy' }
                $watchdogHash = (Get-FileHash -LiteralPath $watchdog -Algorithm SHA256 -ErrorAction Stop).Hash
                if ($watchdogHash -cne $watchdogSha256) { throw 'HIL watchdog SHA-256 mismatch' }
                if ($LocalOnly) {
                    Assert-FastbootDevice
                    $ports = @(Get-PnpDevice -PresentOnly -InstanceId 'USB\VID_18D1&PID_D00D\551038F4')
                    $product = & $fastboot -s $serial getvar product 2>&1 | Out-String
                    if ($ports.Count -ne 1 -or $ports[0].Status -ne 'OK' -or $LASTEXITCODE -ne 0 -or
                        $product -cnotmatch '(?m)^product:\s*elish\s*$') { throw 'Unexpected device' }
                }
                Write-HilOwner 'runner'
                $ownerIdentity = Get-HilOwnerIdentity
                $keepCandidate = $true
                $runnerStarted = $true
                $runStartUtc = [DateTime]::UtcNow
                $captureSeconds = if ($LocalOnly) { $MaxSeconds + 60 } else { $MaxSeconds }
                $runnerArguments = @('-Serial', $serial, '-ImagePath', $stageImg, '-OutDir', $outDir,
                    '-MaxSeconds', "$captureSeconds", '-LockPath', $bootLock, '-LockTimeoutSeconds', '5')
                if ($LocalOnly) {
                    if (Test-Path -LiteralPath $bootLock) { throw 'HIL watchdog lock is busy' }
                    $runnerArguments += @('-LockStaleSeconds', '2147483647')
                }
                $runnerResult = Invoke-HilWatchdog $watchdog $runnerArguments ($MaxSeconds + 120)
                $runEndUtc = [DateTime]::UtcNow
                Assert-FastbootReturn $runnerResult.ExitCode $runStartUtc $runEndUtc $runnerResult.Lines
                $keepCandidate = $false
            } catch {
                if ($runnerStarted) {
                    Write-HilOwner 'preserved_unverified'
                    $ownerIdentity = Get-HilOwnerIdentity
                    $keepCandidate = $true
                }
                throw
            } finally {
                try {
                    try {
                        if ($null -ne $writeHandle) { $writeHandle.Dispose() }
                    } finally {
                        if ($null -ne $uploadStream) { $uploadStream.Dispose() }
                        if ($null -ne $readHold) { $readHold.Dispose() }
                    }
                } finally {
                    try {
                        if (-not $keepCandidate -and $null -ne $stageHandle) {
                            Remove-HilAttempt $staging $stageHandle $directoryIdentity $imageIdentity $uploadIdentity
                            $stageHandle = $null
                            Remove-HilFile $ownerPath $ownerIdentity
                            $ownerIdentity = $null
                        }
                    } finally {
                        if ($null -ne $stageHandle) { $stageHandle.Dispose() }
                        if ($null -ne $stageRunHandle) { Remove-EmptyHilDirectory $stageRun $stageRunHandle }
                        if ($null -ne $outHandle) {
                            if ($keepCandidate) { $outHandle.Dispose() }
                            else { Remove-EmptyHilDirectory $outDir $outHandle }
                        }
                        if ($null -ne $outputRunHandle) { Remove-EmptyHilDirectory $outputRun $outputRunHandle }
                    }
                }
            }
            Write-Output 'fastboot_back=True'
        } finally { $reservation.Dispose() }
    } finally { $runsRootHandle.Dispose() }
} finally { $stagingRootHandle.Dispose() }
