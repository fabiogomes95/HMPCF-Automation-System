# Sobe o ambiente de DESENVOLVIMENTO em http://127.0.0.1:8002 (so neste PC)
# ou, com -NaRede, no endereco da rede do hospital (nunca pelo Tailscale).
# Ctrl+C encerra. Nao deixar ligado a toa: o servidor tem pouca memoria.
#   powershell -ExecutionPolicy Bypass -File C:\HMPCF-Dev\scripts\dev\iniciar-dev.ps1
#   -SemBuild  nao remonta as telas
param([switch]$SemBuild, [switch]$NaRede)

$Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Env_ = Join-Path $Raiz "backend\.env"

# Trava: so sobe se o .env for o do Dev. Nunca liga o codigo no banco de verdade.
if (-not (Test-Path $Env_)) { Write-Host "Sem backend\.env nesta pasta." -ForegroundColor Red; exit 1 }
$conf = Get-Content $Env_
if (-not ($conf -contains "POSTGRES_DB=hmpcf_dev") -or -not ($conf -contains "ENVIRONMENT=development")) {
    Write-Host "Este .env nao e o do Dev (banco hmpcf_dev). Nada foi iniciado." -ForegroundColor Red
    exit 1
}
if (Get-NetTCPConnection -LocalPort 8002 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "A porta 8002 ja esta em uso: o Dev ja esta ligado?" -ForegroundColor Yellow
    exit 1
}
if (-not $SemBuild) {
    Push-Location (Join-Path $Raiz "frontend")
    npm run build
    $codigo = $LASTEXITCODE
    Pop-Location
    if ($codigo -ne 0) { Write-Host "As telas nao compilaram." -ForegroundColor Red; exit 1 }
}
$Endereco = "127.0.0.1"
if ($NaRede) {
    # so o endereco da rede local: assim o Tailscale (100.x) nao alcanca
    $Endereco = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -like "192.168.*" } | Sort-Object { $_.PrefixOrigin -ne "Manual" } | Select-Object -First 1).IPAddress
    if (-not $Endereco) { Write-Host "Nao achei o endereco da rede local." -ForegroundColor Red; exit 1 }
}
Write-Host "Dev em http://${Endereco}:8002  (Ctrl+C para encerrar)" -ForegroundColor Yellow
Push-Location (Join-Path $Raiz "backend")
try {
    & ".venv\Scripts\python.exe" -m uvicorn app.main:app --host $Endereco --port 8002 --no-access-log
} finally {
    Pop-Location
    Write-Host "Dev encerrado."
}
