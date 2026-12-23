# Atualiza o BPA deste notebook. Chamado pelo botao "Atualizar" (reiniciar_bpa.ps1),
# com o BPA ja fechado.
# NUNCA impede o BPA de abrir: qualquer problema fica em bpa\atualizacao.log e
# segue com a versao que ja esta no notebook (sai sempre com codigo 0).
#
#   - so avanca a versao (fast-forward) a partir do origin/main
#   - sem internet ou GitHub lento (TimeoutSeg): nao atualiza
#   - nao mexe em arquivo local (.env, lotes, Firebird, logs)
#   - se as dependencias ou o BPA novo falharem, volta para a versao anterior
#
# So ASCII: o Windows PowerShell 5.1 le .ps1 sem BOM como ANSI.
param(
    [string]$Python = (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
    [int]$TimeoutSeg = 10,
    [int]$Porta = 8503,
    [string]$ServicoServidor = "HMPCF-Backend-Svc"
)

$ErrorActionPreference = "Continue"
$Bpa  = $PSScriptRoot
$Raiz = Split-Path $Bpa -Parent
$Log  = Join-Path $Bpa "atualizacao.log"

function Anotar($msg) {
    Add-Content -Path $Log -Value ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg) -Encoding UTF8
}
function Git-Saida { & git -C $Raiz @args 2>&1 | ForEach-Object { "$_" } }

function Baixar {
    # git fetch com prazo: rede ruim nao pode segurar o faturamento
    $p = Start-Process git -ArgumentList "-C `"$Raiz`" fetch --quiet origin main" -PassThru -WindowStyle Hidden
    $null = $p.Handle   # sem isto o ExitCode vem vazio no PowerShell 5.1
    if (-not $p.WaitForExit($TimeoutSeg * 1000)) {
        & taskkill /T /F /PID $p.Id 2>&1 | Out-Null
        return $false
    }
    return ($p.ExitCode -eq 0)
}

function Instalar-Dependencias {
    & $Python -m pip install -q --disable-pip-version-check --timeout 15 --retries 1 -r (Join-Path $Bpa "requirements.txt") 2>&1 |
        ForEach-Object { "$_" } | Add-Content -Path $Log -Encoding UTF8
    return ($LASTEXITCODE -eq 0)
}

function Bpa-Importa {
    # O proprio atualizador e o executar.py tambem: quebrados, o PC nunca mais se atualizaria
    $erros = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile((Join-Path $Bpa "atualizar_bpa.ps1"), [ref]$null, [ref]$erros)
    if (@($erros).Count -gt 0) { Anotar "atualizar_bpa.ps1 novo tem erro de sintaxe."; return $false }
    $modulos = "bpa_local.main"
    if (Test-Path (Join-Path $Bpa "executar.py")) { $modulos = "executar, $modulos" }
    Push-Location $Bpa
    try {
        & $Python -c "import $modulos" 2>&1 | ForEach-Object { "$_" } | Add-Content -Path $Log -Encoding UTF8
        return ($LASTEXITCODE -eq 0)
    } finally { Pop-Location }
}

function Atualizar {
    # No servidor quem atualiza o codigo e o scripts\servidor\atualizar.ps1, nunca este
    if (Get-Service $ServicoServidor -ErrorAction SilentlyContinue) { return }
    if (Get-NetTCPConnection -LocalPort $Porta -State Listen -ErrorAction SilentlyContinue) { return }  # BPA ligado: nao troca o codigo por baixo
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Anotar "Git nao encontrado; sem atualizacao."; return }
    if (-not (Test-Path (Join-Path $Raiz ".git"))) { Anotar "Pasta sem repositorio git; sem atualizacao."; return }

    $ramo = Git-Saida rev-parse --abbrev-ref HEAD
    if ($ramo -ne "main") { Anotar "Ramo '$ramo' (nao e main); sem atualizacao."; return }
    $mexidos = @(Git-Saida status --porcelain --untracked-files=no)
    if ($mexidos.Count -gt 0) { Anotar "Arquivos do sistema alterados neste PC; sem atualizacao: $($mexidos -join ', ')"; return }

    if (-not (Baixar)) { Anotar "Sem internet ou GitHub demorou; segue com a versao local."; return }

    $antes = Git-Saida rev-parse HEAD
    $novo  = Git-Saida rev-parse origin/main
    if ($antes -eq $novo) { return }
    & git -C $Raiz merge-base --is-ancestor $antes $novo 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Anotar "Este PC tem versao diferente do GitHub; sem atualizacao."; return }

    $arquivos = @(Git-Saida diff --name-only $antes $novo)
    $proibidos = @($arquivos | Where-Object { $_ -match "(^|/)\.env$|^bpa/bpa_lotes/.+\.txt$|\.gdb$|\.log$" })
    if ($proibidos.Count -gt 0) { Anotar "A versao nova mexe em arquivo local ($($proibidos -join ', ')); recusada."; return }

    $saida = Git-Saida merge --ff-only --no-overwrite-ignore --quiet origin/main
    if ($LASTEXITCODE -ne 0) { Anotar "Nao consegui aplicar a versao nova: $($saida -join ' | ')"; return }

    $dependencias = $arquivos -contains "bpa/requirements.txt"
    $ok = $true
    if ($dependencias) { $ok = Instalar-Dependencias }
    if ($ok) { $ok = Bpa-Importa }

    if ($ok) { Anotar "Atualizado: $($antes.Substring(0,7)) -> $($novo.Substring(0,7))"; return }

    Anotar "A versao $($novo.Substring(0,7)) FALHOU; voltando para $($antes.Substring(0,7))."
    Git-Saida reset --hard --quiet $antes | Out-Null
    if ($dependencias) { if (-not (Instalar-Dependencias)) { Anotar "Nao consegui reinstalar as dependencias anteriores." } }
}

try {
    $env:GIT_TERMINAL_PROMPT = "0"      # nunca parar pedindo senha
    $env:GCM_INTERACTIVE = "never"
    $env:PYTHONDONTWRITEBYTECODE = "1"
    # A tarefa do Windows e o atalho podem chegar juntos: um atualiza, o outro espera
    $trava = New-Object System.Threading.Mutex($false, "HMPCF-BPA-Atualizar-$Porta")
    try { $minha = $trava.WaitOne(120000) } catch [System.Threading.AbandonedMutexException] { $minha = $true }
    if ($minha) {
        try { Atualizar } finally { $trava.ReleaseMutex() }
    }
} catch {
    Anotar "Erro na atualizacao: $($_.Exception.Message)"
}
exit 0
