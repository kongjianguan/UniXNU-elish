param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]{1,64}\z')][string]$Run,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}\z')][string]$ExpectedSha256,
    [Parameter(Mandatory)][ValidateRange(60, 900)][int]$MaxSeconds
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($Run -match '\.$|^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(\.|$)|^hil(-staging)?\.lock$|^hil\.owner\.json$') {
    throw "Invalid HIL run identifier: $Run"
}

$stagingRoot = 'C:\hil-staging'
$runsRoot = 'C:\hil-runs'
$staging = Join-Path $stagingRoot $Run
$runDir = Join-Path $runsRoot $Run
$stageImg = Join-Path $staging 'candidate.img'
$metadata = Join-Path $runDir 'run-meta.txt'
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
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFile(
        string path, uint access, FileShare share, IntPtr security,
        FileMode mode, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetFileInformationByHandleEx(
        SafeFileHandle handle, int infoClass, out FileBasicInfo info, uint size);

    [StructLayout(LayoutKind.Sequential)]
    private struct FileBasicInfo {
        public long CreationTime, LastAccessTime, LastWriteTime, ChangeTime;
        public FileAttributes Attributes;
    }

    public static SafeFileHandle OpenDirectory(string path) {
        return Open(path, 0x80, FileShare.Read, FileAttributes.Directory);
    }

    public static FileStream OpenRead(string path) {
        return new FileStream(Open(path, 0x80000000, FileShare.Read, 0), FileAccess.Read);
    }

    private static SafeFileHandle Open(string path, uint access, FileShare share, FileAttributes type) {
        const uint OpenReparsePoint = 0x00200000;
        const uint BackupSemantics = 0x02000000;
        SafeFileHandle handle = CreateFile(path, access, share, IntPtr.Zero,
            FileMode.Open, OpenReparsePoint | BackupSemantics, IntPtr.Zero);
        if (handle.IsInvalid)
            throw new Win32Exception(Marshal.GetLastWin32Error(), path);
        FileBasicInfo info;
        if (!GetFileInformationByHandleEx(handle, 0, out info, (uint)Marshal.SizeOf(typeof(FileBasicInfo)))) {
            int error = Marshal.GetLastWin32Error();
            handle.Dispose();
            throw new Win32Exception(error, path);
        }
        if ((info.Attributes & (FileAttributes.ReparsePoint | FileAttributes.Directory)) != type) {
            handle.Dispose();
            throw new IOException("Unexpected HIL path: " + path);
        }
        return handle;
    }
}
'@

function Read-HilFile($Path) {
    $stream = [ElishHilPath]::OpenRead($Path)
    try {
        $reader = [IO.StreamReader]::new($stream)
        try { $reader.ReadToEnd() } finally { $reader.Dispose() }
    } finally {
        $stream.Dispose()
    }
}

