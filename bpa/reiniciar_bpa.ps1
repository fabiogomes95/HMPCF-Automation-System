# Atalho "HMPCF - Atualizar BPA": fecha o BPA deste notebook, busca a versao
# nova e liga de novo, sem reiniciar o Windows.
#
# So ASCII: o Windows PowerShell 5.1 le .ps1 sem BOM como ANSI.
param(
    [int]$Porta = 8503,
    [string]$Tarefa = "HMPCF-BPA",
    [string]$Python = (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
    [string]$ServicoServidor = "HMPCF-Backend-Svc",
    [switch]$SemPausa
)

$ErrorActionPreference = "Continue"
$Bpa  = $PSScriptRoot
$Raiz = Split-Path $Bpa -Parent

function Encerrar($codigo, $msg, $cor) {
    Write-Host ""
    Write-Host $msg -ForegroundColor $cor
    if (-not $SemPausa) { Read-Host "Enter para fechar" | Out-Null }
    exit $codigo
}
function Versao { "$(& git -C $Raiz log -1 --format=%h 2>$null)" }
function Status {
    try { Invoke-RestMethod "http://127.0.0.1:$Porta/api/status" -TimeoutSec 3 } catch { $null }
}

Write-Host "Atualizar o BPA deste notebook" -ForegroundColor Cyan
if (-not $SemPausa) {
    Read-Host "Termine o que estiver gravando ou gerando. Enter para continuar, ou feche a janela" | Out-Null
}

$porta_ = Get-NetTCPConnection -LocalPort $Porta -State Listen -ErrorAction SilentlyContinue
if ($porta_) {
    $st = Status
    if ($st -and $st.migracao_auto.situacao -eq "rodando") {
        Encerrar 1 "A migracao esta rodando. Espere terminar e clique de novo." "Yellow"
    }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($porta_[0].OwningProcess)"
    if ($proc.CommandLine -notmatch "executar\.py|app\.py") {
        Encerrar 1 "Outro programa usa a porta $Porta. Nada foi fechado." "Red"
    }
    Stop-Process -Id $proc.ProcessId -Force
    Start-Sleep -Seconds 2
    Write-Host "BPA fechado."
}

$antes = Versao
Write-Host "Procurando versao nova..."
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Bpa "atualizar_bpa.ps1") -Python $Python -Porta $Porta -ServicoServidor $ServicoServidor
$depois = Versao

Write-Host "Ligando o BPA..."
$espera = 0
if (Get-ScheduledTask -TaskName $Tarefa -ErrorAction SilentlyContinue) {
    Start-ScheduledTask -TaskName $Tarefa -ErrorAction SilentlyContinue
    $espera = 15
}
$pythonw = Join-Path (Split-Path $Python -Parent) "pythonw.exe"
$ligou = $false
for ($i = 0; $i -lt 90; $i++) {
    if (Status) { $ligou = $true; break }
    # sem a tarefa (ou sem permissao nela): sobe direto, igual a tarefa faria
    if ($i -eq $espera) { Start-Process -FilePath $pythonw -ArgumentList "executar.py" -WorkingDirectory $Bpa -WindowStyle Hidden }
    Start-Sleep -Seconds 1
}

$log = Join-Path $Bpa "atualizacao.log"
if (-not $ligou) { Encerrar 2 "O BPA nao respondeu. Veja bpa\bpa_local.log e bpa\atualizacao.log." "Red" }
if ($antes -ne $depois) { Encerrar 0 "BPA atualizado ($antes -> $depois) e ligado. Aperte F5 na tela." "Green" }
if (Test-Path $log) {
    $ultima = Get-Content $log -Tail 1
    if ($ultima -match "^$(Get-Date -Format 'yyyy-MM-dd')") { Write-Host "Aviso de hoje: $ultima" -ForegroundColor Yellow }
}
Encerrar 0 "BPA ligado, na versao $depois (nenhuma versao nova aplicada)." "Green"
