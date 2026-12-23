"""Cria o atalho "HMPCF - Atualizar BPA" em notebooks instalados antes de ele existir.

Assim a atualização automática basta: não precisa rodar o instalar.ps1 de novo.
Só age onde o atalho "HMPCF - BPA" já está (notebook instalado)."""
import os
import subprocess
import sys
import threading

BPA_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Caminhos vão por variável de ambiente: acento e espaço não quebram o comando.
# O mesmo atalho do instalar.ps1.
_SCRIPT = r"""
$mesa = $env:HMPCF_MESA
if (-not $mesa) { $mesa = [Environment]::GetFolderPath('Desktop') }
$novo = Join-Path $mesa 'HMPCF - Atualizar BPA.lnk'
if ((Test-Path $novo) -or -not (Test-Path (Join-Path $mesa 'HMPCF - BPA.lnk'))) { exit }
$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($novo)
$lnk.TargetPath = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
$lnk.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $env:HMPCF_BPA 'reiniciar_bpa.ps1') + '"'
$lnk.WorkingDirectory = $env:HMPCF_BPA
$lnk.IconLocation = (Join-Path $env:WINDIR 'System32\imageres.dll') + ',228'
$lnk.Description = 'Fecha o BPA, busca a versao nova e liga de novo'
$lnk.Save()
"""


def criar(mesa: str = "") -> None:
    if sys.platform != "win32":
        return
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", _SCRIPT], timeout=60,
                       env={**os.environ, "HMPCF_BPA": BPA_DIR, "HMPCF_MESA": mesa},
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception as erro:  # atalho é conforto: nunca atrapalha o BPA
        print(f"  Não criei o atalho de atualizar: {erro}")


def criar_em_segundo_plano() -> None:
    threading.Thread(target=criar, name="atalho", daemon=True).start()
