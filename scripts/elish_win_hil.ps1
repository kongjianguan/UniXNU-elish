param(
    [Parameter(Mandatory)][ValidateSet('Prepare', 'Run', 'Cleanup')][string]$Phase,
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]{1,64}\z')][string]$Run,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{32}\z')][string]$Owner,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}\z')][string]$ExpectedSha256,
    [Parameter(Mandatory)][ValidateRange(60, 900)][int]$MaxSeconds
)

$ErrorActionPreference = 'Stop'
if ($Run -match '\.$|^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(\.|$)|^hil(-staging)?\.lock$') {
    throw "Invalid HIL run identifier: $Run"
}

$stagingRoot = 'C:\hil-staging'
$runsRoot = 'C:\hil-runs'
$staging = Join-Path $stagingRoot $Run
$runDir = Join-Path $runsRoot $Run
$stageImg = Join-Path $staging 'candidate.img'
$bootLock = Join-Path $runsRoot 'hil.lock'
$stagingLock = Join-Path $runsRoot 'hil-staging.lock'

function Assert-HilPath($Path, $Type) {
    $item = Get-Item -LiteralPath $Path -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        -not (Test-Path -LiteralPath $Path -PathType $Type)) {
        throw "Unexpected HIL path: $Path"
    }
}

function Remove-StagedRun {
    if (Test-Path -LiteralPath $staging) {
        Assert-HilPath $staging Container
        if (Test-Path -LiteralPath $stageImg) {
            Assert-HilPath $stageImg Leaf
            Remove-Item -LiteralPath $stageImg -Force
        }
        [IO.Directory]::Delete($staging)
    }
    if (Test-Path -LiteralPath $runDir) {
        Assert-HilPath $runDir Container
        if (-not (Get-ChildItem -LiteralPath $runDir -Force)) {
            [IO.Directory]::Delete($runDir)
        }
    }
}

if ($Phase -eq 'Cleanup' -and -not (Test-Path -LiteralPath $stagingLock)) {
    return
}
foreach ($directory in @($stagingRoot, $runsRoot)) {
    if ($Phase -eq 'Prepare') {
        [void][IO.Directory]::CreateDirectory($directory)
    }
    Assert-HilPath $directory Container
}

if ($Phase -eq 'Prepare') {
    $reservation = [IO.File]::Open($stagingLock, 'CreateNew', 'Write', 'None')
    $prepared = $false
    $stagingCreated = $false
    $runDirCreated = $false
    try {
        if ((Test-Path -LiteralPath $bootLock) -or
            (Get-ChildItem -LiteralPath $stagingRoot -Recurse -Force -File -Filter '*.img')) {
            throw 'HIL lock busy or staging directory dirty'
        }
        if ((Test-Path -LiteralPath $runDir) -or (Test-Path -LiteralPath $staging)) {
            throw "HIL run identifier already exists: $Run"
        }
        [void][IO.Directory]::CreateDirectory($staging)
        $stagingCreated = $true
        [void][IO.Directory]::CreateDirectory($runDir)
        $runDirCreated = $true
        $ownerBytes = [Text.Encoding]::ASCII.GetBytes("$Owner $Run")
        $reservation.Write($ownerBytes, 0, $ownerBytes.Length)
        $prepared = $true
    } finally {
        $reservation.Dispose()
        if (-not $prepared) {
            try {
                if ($stagingCreated) { [IO.Directory]::Delete($staging) }
                if ($runDirCreated) { [IO.Directory]::Delete($runDir) }
            } finally {
                Remove-Item -LiteralPath $stagingLock -Force
            }
        }
    }
    return
}

Assert-HilPath $stagingLock Leaf
$reservation = [IO.File]::Open($stagingLock, 'Open', 'ReadWrite', 'None')
$ownsReservation = $false
$bootAttempted = $false
$fastbootBack = $false
try {
    $reader = [IO.StreamReader]::new($reservation, [Text.Encoding]::ASCII, $false, 1024, $true)
    try {
        $ownsReservation = $reader.ReadLine() -ceq "$Owner $Run"
        $bootAttempted = $reader.ReadLine() -ceq 'boot_attempted'
    } finally {
        $reader.Dispose()
    }
    if (-not $ownsReservation) {
        if ($Phase -eq 'Cleanup') { return }
        throw "HIL staging reservation does not match: $Run"
    }
    if ($Phase -eq 'Cleanup') {
        if ($bootAttempted) {
            throw "Fastboot return unconfirmed; staged image retained: $stageImg"
        }
        return
    }
    if ($bootAttempted) {
        throw "HIL runner already attempted: $Run"
    }

    Assert-HilPath $staging Container
    Assert-HilPath $runDir Container
    Assert-HilPath $stageImg Leaf
    if ((Get-FileHash -LiteralPath $stageImg -Algorithm SHA256).Hash -ine $ExpectedSha256) {
        throw 'HIL image SHA-256 mismatch after transfer'
    }
    $runner = Get-Command -Name 'D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1' -CommandType ExternalScript
    $bootMarker = [Text.Encoding]::ASCII.GetBytes("`nboot_attempted")
    $reservation.Write($bootMarker, 0, $bootMarker.Length)
    $reservation.Flush()
    $bootAttempted = $true
    try {
        & $runner.Path -Serial '551038f4' `
            -ImagePath $stageImg -OutDir $runDir -MaxSeconds $MaxSeconds -LockPath $bootLock
        $runnerSucceeded = $?
        $runnerExitCode = $LASTEXITCODE
    } finally {
        $metadata = Join-Path $runDir 'run-meta.txt'
        if (Test-Path -LiteralPath $metadata -PathType Leaf) {
            $returnState = @(Get-Content -LiteralPath $metadata | Where-Object { $_ -match '^fastboot_back=' })
            $fastbootBack = $returnState.Count -eq 1 -and $returnState[0] -ieq 'fastboot_back=True'
        }
    }
    if (-not $fastbootBack) {
        throw "Fastboot return unconfirmed; staged image retained: $stageImg"
    }
    if (-not $runnerSucceeded -or $runnerExitCode -ne 0) {
        throw 'HIL runner failed after returning to Fastboot'
    }
} finally {
    try {
        if ($ownsReservation -and (-not $bootAttempted -or $fastbootBack)) {
            Remove-StagedRun
            if ($fastbootBack) { Write-Output 'fastboot_back=True' }
        }
    } finally {
        $reservation.Dispose()
        if ($ownsReservation) { Remove-Item -LiteralPath $stagingLock -Force }
    }
}
