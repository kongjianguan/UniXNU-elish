$ErrorActionPreference = 'Stop'
$stagingRoot = 'C:\hil-staging'
$runsRoot = 'C:\hil-runs'
$staging = Join-Path $stagingRoot $run
$out = Join-Path $runsRoot $run
$img = Join-Path $staging 'candidate.img'
$bootLock = 'C:\hil-runs\hil.lock'
$stagingLock = 'C:\hil-runs\hil-staging.lock'

foreach ($directory in @($stagingRoot, $runsRoot)) {
    [void][IO.Directory]::CreateDirectory($directory)
    if ((Get-Item -LiteralPath $directory -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "HIL directory is a reparse point: $directory"
    }
}

$reservation = [IO.File]::Open($stagingLock, 'CreateNew', 'Write', 'None')
$imageCreated = $false
$bootAttempted = $false
try {
    if ((Test-Path -LiteralPath $bootLock) -or
        (Get-ChildItem -LiteralPath $stagingRoot -Recurse -Force -File -Filter '*.img')) {
        throw 'HIL lock busy or staging directory dirty'
    }
    if ((Test-Path -LiteralPath $out) -or (Test-Path -LiteralPath $staging)) {
        throw "HIL run identifier already exists: $run"
    }
    [void][IO.Directory]::CreateDirectory($staging)
    $destination = [IO.File]::Open($img, 'CreateNew', 'Write', 'None')
    $imageCreated = $true
    try {
        [Console]::OpenStandardInput().CopyTo($destination)
    } finally {
        $destination.Dispose()
    }
    if ((Get-FileHash -LiteralPath $img -Algorithm SHA256).Hash -ine $expectedSha) {
        throw 'HIL image SHA-256 mismatch after transfer'
    }
    $bootAttempted = $true
    & 'D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1' -Serial '551038f4' `
        -ImagePath $img -OutDir $out -MaxSeconds $maxSeconds -LockPath $bootLock
    $runnerSucceeded = $?
    $metadata = Join-Path $out 'run-meta.txt'
    if (Test-Path -LiteralPath $metadata) {
        $returnState = @(Get-Content -LiteralPath $metadata | Where-Object { $_ -match '^fastboot_back=' })
        if ($returnState.Count -eq 1 -and $returnState[0] -ieq 'fastboot_back=True') {
            Get-ChildItem -LiteralPath $staging -Force -File -Filter '*.img' | Remove-Item -Force
            Write-Output 'fastboot_back=True'
            if (-not $runnerSucceeded) {
                throw 'HIL runner failed after returning to Fastboot'
            }
            exit 0
        }
    }
    throw "Fastboot return unconfirmed; staged image retained: $img"
} finally {
    try {
        if ($imageCreated -and -not $bootAttempted) {
            Remove-Item -LiteralPath $img -Force
        }
    } finally {
        $reservation.Dispose()
        Remove-Item -LiteralPath $stagingLock -Force
    }
}
