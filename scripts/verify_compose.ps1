# Run against the local MockLLM Compose service after docker compose up.
$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:8000'
function Get-ApiJson([string]$path) {
    $response = curl.exe --noproxy '*' -fsS --max-time 5 "$base$path"
    if ($LASTEXITCODE -ne 0) { throw "GET $path failed" }
    $response | ConvertFrom-Json
}

if ((Get-ApiJson '/health').status -ne 'ok') { throw 'API health check failed' }
$html = (curl.exe --noproxy '*' -fsS --max-time 5 "$base/") -join "`n"
if ($LASTEXITCODE -ne 0 -or $html -notmatch 'src="(/assets/[^"]+\.js)"') {
    throw 'Dashboard did not serve its built JavaScript entry point'
}
$asset = $Matches[1]
curl.exe --noproxy '*' -fsS --max-time 5 -o NUL "$base$asset"
if ($LASTEXITCODE -ne 0) { throw "Dashboard asset unavailable: $asset" }
$body = @{ repo_url = 'demo_repos/buggy_calc'; prompt = 'Fix calculator division' } | ConvertTo-Json -Compress
$response = $body | curl.exe --noproxy '*' -fsS --max-time 10 -H 'Content-Type: application/json' --data-binary '@-' "$base/tasks"
if ($LASTEXITCODE -ne 0) { throw 'Task submission failed' }
$task = $response | ConvertFrom-Json
if (!$task.id -or $task.status -ne 'queued') { throw 'Expected a queued task ID' }
$path = "/api/tasks/$($task.id)"
$deadline = [DateTime]::UtcNow.AddMinutes(2)
do {
    $detail = Get-ApiJson $path
    if ($detail.status -in @('succeeded', 'failed', 'cancelled')) { break }
    Start-Sleep -Milliseconds 500
} while ([DateTime]::UtcNow -lt $deadline)
if ($detail.status -ne 'succeeded') { throw "Task $($task.id) ended the check in state $($detail.status)" }
if ($detail.patch -notmatch '(?m)^\+    return left / right\r?$') { throw 'Expected calculator division patch' }
$events = Get-ApiJson "$path/events"
$verified = $events | Where-Object {
    $_.type -eq 'test_summary' -and $_.data.stage -eq 'independent check' -and $_.data.passed -eq 4 -and $_.data.failed -eq 0
}
if (!$verified) { throw 'Missing independent four-test pass' }
Write-Output "Task $($task.id) succeeded. Verified division patch and four passing tests."
