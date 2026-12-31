# Failover demo for Kubernetes (namespace sarathi, deployments api and worker). Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\proof\failover-k8s.ps1
param(
    [string]$Url = 'http://localhost:8080',
    [string]$Namespace = 'sarathi',
    [string]$DbTarget = '',           # e.g. deployment/db or statefulset/db; found automatically when empty
    [ValidateSet('all', 'api', 'worker')][string]$Demo = 'all'
)
. "$PSScriptRoot\common.ps1"

if (-not $DbTarget) {
    foreach ($kind in 'deployment', 'statefulset') {
        $found = kubectl get $kind -n $Namespace -o name
        Assert-LastCommand 'kubectl get'
        if (@($found) -match '/db$') { $DbTarget = "$kind/db"; break }
    }
    if (-not $DbTarget) { throw "Database not found. Pass it, e.g. -DbTarget statefulset/postgres" }
}

$sql = { param($q)
    $out = kubectl exec -n $Namespace $DbTarget -- psql -U grievance -d grievance -At -c $q
    Assert-LastCommand 'database query'
    return $out
}

function Get-Pods($deployment) {
    $d = (kubectl get deployment $deployment -n $Namespace -o json) -join "`n" | ConvertFrom-Json
    Assert-LastCommand "kubectl get deployment $deployment"
    $selector = ($d.spec.selector.matchLabels.PSObject.Properties | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join ','
    return @(kubectl get pods -n $Namespace -l $selector -o name)
}

if ($Demo -ne 'worker') {
    Step "Demo 1: delete one api pod"
    $pods = @(Get-Pods 'api')
    if ($pods.Count -lt 2) { throw "Need 2 api pods, found $($pods.Count)" }
    $token = New-Citizen $Url
    $refs = @()
    1..2 | ForEach-Object { $refs += Send-Complaint $Url $token $_ }
    Step "Deleting $($pods[0]) (Kubernetes will create a replacement)"
    kubectl delete $pods[0] -n $Namespace --wait=false
    Assert-LastCommand 'kubectl delete pod'
    3..7 | ForEach-Object { $refs += Send-Complaint $Url $token $_; Start-Sleep -Seconds 1 }
    kubectl rollout status deployment/api -n $Namespace --timeout=180s
    Assert-LastCommand 'api rollout'
    kubectl get pods -n $Namespace
    Confirm-NothingLost $sql $refs
}

if ($Demo -ne 'api') {
    Step "Demo 2: stop the worker, file complaints, start the worker"
    $replicas = kubectl get deployment worker -n $Namespace -o 'jsonpath={.spec.replicas}'
    Assert-LastCommand 'kubectl get deployment worker'
    if ([int]$replicas -lt 1) { $replicas = 1 }
    $token = New-Citizen $Url
    $refs = @()
    kubectl scale deployment/worker -n $Namespace --replicas=0
    Assert-LastCommand 'scale worker to 0'
    try {
        $end = (Get-Date).AddSeconds(90)
        while (@(Get-Pods 'worker').Count -gt 0) {
            if ((Get-Date) -gt $end) { throw "The worker pod did not stop" }
            Start-Sleep -Seconds 2
        }
        1..5 | ForEach-Object { $refs += Send-Complaint $Url $token $_ }
        Confirm-NothingLost $sql $refs
        $pending = Get-JobCount $sql $refs "status = 'pending'"
        Write-Host "Jobs waiting in the database while the worker is off: $pending"
        if ($pending -ne $refs.Count) { throw "Expected $($refs.Count) waiting jobs" }
    } finally {
        Step "Starting the worker again"
        kubectl scale deployment/worker -n $Namespace --replicas=$replicas
    }
    Wait-JobsFinished $sql $refs 180
}
