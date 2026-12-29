# Start only this session with the skill's Main settings. No persistent config changes.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateNotNullOrEmpty()][string]$Task,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$routeJson = & python -B (Join-Path $PSScriptRoot 'role_policy.py') main
if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the Main route.' }
$route = $routeJson | ConvertFrom-Json
$launchArgs = @('--model', $route.model, '-c', ('model_reasoning_effort="' + $route.effort + '"'))
if ($DryRun) {
    $launchArgs
    return
}
& codex @launchArgs ('$multi-agent-dev-v2 ' + $Task)
if ($LASTEXITCODE -ne 0) { throw "Codex exited with $LASTEXITCODE." }
