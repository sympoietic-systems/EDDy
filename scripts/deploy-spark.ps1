<#
.SYNOPSIS
    Deploys a clean Git commit of EDDY to a remote Windows Spark host via git bundle over SCP.

.DESCRIPTION
    Host-agnostic deployment helper. Supply -SparkHost or set $env:SPARK_SSH_HOST.
    Never stores hostnames, IPs, or credentials in the repository.
#>
[CmdletBinding()]
param(
    [string]$SparkHost = $env:SPARK_SSH_HOST,
    [string]$RemoteDir = "D:/Projects/EDDY",
    [string]$Branch = "main",
    [string]$RemoteTempBundle = "C:/Users/RTX_Spark/AppData/Local/Temp/eddy.bundle",
    [string]$RemoteGit = "D:\AI\tools\Git\cmd\git.exe",
    [string]$RemoteUv = "D:\AI\tools\uv\uv.exe",
    [string]$IdentityFile = "",
    [switch]$SkipSync
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($SparkHost)) {
    Write-Error @"
Missing Spark SSH target.
Set `$env:SPARK_SSH_HOST = "user@host" or pass -SparkHost "user@host".
Example:
    pwsh -File scripts/deploy-spark.ps1 -SparkHost "user@host"
"@
    exit 1
}

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$LocalBundle = Join-Path ([System.IO.Path]::GetTempPath()) ("eddy-" + [System.Guid]::NewGuid().ToString("N") + ".bundle")

$SshArgs = @("-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new")
if (-not [string]::IsNullOrWhiteSpace($IdentityFile)) {
    $SshArgs += @("-i", $IdentityFile)
}

function Invoke-RemoteEncodedPwsh {
    param(
        [Parameter(Mandatory)][string]$TargetHost,
        [Parameter(Mandatory)][string]$Script
    )
    $Prefix = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; `$ErrorActionPreference = 'Stop'; "
    $FullScript = $Prefix + $Script
    $Bytes = [System.Text.Encoding]::Unicode.GetBytes($FullScript)
    $Encoded = [Convert]::ToBase64String($Bytes)
    & ssh @SshArgs $TargetHost "powershell -NoProfile -NonInteractive -EncodedCommand $Encoded"
    if ($LASTEXITCODE -ne 0) {
        throw "Remote PowerShell failed with exit code $LASTEXITCODE."
    }
}

$BundleUploaded = $false
try {
    # 1. Require a clean working tree
    $Status = (& git -C $RepoRoot status --porcelain)
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to read git status in $RepoRoot."
    }
    if (-not [string]::IsNullOrWhiteSpace(($Status -join ""))) {
        throw "Working tree is dirty. Commit or stash changes before deploying."
    }

    # 2. Verify target branch exists
    & git -C $RepoRoot show-ref --verify --quiet "refs/heads/$Branch"
    if ($LASTEXITCODE -ne 0) {
        throw "Branch '$Branch' does not exist locally."
    }

    # 3. Create bundle and upload via SCP
    Write-Host "Creating git bundle for branch '$Branch'..."
    & git -C $RepoRoot bundle create $LocalBundle $Branch
    if ($LASTEXITCODE -ne 0) {
        throw "git bundle create failed."
    }

    Write-Host "Uploading bundle to ${SparkHost}:${RemoteTempBundle}..."
    & scp @SshArgs $LocalBundle "${SparkHost}:${RemoteTempBundle}"
    if ($LASTEXITCODE -ne 0) {
        throw "scp upload failed."
    }
    $BundleUploaded = $true

    # 4. Clone or fast-forward on remote, then sync isolated .venv unless -SkipSync
    $RemoteDirWin = $RemoteDir.Replace("/", "\")
    $RemoteBundleWin = $RemoteTempBundle.Replace("/", "\")
    $SafeDir = $RemoteDir.Replace("\", "/")
    $SkipSyncFlag = if ($SkipSync) { "`$true" } else { "`$false" }

    $RemoteScript = @"
`$git = '$RemoteGit'
`$uv = '$RemoteUv'
`$repo = '$RemoteDirWin'
`$safe = '$SafeDir'
`$bundle = '$RemoteBundleWin'
`$branch = '$Branch'
`$skipSync = $SkipSyncFlag

try {
    if (-not (Test-Path (Join-Path `$repo '.git'))) {
        `$parent = Split-Path -Parent `$repo
        if (-not (Test-Path `$parent)) {
            New-Item -ItemType Directory -Path `$parent -Force | Out-Null
        }
        & `$git clone -b `$branch `$bundle `$repo
        if (`$LASTEXITCODE -ne 0) { throw 'git clone from bundle failed.' }
    } else {
        & `$git -c "safe.directory=`$safe" -C `$repo fetch `$bundle `$branch
        if (`$LASTEXITCODE -ne 0) { throw 'git fetch from bundle failed.' }
        & `$git -c "safe.directory=`$safe" -C `$repo checkout `$branch
        if (`$LASTEXITCODE -ne 0) { throw 'git checkout failed.' }
        & `$git -c "safe.directory=`$safe" -C `$repo merge --ff-only FETCH_HEAD
        if (`$LASTEXITCODE -ne 0) { throw 'git merge --ff-only failed.' }
    }

    if (-not `$skipSync) {
        `$venvPython = Join-Path `$repo '.venv\Scripts\python.exe'
        if (-not (Test-Path `$venvPython)) {
            & `$uv venv (Join-Path `$repo '.venv')
            if (`$LASTEXITCODE -ne 0) { throw 'uv venv failed.' }
        }
        & `$uv pip install --python `$venvPython -e "`${repo}[dev]"
        if (`$LASTEXITCODE -ne 0) { throw 'uv pip install failed.' }
    }

    Write-Host 'Remote commit:'
    & `$git -c "safe.directory=`$safe" -C `$repo log -n 1 --oneline
} finally {
    if (Test-Path `$bundle) {
        Remove-Item -Path `$bundle -Force -ErrorAction SilentlyContinue
    }
}
"@

    Write-Host "Applying bundle on remote..."
    Invoke-RemoteEncodedPwsh -TargetHost $SparkHost -Script $RemoteScript
    $BundleUploaded = $false
    Write-Host "Deploy complete."
} finally {
    if (Test-Path $LocalBundle) {
        Remove-Item -Path $LocalBundle -Force -ErrorAction SilentlyContinue
    }
    if ($BundleUploaded) {
        try {
            $RemoteBundleWin = $RemoteTempBundle.Replace("/", "\")
            Invoke-RemoteEncodedPwsh -TargetHost $SparkHost -Script "if (Test-Path '$RemoteBundleWin') { Remove-Item -Path '$RemoteBundleWin' -Force -ErrorAction SilentlyContinue }"
        } catch {
            Write-Warning "Could not remove temporary remote bundle at $RemoteTempBundle"
        }
    }
}
