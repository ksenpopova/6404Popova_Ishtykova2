# Generate local credentials once. Never overwrite an existing .env.
$ErrorActionPreference = 'Stop'
$file = Join-Path $PSScriptRoot '../.env'
if (Test-Path -LiteralPath $file) {
    Write-Output 'Keeping existing .env'
    return
}
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $lines = foreach ($key in 'DB_PASSWORD','MQ_PASSWORD','JWT_SECRET_KEY','AGENT_REGISTRATION_CODE') {
        $bytes = New-Object byte[] 32
        $rng.GetBytes($bytes)
        "$key=$([BitConverter]::ToString($bytes).Replace('-', ''))"
    }
    New-Item -Path $file -ItemType File -Value ($lines -join "`n") | Out-Null
} finally {
    $rng.Dispose()
}