function Write-HilOwner($Stage) {
    $temporary = Join-Path $runsRoot ('.hil-owner-' + [guid]::NewGuid().ToString('N') + '.tmp')
    $value = @{run = $Run; stage = $Stage} | ConvertTo-Json -Compress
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

function Assert-FastbootReturn($RunnerExit, $RunStartUtc) {
    if ($RunnerExit -ne 0) {
        throw "HIL runner exited $RunnerExit"
    }
    $stream = [ElishHilPath]::OpenRead($metadata)
    try {
        if ([IO.File]::GetLastWriteTimeUtc($metadata) -lt $RunStartUtc) {
            throw 'HIL run metadata predates the runner'
        }
        $reader = [IO.StreamReader]::new($stream)
        try {
            $lines = $reader.ReadToEnd() -split '\r?\n'
        } finally {
            $reader.Dispose()
        }
        foreach ($field in @{serial = $serial; image = $stageImg; fastboot_back = 'True'}.GetEnumerator()) {
            $matches = @($lines | Where-Object { $_ -like "$($field.Key)=*" })
            if ($matches.Count -ne 1 -or $matches[0] -ine "$($field.Key)=$($field.Value)") {
                throw "HIL run metadata did not confirm $($field.Key)"
            }
        }
    } finally {
        $stream.Dispose()
    }
}

function Remove-StagedCandidate {
    if (Test-Path -LiteralPath $stageImg) {
        $leaf = [ElishHilPath]::OpenRead($stageImg)
        $leaf.Dispose()
        Remove-Item -LiteralPath $stageImg -Force
    }
    if (Test-Path -LiteralPath $stageImg) {
        throw "HIL candidate still exists: $stageImg"
    }
}

$stagingRootHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($stagingRoot).FullName)
try {
    $runsRootHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($runsRoot).FullName)
    try {
        $reservation = [IO.FileStream]::new($stagingLock, [IO.FileMode]::CreateNew, [IO.FileAccess]::ReadWrite,
            [IO.FileShare]::Read, 4096, [IO.FileOptions]::DeleteOnClose)
        try {
            if (Test-Path -LiteralPath $bootLock) {
                throw 'HIL watchdog lock is busy'
            }
            $recovering = Test-Path -LiteralPath $ownerPath
            if ($recovering) {
                $prior = Read-HilFile $ownerPath | ConvertFrom-Json
                if ($prior.run -ine $Run -or $prior.stage -cnotin @('transfer', 'runner')) {
                    throw 'HIL recovery belongs to a different run or has invalid ownership data'
                }
                if ($prior.stage -eq 'runner') {
                    $devices = & $fastboot devices -l
                    if ($LASTEXITCODE -ne 0 -or -not ($devices -match "^$serial\s+fastboot(\s|$)")) {
                        throw 'HIL retry requires the tablet to be back in Fastboot'
                    }
                }
            } elseif ((Test-Path -LiteralPath $staging) -or (Test-Path -LiteralPath $runDir)) {
                throw "HIL run identifier already exists: $Run"
            }
            $foreignStaging = Get-ChildItem -LiteralPath $stagingRoot -Recurse -Force -File -Filter '*.img' |
                Where-Object { -not $recovering -or $_.FullName -ine $stageImg }
            if ($foreignStaging) {
                throw 'HIL staging directory is dirty'
            }

            $keepCandidate = $recovering
            $runHandle = $stageHandle = $imageStream = $null
            if (-not $recovering) {
                Write-HilOwner transfer
            }
            try {
                $stageHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($staging).FullName)
                if ($recovering) {
                    if (Test-Path -LiteralPath $runDir) {
                        $priorRunHandle = [ElishHilPath]::OpenDirectory($runDir)
                        try { $hasLogs = [bool](Get-ChildItem -LiteralPath $runDir -Force) }
                        finally { $priorRunHandle.Dispose() }
                        if ($hasLogs) {
                            $archive = Join-Path $runsRoot ($Run + '.previous-' + [guid]::NewGuid().ToString('N'))
                            [IO.Directory]::Move($runDir, $archive)
                        }
                    }
                    Remove-StagedCandidate
                    Write-HilOwner transfer
                    $keepCandidate = $false
                }
                $runHandle = [ElishHilPath]::OpenDirectory([IO.Directory]::CreateDirectory($runDir).FullName)
                if (Get-ChildItem -LiteralPath $runDir -Force) {
                    throw "HIL runner output directory is not empty: $runDir"
                }
                [Console]::WriteLine("HIL_READY $Run")
                $control = [Console]::ReadLine()
                if ($null -eq $control -or $control -ceq 'ABORT') {
                    throw 'HIL transfer aborted'
                }
                if ($control -cne 'RUN') {
                    throw 'Invalid HIL control command'
                }

                $imageStream = [ElishHilPath]::OpenRead($stageImg)
                $sha256 = [Security.Cryptography.SHA256]::Create()
                try {
                    $hash = [BitConverter]::ToString($sha256.ComputeHash($imageStream)).Replace('-', '')
                } finally {
                    $sha256.Dispose()
                }
                if ($hash -ine $ExpectedSha256) {
                    throw 'HIL image SHA-256 mismatch after transfer'
                }
                if ((Test-Path -LiteralPath $metadata) -or (Get-ChildItem -LiteralPath $runDir -Force)) {
                    throw "HIL runner output directory is not empty: $runDir"
                }
                $runner = Get-Command -Name $watchdog -CommandType ExternalScript
                Write-HilOwner runner
                $keepCandidate = $true
                $runStartUtc = [DateTime]::UtcNow
                & $runner.Path -Serial $serial -ImagePath $stageImg -OutDir $runDir `
                    -MaxSeconds $MaxSeconds -LockPath $bootLock -LockTimeoutSeconds 5
                $runnerExit = $LASTEXITCODE
                Assert-FastbootReturn $runnerExit $runStartUtc
                $keepCandidate = $false
            } finally {
                if ($null -ne $imageStream) { $imageStream.Dispose() }
                try {
                    if (-not $keepCandidate -and $null -ne $stageHandle) {
                        Remove-StagedCandidate
                    }
                } finally {
                    if ($null -ne $stageHandle) { $stageHandle.Dispose() }
                    if ($null -ne $runHandle) { $runHandle.Dispose() }
                }
                if (-not $keepCandidate -and $null -ne $stageHandle) {
                    [IO.Directory]::Delete($staging)
                    if ((Test-Path -LiteralPath $runDir) -and -not (Get-ChildItem -LiteralPath $runDir -Force)) {
                        [IO.Directory]::Delete($runDir)
                    }
                    if (-not (Test-Path -LiteralPath $stageImg)) {
                        Remove-Item -LiteralPath $ownerPath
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
