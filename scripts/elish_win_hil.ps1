param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]{1,64}\z')][string]$Run,
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9_-]{1,64}\z')][string]$AttemptId,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}\z')][string]$ExpectedSha256,
    [Parameter(Mandatory)][ValidateRange(60, 900)][int]$MaxSeconds
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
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
$metadata = Join-Path $outDir 'run-meta.txt'
$bootLock = Join-Path $runsRoot 'hil.lock'
$stagingLock = Join-Path $runsRoot 'hil-staging.lock'
$ownerPath = Join-Path $runsRoot 'hil.owner.json'
$serial = '551038f4'
$watchdog = 'D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1'
$fastboot = 'D:\devv\platform-tools-latest-windows\platform-tools\fastboot.exe'

Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class ElishHilPath {
    private const uint ReadAttributes = 0x80;
    private const uint GenericRead = 0x80000000;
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

    public static FileStream FindForDelete(string path) {
        SafeFileHandle handle = Open(path, GenericRead | DeleteAccess, 0, true);
        return handle == null ? null : new FileStream(handle, FileAccess.Read);
    }

    public static BY_HANDLE_FILE_INFORMATION Inspect(SafeFileHandle handle) {
        BY_HANDLE_FILE_INFORMATION info;
        if (!GetFileInformationByHandle(handle, out info))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        return info;
    }

    public static void Delete(SafeFileHandle handle, string identity) {
        if (!String.IsNullOrEmpty(identity) && Inspect(handle).Identity != identity)
            throw new IOException("HIL path file identity changed");
        const int FileDispositionInfo = 4;
        byte deleteFile = 1;
        if (!SetFileInformationByHandle(handle, FileDispositionInfo, ref deleteFile, 1))
            throw new Win32Exception(Marshal.GetLastWin32Error());
    }

    public static void DeleteDirectory(string path, string identity) {
        using (SafeFileHandle handle = Open(path, ReadAttributes | DeleteAccess, FileAttributes.Directory, false))
            Delete(handle, identity);
    }

    private static SafeFileHandle Open(string path, uint access, FileAttributes type, bool allowMissing) {
        SafeFileHandle handle = CreateFile(path, access, FileShare.Read, IntPtr.Zero,
            FileMode.Open, OpenReparsePoint | BackupSemantics, IntPtr.Zero);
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

function Write-HilOwner($Stage, $Identity) {
    $temporary = Join-Path $runsRoot ('.hil-owner-' + [guid]::NewGuid().ToString('N') + '.tmp')
    $value = @{run = $Run; stage = $Stage; attempt_id = $AttemptId; image_identity = $Identity} | ConvertTo-Json -Compress
    try {
        [IO.File]::WriteAllText($temporary, $value)
        if (Test-Path -LiteralPath $ownerPath) {
            [IO.File]::Move($temporary, $ownerPath, $true)
        } else {
            [IO.File]::Move($temporary, $ownerPath)
        }
    } finally {
        [IO.File]::Delete($temporary)
    }
}

function Assert-FastbootDevice {
    $devices = & $fastboot devices
    if ($LASTEXITCODE -ne 0 -or -not ($devices -cmatch "^$serial\s+fastboot(\s|$)")) {
        throw "Device $serial was not confirmed in Fastboot"
    }
}

function Assert-FastbootReturn($RunnerExit, $RunStartUtc, $RunEndUtc) {
    if ($RunnerExit -ne 0) {
        throw "HIL runner exited $RunnerExit"
    }
    $stream = [ElishHilPath]::OpenRead($metadata)
    try {
        $written = [ElishHilPath]::Inspect($stream.SafeFileHandle).LastWriteTimeUtc
        if ($written -lt $RunStartUtc -or $written -gt $RunEndUtc) {
            throw 'HIL run metadata timestamp is outside the runner interval'
        }
        $lines = (Read-HilText $stream) -split '\r?\n'
        foreach ($field in @{serial = $serial; image = $stageImg; fastboot_back = 'True'}.GetEnumerator()) {
            $matches = @($lines | Where-Object { $_ -like "$($field.Key)=*" })
            if ($matches.Count -ne 1 -or $matches[0] -ine "$($field.Key)=$($field.Value)") {
                throw "HIL run metadata did not confirm $($field.Key)"
            }
        }
    } finally {
        $stream.Dispose()
    }
    Assert-FastbootDevice
}

function Remove-HilFile($Path, $Identity) {
    $stream = [ElishHilPath]::FindForDelete($Path)
    if ($null -ne $stream) {
        try { [ElishHilPath]::Delete($stream.SafeFileHandle, $Identity) }
        finally { $stream.Dispose() }
    }
    if (Test-Path -LiteralPath $Path) {
        throw "HIL file still exists: $Path"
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

function Remove-HilAttempt($Directory, $Handle, $ImageIdentity) {
    try {
        $directoryIdentity = [ElishHilPath]::Inspect($Handle).Identity
        Remove-HilFile (Join-Path $Directory 'candidate.img') $ImageIdentity
    } finally {
        $Handle.Dispose()
    }
    [ElishHilPath]::DeleteDirectory($Directory, $directoryIdentity)
}

function Assert-NoDeviceProcesses($LockPid) {
    $active = Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
        $_.ProcessId -eq $LockPid -or $_.Name -ieq 'fastboot.exe' -or
        $_.CommandLine -match '(?i)run_win_hil\.ps1\b'
    }
    if ($active) {
        throw 'HIL watchdog lock is busy (active process)'
    }
}

function Clear-StaleDeviceLock($PriorImage) {
    $lockStream = [ElishHilPath]::FindForDelete($bootLock)
    if ($null -eq $lockStream) {
        return $false
    }
    try {
        $raw = Read-HilText $lockStream
        if (-not $PriorImage -or $raw -notmatch '\Apid=([1-9][0-9]{0,9}) image=(\S+) start=(\S+)\r?\n\z' -or
            $Matches[2] -ine $PriorImage) {
            throw 'HIL watchdog lock is busy or has unverified ownership'
        }
        $lockPid = [long]$Matches[1]
        [void][datetimeoffset]::ParseExact($Matches[3], "yyyy-MM-dd'T'HH:mm:ss.fffK",
            [Globalization.CultureInfo]::InvariantCulture)
        Assert-NoDeviceProcesses $lockPid
        Assert-FastbootDevice
        [ElishHilPath]::Delete($lockStream.SafeFileHandle, $null)
        return $true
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
            $priorDirectory = $priorImage = $prior = $null
            $ownerStream = [ElishHilPath]::FindForDelete($ownerPath)
            if ($null -ne $ownerStream) {
                try { $prior = Read-HilText $ownerStream | ConvertFrom-Json }
                finally { $ownerStream.Dispose() }
                if ($prior.run -ine $Run -or $prior.stage -cnotin @('transfer', 'runner') -or
                    $prior.attempt_id -cnotmatch '^[A-Za-z0-9_-]{1,64}\z' -or
                    $prior.attempt_id -match '^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$' -or
                    $prior.attempt_id -ieq $AttemptId -or
                    (($prior.stage -ceq 'runner' -or $prior.image_identity) -and
                        $prior.image_identity -cnotmatch '^[0-9a-f]{8}:[0-9a-f]{16}\z')) {
                    throw 'HIL recovery belongs to a different run or has invalid ownership data'
                }
                $priorDirectory = Join-Path $stageRun $prior.attempt_id
                $priorImage = Join-Path $priorDirectory 'candidate.img'
            }
            $foreignStaging = Get-ChildItem -LiteralPath $stagingRoot -Recurse -Force -File -Filter '*.img' |
                Where-Object { $_.FullName -ine $priorImage }
            if ($foreignStaging) {
                throw 'HIL staging directory is dirty'
            }

            $stageRunHandle = $outputRunHandle = $outHandle = $stageHandle = $imageStream = $null
            $imageIdentity = $null
            $keepCandidate = $false
            $ownsAttempt = $false
            try {
                $deviceLockCleared = Clear-StaleDeviceLock $priorImage
                if ($prior.stage -ceq 'runner' -and -not $deviceLockCleared) {
                    Assert-NoDeviceProcesses $null
                    Assert-FastbootDevice
                }
                $stageRunHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($stageRun).FullName)
                $outputRunHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($outputRun).FullName)
                if ($null -ne $prior) {
                    $priorHandle = [ElishHilPath]::FindDirectory($priorDirectory)
                    if ($null -ne $priorHandle) {
                        Remove-HilAttempt $priorDirectory $priorHandle $prior.image_identity
                    }
                    Remove-HilFile $ownerPath $null
                }

                $stageHandle = [ElishHilPath]::CreateNewDirectory($staging)
                $outHandle = [ElishHilPath]::CreateNewDirectory($outDir)
                Write-HilOwner transfer $null
                $ownsAttempt = $true
                [Console]::WriteLine("HIL_READY $Run $AttemptId")
                $control = [Console]::ReadLine()
                if ($null -eq $control -or $control -ceq 'ABORT') {
                    throw 'HIL transfer aborted'
                }
                if ($control -cne 'RUN') {
                    throw 'Invalid HIL control command'
                }

                $imageStream = [ElishHilPath]::OpenRead($stageImg)
                $imageIdentity = [ElishHilPath]::Inspect($imageStream.SafeFileHandle).Identity
                Write-HilOwner transfer $imageIdentity
                $sha256 = [Security.Cryptography.SHA256]::Create()
                try {
                    $hash = [BitConverter]::ToString($sha256.ComputeHash($imageStream)).Replace('-', '')
                } finally {
                    $sha256.Dispose()
                }
                if ($hash -ine $ExpectedSha256) {
                    throw 'HIL image SHA-256 mismatch after transfer'
                }
                if (Get-ChildItem -LiteralPath $outDir -Force | Select-Object -First 1) {
                    throw "HIL runner output directory is not empty: $outDir"
                }
                if (Test-Path -LiteralPath $bootLock) { throw 'HIL watchdog lock is busy' }
                $runner = Get-Command -Name $watchdog -CommandType ExternalScript
                Write-HilOwner runner $imageIdentity
                $keepCandidate = $true
                $runStartUtc = [DateTime]::UtcNow
                & $runner.Path -Serial $serial -ImagePath $stageImg -OutDir $outDir `
                    -MaxSeconds $MaxSeconds -LockPath $bootLock -LockTimeoutSeconds 5
                $runnerExit = $LASTEXITCODE
                $runEndUtc = [DateTime]::UtcNow
                Assert-FastbootReturn $runnerExit $runStartUtc $runEndUtc
                $keepCandidate = $false
            } finally {
                if ($null -ne $imageStream) { $imageStream.Dispose() }
                try {
                    if (-not $keepCandidate) {
                        if ($null -ne $stageHandle) {
                            Remove-HilAttempt $staging $stageHandle $imageIdentity
                        }
                        if ($ownsAttempt -and -not (Test-Path -LiteralPath $stageImg)) {
                            Remove-HilFile $ownerPath $null
                        }
                    }
                } finally {
                    if ($null -ne $stageHandle) { $stageHandle.Dispose() }
                    try {
                        if ($null -ne $stageRunHandle) { Remove-EmptyHilDirectory $stageRun $stageRunHandle }
                    } finally {
                        try {
                            if ($null -ne $outHandle) {
                                if ($keepCandidate) { $outHandle.Dispose() }
                                else { Remove-EmptyHilDirectory $outDir $outHandle }
                            }
                        } finally {
                            if ($null -ne $outputRunHandle) { Remove-EmptyHilDirectory $outputRun $outputRunHandle }
                        }
                    }
                }
            }
            Write-Output 'fastboot_back=True'
        } finally {
            $reservation.Dispose()
        }
    } finally {
        $runsRootHandle.Dispose()
    }
} finally {
    $stagingRootHandle.Dispose()
}
