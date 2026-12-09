[CmdletBinding(DefaultParameterSetName = 'Release')]
param(
    [Parameter(ParameterSetName = 'Check')]
    [switch] $CheckOnly,
    [Parameter(ParameterSetName = 'Release')]
    [switch] $DryRun,
    [Parameter(ParameterSetName = 'Release')]
    [string] $ModelScopeBranch = 'master',
    [Parameter(ParameterSetName = 'Credential')]
    [switch] $ConfigureModelScopeCredential
)

$ErrorActionPreference = 'Stop'

function Invoke-ReleaseGit {
    param([string[]] $Arguments)
    & git @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "git $($Arguments -join ' ') failed (exit $LASTEXITCODE)."
    }
}

function Save-ModelScopeCredential {
    $url = [uri](Invoke-ReleaseGit @('remote', 'get-url', '--push', 'modelscope'))
    if ($url.Scheme -ne 'https' -or $url.Host -ne 'www.modelscope.cn' -or $url.UserInfo) {
        throw 'Use the HTTPS modelscope remote without embedded credentials.'
    }
    Invoke-ReleaseGit @('config', '--local', 'credential.https://www.modelscope.cn.provider', 'generic')
    Invoke-ReleaseGit @('config', '--local', 'credential.https://www.modelscope.cn.username', 'oauth2')
    Invoke-ReleaseGit @('config', '--local', 'credential.https://www.modelscope.cn.useHttpPath', 'true')
    $secret = Read-Host 'ModelScope write access token' -AsSecureString
    try {
        if ($secret.Length -eq 0) {
            throw 'No token was entered.'
        }
        $credential = [System.Net.NetworkCredential]::new('oauth2', $secret)
        "protocol=https`nhost=$($url.Host)`npath=$($url.AbsolutePath.TrimStart('/'))`nusername=oauth2`npassword=$($credential.Password)`n`n" |
            & git credential approve
        if ($LASTEXITCODE -ne 0) {
            throw 'Git could not save the ModelScope credential.'
        }
    } finally {
        $secret.Dispose()
    }
    Write-Host 'ModelScope credential submitted to the configured Git credential helper.'
}

$previousPrompts = $env:GIT_TERMINAL_PROMPT
$previousInteractive = $env:GCM_INTERACTIVE
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if ($ConfigureModelScopeCredential) {
        Save-ModelScopeCredential
        return
    }

    $python = Join-Path (Get-Location).Path '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Create the project .venv and install requirements.txt and requirements-dev.txt first.'
    }

    $commit = if (-not $CheckOnly) { Invoke-ReleaseGit @('rev-parse', 'HEAD') }
    & $python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Unit tests failed.' }
    & $python tools/browser_smoke.py
    if ($LASTEXITCODE -ne 0) { throw 'Headless browser tests failed. See requirements-dev.txt for the test dependency.' }
    if ($CheckOnly) { return }

    if ((Invoke-ReleaseGit @('branch', '--show-current')) -ne 'main' -or
        (Invoke-ReleaseGit @('rev-parse', 'HEAD')) -ne $commit -or
        (Invoke-ReleaseGit @('status', '--porcelain', '--untracked-files=normal'))) {
        throw 'Release requires the same tested commit on local main and a clean working tree.'
    }

    $env:GIT_TERMINAL_PROMPT = '0'
    $env:GCM_INTERACTIVE = 'Never'
    $targets = [ordered]@{ origin = 'refs/heads/main'; modelscope = "refs/heads/$ModelScopeBranch" }
    $studioHead = Invoke-ReleaseGit @('ls-remote', '--symref', 'modelscope', 'HEAD')
    if ($studioHead -notcontains "ref: $($targets.modelscope)`tHEAD") {
        $actual = ($studioHead | Where-Object { $_ -like 'ref:*' }) -join ' '
        throw "ModelScope default branch differs from $($targets.modelscope) ($actual). Align the Studio branch before publishing."
    }

    foreach ($target in $targets.GetEnumerator()) {
        Write-Host "Checking $($target.Key) $($target.Value)"
        Invoke-ReleaseGit @('push', '--dry-run', $target.Key, "${commit}:$($target.Value)")
    }
    if ($DryRun) { return }

    foreach ($target in $targets.GetEnumerator()) {
        Invoke-ReleaseGit @('push', $target.Key, "${commit}:$($target.Value)")
        $remoteHead = Invoke-ReleaseGit @('ls-remote', '--exit-code', $target.Key, $target.Value)
        if (($remoteHead -split '\s+')[0] -ne $commit) {
            throw "$($target.Key) $($target.Value) could not be verified at $commit."
        }
        Write-Host "Confirmed $($target.Key) $($target.Value) at $commit"
    }

    & $python tools/browser_smoke.py --streamlit-cloud
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Git pushes were verified. Streamlit Cloud rendering is still unconfirmed.'
    }
} finally {
    $env:GIT_TERMINAL_PROMPT = $previousPrompts
    $env:GCM_INTERACTIVE = $previousInteractive
    Pop-Location
}
