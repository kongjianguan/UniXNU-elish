param(
    [Parameter(Mandatory)][string]$Wrapper,
    [Parameter(Mandatory)][string]$ArchivedReceipt
)

$ErrorActionPreference = 'Stop'
$tokens = $parseErrors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile($Wrapper, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -ne 0) { throw $parseErrors[0] }
$addType = @($ast.EndBlock.Statements | Where-Object { $_.Extent.Text.StartsWith('Add-Type -TypeDefinition ') })
if ($addType.Count -ne 1) { throw 'Expected the Windows wrapper file verifier' }
& ([scriptblock]::Create($addType[0].Extent.Text))
$names = @('Read-HilText', 'Read-HilSummary', 'Assert-HilDeviceLockReleased', 'Assert-FastbootReturn')
foreach ($name in $names) {
    $definitions = @($ast.EndBlock.Statements | Where-Object {
        $_ -is [Management.Automation.Language.FunctionDefinitionAst] -and $_.Name -ceq $name
    })
    if ($definitions.Count -ne 1) { throw "Expected one wrapper function $name" }
    . ([scriptblock]::Create($definitions[0].Extent.Text))
}

$source = $ast.Extent.Text
$recovery = $source.Substring($source.IndexOf("Write-HilOwner 'runner'"))
$ordered = @('$keepCandidate = $true', 'Invoke-HilWatchdog $watchdog',
    'Assert-FastbootReturn $runnerResult.ExitCode', '$keepCandidate = $false',
    "Write-HilOwner 'preserved_unverified'", '$keepCandidate = $true',
    'if (-not $keepCandidate -and', 'Remove-HilAttempt $staging')
$offset = 0
foreach ($fragment in $ordered) {
    $offset = $recovery.IndexOf($fragment, $offset, [StringComparison]::Ordinal)
    if ($offset -lt 0) { throw "Missing Windows recovery control flow $fragment" }
    $offset += $fragment.Length
}

function Expect-Rejection($Name, $Message, $Action) {
    try {
        & $Action
    } catch {
        if ($_.Exception.Message -notlike $Message) { throw }
        Write-Output "PASS $Name"
        return
    }
    throw "Unexpected acceptance of $Name"
}

$scratch = Join-Path $env:USERPROFILE ('.elish-r45-receipt-test-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($scratch)
try {
    $metadata = Join-Path $scratch 'run-meta.txt'
    $bootLock = Join-Path $scratch 'hil.lock'
    $record = [IO.File]::ReadAllText($ArchivedReceipt)
    $serial = '551038f4'
    $stageImg = [regex]::Match($record, '(?m)^image=([^\r\n]+)').Groups[1].Value
    $lines = @('---SUMMARY---') + ($record.TrimEnd() -split '\r?\n')
    $summary = Read-HilSummary $lines -FromRunner
    if ($summary.fastboot_back -cne 'True') { throw 'Archived Fastboot receipt did not parse' }
    $start = [DateTime]::UtcNow.AddMinutes(-1)
    $end = [DateTime]::UtcNow.AddMinutes(1)
    Expect-Rejection 'runner nonzero exit' '*runner exited 9*' { Assert-FastbootReturn 9 $start $end $lines }
    Expect-Rejection 'missing stdout' '*omitted ---SUMMARY---*' { Assert-FastbootReturn 0 $start $end @() }
    Expect-Rejection 'missing receipt' '*run-meta.txt*' { Assert-FastbootReturn 0 $start $end $lines }
    [IO.File]::WriteAllText($metadata, $record)
    [IO.File]::SetLastWriteTimeUtc($metadata, $start.AddSeconds(-1))
    Expect-Rejection 'stale receipt' '*outside the runner interval*' { Assert-FastbootReturn 0 $start $end $lines }
    $mutations = @(
        @('wrong attempt', $record.Replace('\5982f80d81e440839219465bdf7d8603\', '\90119896ac5445e693234d7b765f8097\'), '*did not confirm*'),
        @('negative Fastboot', $record.Replace('fastboot_back=True', 'fastboot_back=False'), '*did not confirm*'),
        @('malformed receipt', ($record + "`nelapsed_sec=600`n"), '*duplicate HIL summary field*'),
        @('stdout disagreement', $record.Replace('elapsed_sec=600', 'elapsed_sec=601'), '*disagree on elapsed_sec*')
    )
    foreach ($case in $mutations) {
        [IO.File]::WriteAllText($metadata, $case[1])
        Expect-Rejection $case[0] $case[2] { Assert-FastbootReturn 0 $start $end $lines }
    }
    [IO.File]::WriteAllText($bootLock, '')
    Expect-Rejection 'runner lock remains' '*device lock remains*' { Assert-FastbootReturn 0 $start $end $lines }
    Write-Output "PASS Windows wrapper SHA256=$((Get-FileHash -LiteralPath $Wrapper).Hash)"
} finally {
    [IO.File]::Delete($metadata)
    [IO.File]::Delete($bootLock)
    [IO.Directory]::Delete($scratch)
}
