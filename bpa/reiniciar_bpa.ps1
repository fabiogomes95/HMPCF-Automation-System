# Fecha o BPA deste notebook, busca a versao nova e liga de novo. Chamado sem
# janela pelo botao "Atualizar" da aba BPA (bpa_local/services/atualizacao.py).
#
# So ASCII: o Windows PowerShell 5.1 le .ps1 sem BOM como ANSI.
param(
    [switch]$Instalar,
    [int]$Porta = 8503,
    [string]$Tarefa = "HMPCF-BPA",
    [string]$Python = (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
    [string]$ServicoServidor = "HMPCF-Backend-Svc"
)

$ErrorActionPreference = "Continue"
$Bpa = $PSScriptRoot

function Status {
    try { Invoke-RestMethod "http://127.0.0.1:$Porta/api/status" -TimeoutSec 3 } catch { $null }
}

$porta_ = Get-NetTCPConnection -LocalPort $Porta -State Listen -ErrorAction SilentlyContinue
if ($porta_) {
    $st = Status
    if ($st -and $st.migracao_auto.situacao -eq "rodando") { Write-Host "Migracao rodando; nada feito."; exit 1 }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($porta_[0].OwningProcess)"
    if ($proc.CommandLine -notmatch "executar\.py|app\.py") { Write-Host "Outro programa usa a porta $Porta."; exit 1 }
    Start-Sleep -Seconds 1   # tempo de o BPA responder ao botao antes de fechar
    Stop-Process -Id $proc.ProcessId -Force
    Start-Sleep -Seconds 2
}

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Bpa "atualizar_bpa.ps1") -Python $Python -Porta $Porta -ServicoServidor $ServicoServidor

# O instalar.ps1 anota em instalado.log qual versao dele ja rodou neste PC
$script = Join-Path $Bpa "instalar.ps1"
$marca = Join-Path $Bpa "instalado.log"
if ($Instalar -and (Test-Path $script)) {
    $feito = ""
    if (Test-Path $marca) { $feito = "$(Get-Content $marca -TotalCount 1)".Trim() }
    if ($feito -ne (Get-FileHash $script).Hash) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $script
        if ($LASTEXITCODE -eq 0) { exit 0 }   # o instalador ja ligou o BPA
        Write-Host "O instalador falhou; ligando o BPA assim mesmo."
    }
}

$espera = 0
if (Get-ScheduledTask -TaskName $Tarefa -ErrorAction SilentlyContinue) {
    Start-ScheduledTask -TaskName $Tarefa -ErrorAction SilentlyContinue
    $espera = 15
}
$pythonw = Join-Path (Split-Path $Python -Parent) "pythonw.exe"
for ($i = 0; $i -lt 90; $i++) {
    if (Status) { exit 0 }
    # sem a tarefa (ou sem permissao nela): sobe direto, igual a tarefa faria
    if ($i -eq $espera) { Start-Process -FilePath $pythonw -ArgumentList "executar.py" -WorkingDirectory $Bpa -WindowStyle Hidden }
    Start-Sleep -Seconds 1
}
Write-Host "O BPA nao respondeu."
exit 2
