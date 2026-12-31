# Creates the Secret "sarathi-secrets" with random values. Nothing is written to disk.
# Run once per cluster. It refuses to overwrite: a new DATA_ENCRYPTION_KEY cannot read old data,
# and a new POSTGRES_PASSWORD does not match an existing database.
$ErrorActionPreference = "Stop"

$existing = kubectl get secret sarathi-secrets -n sarathi --ignore-not-found -o name
if ($LASTEXITCODE -ne 0) { throw "kubectl failed. Is the cluster running and the namespace created?" }
if ($existing) { Write-Host "Secret already exists. Nothing changed."; exit 0 }

function Get-RandomBytes([int]$count) {
    $bytes = New-Object byte[] $count
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    return ,$bytes
}
function ConvertTo-UrlSafe([byte[]]$bytes) {
    return [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
}
function ConvertTo-Hex([byte[]]$bytes) {
    return -join ($bytes | ForEach-Object { $_.ToString("x2") })
}

$secretKey     = ConvertTo-UrlSafe (Get-RandomBytes 48)
$encryptionKey = ConvertTo-UrlSafe (Get-RandomBytes 32)   # Fernet key format
$dbPassword    = ConvertTo-Hex (Get-RandomBytes 24)
$adminPassword = ConvertTo-Hex (Get-RandomBytes 8)

kubectl create secret generic sarathi-secrets -n sarathi `
    "--from-literal=SECRET_KEY=$secretKey" `
    "--from-literal=DATA_ENCRYPTION_KEY=$encryptionKey" `
    "--from-literal=ADMIN_USERNAME=admin" `
    "--from-literal=ADMIN_PASSWORD=$adminPassword" `
    "--from-literal=POSTGRES_PASSWORD=$dbPassword" `
    "--from-literal=SARVAM_API_KEY=$env:SARVAM_API_KEY"
if ($LASTEXITCODE -ne 0) { throw "Secret was not created." }

Write-Host ""
Write-Host "Admin login -> username: admin   password: $adminPassword"
Write-Host "Write this password down now."
