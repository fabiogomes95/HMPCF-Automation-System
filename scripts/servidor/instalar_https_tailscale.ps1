# HTTPS pro celular da diretoria, so pela rede do Tailscale (ver docs/DIRETORIA.md).
#
# Cria o servico HMPCF-Backend-TLS: o MESMO sistema (mesmo banco, mesmo
# codigo) numa segunda porta, 8443, com o certificado do Tailscale. A porta
# 8001 (HTTP da LAN) continua igual. O uvicorn atende o HTTPS direto, sem
# proxy: o IP de origem e o do celular (100.x), entao o login automatico da
# recepcao (so loopback) nunca entra por aqui.
#
# Antes: no painel do Tailscale (DNS) ligar MagicDNS e HTTPS Certificates.
# Rodar como administrador no servidor:
#   powershell -ExecutionPolicy Bypass -File scripts\servidor\instalar_https_tailscale.ps1
# Uma tarefa agendada roda a cada 4 semanas com -SoRenovar (o certificado vale 90 dias).
#
# So ASCII: o Windows PowerShell 5.1 le .ps1 sem BOM como ANSI.
param([switch]$SoRenovar, [int]$Porta = 8443)

# Trava: na pasta do ambiente Dev este script mexeria nos servicos da producao.
$envBackend = Join-Path $PSScriptRoot "..\..\backend\.env"
if ((Test-Path $envBackend) -and (Select-String -Path $envBackend -Pattern "^POSTGRES_DB=hmpcf_dev" -Quiet)) {
    Write-Host "Esta e a pasta do ambiente Dev: rode este script na pasta da producao." -ForegroundColor Red
    exit 1
}

$ErrorActionPreference = "Stop"
$raiz = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$nssm = Join-Path $raiz "nssm\nssm.exe"
$python = Join-Path $raiz "backend\.venv\Scripts\python.exe"
$backend = Join-Path $raiz "backend"
$pasta = "C:\HMPCF\tls"
$cert = Join-Path $pasta "hmpcf.crt"
$chave = Join-Path $pasta "hmpcf.key"
$servico = "HMPCF-Backend-TLS"
$tailscale = "C:\Program Files\Tailscale\tailscale.exe"

foreach ($f in @($nssm, $python, $tailscale)) { if (-not (Test-Path $f)) { throw "Nao encontrado: $f" } }
New-Item -ItemType Directory -Force -Path $pasta | Out-Null

# Nome MagicDNS do servidor, ex.: servidor-hmpcf.tail1234.ts.net
$nome = ((& $tailscale status --json | ConvertFrom-Json).Self.DNSName).TrimEnd(".")
if (-not $nome) { throw "Tailscale sem nome MagicDNS: ligue MagicDNS no painel e entre na conta neste PC" }

& $tailscale cert --cert-file $cert --key-file $chave $nome
if ($LASTEXITCODE -ne 0) { throw "tailscale cert falhou (HTTPS Certificates ligado no painel do Tailscale?)" }
# So administradores e o sistema leem a chave privada
# (SIDs: Administradores e SYSTEM, valem em Windows de qualquer idioma)
icacls $chave /inheritance:r /grant:r "*S-1-5-32-544:F" "*S-1-5-18:F" | Out-Null

if ($SoRenovar) {
    & $nssm restart $servico | Out-Null
    Write-Host "Certificado renovado e $servico reiniciado."
    exit 0
}

if (Get-Service $servico -ErrorAction SilentlyContinue) {
    & $nssm stop $servico | Out-Null
} else {
    & $nssm install $servico $python | Out-Null
}
$params = "-m uvicorn app.main:app --host 0.0.0.0 --port $Porta --ssl-certfile `"$cert`" --ssl-keyfile `"$chave`" --no-access-log"
& $nssm set $servico Application $python | Out-Null
& $nssm set $servico AppParameters $params | Out-Null
& $nssm set $servico AppDirectory $backend | Out-Null
& $nssm set $servico DisplayName "HMPCF Backend HTTPS (Tailscale, diretoria)" | Out-Null
& $nssm set $servico Description "Mesmo sistema da porta 8001, em HTTPS na porta $Porta, so pela rede do Tailscale" | Out-Null
& $nssm set $servico AppStdout (Join-Path $backend "nssm_backend_tls.log") | Out-Null
& $nssm set $servico AppStderr (Join-Path $backend "nssm_backend_tls.log") | Out-Null
& $nssm set $servico AppRotateFiles 1 | Out-Null
& $nssm set $servico AppRotateOnline 0 | Out-Null
& $nssm set $servico AppRotateBytes 10485760 | Out-Null
& $nssm set $servico Start SERVICE_AUTO_START | Out-Null
& $nssm start $servico | Out-Null

# Porta 8443 aberta SO na placa do Tailscale (nunca na LAN nem no roteador)
$regra = "HMPCF HTTPS Tailscale $Porta"
Get-NetFirewallRule -DisplayName $regra -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $regra -Direction Inbound -Protocol TCP -LocalPort $Porta `
    -InterfaceAlias "Tailscale" -Action Allow -Profile Any | Out-Null

# Renovacao: a cada 4 semanas, domingo 04:10
$acao = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -File `"$PSCommandPath`" -SoRenovar"
$quando = New-ScheduledTaskTrigger -Weekly -WeeksInterval 4 -DaysOfWeek Sunday -At 4:10am
Register-ScheduledTask -TaskName "HMPCF Renovar HTTPS Tailscale" -Action $acao -Trigger $quando `
    -User "SYSTEM" -RunLevel Highest -Force | Out-Null

Write-Host ""
Write-Host "Pronto. No celular (Tailscale ligado): https://$nome`:$Porta"
