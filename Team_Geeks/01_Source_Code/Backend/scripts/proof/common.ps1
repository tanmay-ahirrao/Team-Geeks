# Shared helpers for the failover demos. Works in Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'

function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }

function Assert-LastCommand($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

# A fresh citizen for each demo. The password is random and thrown away.
function New-Citizen($url) {
    $body = @{ username = 'demo_' + [guid]::NewGuid().ToString('N').Substring(0, 10)
               password = 'Demo-' + [guid]::NewGuid().ToString('N') } | ConvertTo-Json
    $r = Invoke-RestMethod -Method Post -Uri "$url/api/auth/register" -ContentType 'application/json' -Body $body -TimeoutSec 30
    return $r.access_token
}

# Sends one complaint. On an error it tries again with the SAME Idempotency-Key,
# so a retry can never create a second ticket.
function Send-Complaint($url, $token, $number) {
    $headers = @{ Authorization = "Bearer $token"; 'Idempotency-Key' = [guid]::NewGuid().ToString('N') }
    $form = @{ description = "Streetlight is not working near the bus stop, demo complaint $number"
               taluka = 'Nanded'; locality = 'Vazirabad' }
    for ($try = 1; $try -le 5; $try++) {
        try {
            $r = Invoke-RestMethod -Method Post -Uri "$url/api/grievances/submit" -Headers $headers -Body $form -TimeoutSec 30
            Write-Host ("   complaint {0} accepted: {1} (attempt {2})" -f $number, $r.reference_no, $try)
            return $r.reference_no
        } catch {
            Write-Host ("   complaint {0} attempt {1} failed: {2}" -f $number, $try, $_.Exception.Message) -ForegroundColor Yellow
            Start-Sleep -Seconds 2
        }
    }
    throw "Complaint $number was never accepted. The citizen saw an error, so it was not promised to them."
}

function Get-RefList($refs) {
    foreach ($r in $refs) { if ($r -notmatch '^GRV-[0-9A-F-]+$') { throw "Unexpected reference number: $r" } }
    return "'" + ($refs -join "','") + "'"
}

# $sql is a script block that runs one query and returns lines of text.
function Confirm-NothingLost($sql, $refs) {
    $list = Get-RefList $refs
    $rows = [int](& $sql "SELECT count(DISTINCT reference_no) FROM grievances WHERE reference_no IN ($list)")
    Write-Host ("Accepted by the app: {0}   Found in the database: {1}" -f @($refs).Count, $rows)
    if ($rows -ne @($refs).Count) { throw "FAIL: complaints are missing from the database" }
    Write-Host "PASS: no accepted complaint was lost" -ForegroundColor Green
}

function Get-JobCount($sql, $refs, $condition) {
    $list = Get-RefList $refs
    return [int](& $sql "SELECT count(*) FROM jobs WHERE complaint_id IN ($list) AND $condition")
}

function Wait-JobsFinished($sql, $refs, $seconds) {
    $end = (Get-Date).AddSeconds($seconds)
    do {
        $left = Get-JobCount $sql $refs "status IN ('pending','processing')"
        if ($left -eq 0) { break }
        Write-Host "   waiting for the worker: $left left"
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $end)
    $done = Get-JobCount $sql $refs "status = 'done'"
    $review = Get-JobCount $sql $refs "status = 'review'"
    Write-Host "Jobs done: $done   sent to officer review: $review   still waiting: $left"
    if (($done + $review) -ne @($refs).Count) { throw "FAIL: the worker did not finish every complaint in time" }
    Write-Host "PASS: the worker processed every complaint" -ForegroundColor Green
}
