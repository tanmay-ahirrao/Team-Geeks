# Failover demo for Docker Compose. Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\proof\failover-compose.ps1
param(
    [string]$Url = 'http://localhost:8080',
    [ValidateSet('all', 'api', 'worker')][string]$Demo = 'all'
)
. "$PSScriptRoot\common.ps1"

$sql = { param($q)
    $out = docker compose exec -T db psql -U grievance -d grievance -At -c $q
    Assert-LastCommand 'database query'
    return $out
}

if ($Demo -ne 'worker') {
    Step "Demo 1: stop one api copy"
    $copies = @(docker compose ps -q api)
    Assert-LastCommand 'docker compose ps'
    if ($copies.Count -lt 2) { throw "Need 2 running api copies, found $($copies.Count). Start with: docker compose up -d" }
    $token = New-Citizen $Url
    $refs = @()
    1..2 | ForEach-Object { $refs += Send-Complaint $Url $token $_ }
    Step "Stopping one api copy"
    docker stop $copies[0] | Out-Null
    Assert-LastCommand 'docker stop'
    try {
        3..7 | ForEach-Object { $refs += Send-Complaint $Url $token $_ }
    } finally {
        Step "Starting the stopped copy again"
        docker start $copies[0] | Out-Null
    }
    Confirm-NothingLost $sql $refs
}

if ($Demo -ne 'api') {
    Step "Demo 2: stop the worker, file complaints, start the worker"
    $token = New-Citizen $Url
    $refs = @()
    docker compose stop worker
    Assert-LastCommand 'docker compose stop worker'
    try {
        1..5 | ForEach-Object { $refs += Send-Complaint $Url $token $_ }
        Confirm-NothingLost $sql $refs
        $pending = Get-JobCount $sql $refs "status = 'pending'"
        Write-Host "Jobs waiting in the database while the worker is off: $pending"
        if ($pending -ne $refs.Count) { throw "Expected $($refs.Count) waiting jobs. Is another worker running?" }
    } finally {
        Step "Starting the worker again"
        docker compose start worker
    }
    Wait-JobsFinished $sql $refs 120
}
