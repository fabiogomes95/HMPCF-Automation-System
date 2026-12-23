"""Botão "Atualizar" (bpa/reiniciar_bpa.ps1 e o serviço que o chama), com um BPA de mentira."""
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from tests.test_atualizar_bpa import git, porta_livre, publicar, repos  # noqa: F401 (fixture)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="script do Windows")

BPA = Path(__file__).resolve().parents[1]

# Responde /api/status como o BPA; a porta e a situação vêm de arquivos locais
FALSO = """
import http.server, json, pathlib
AQUI = pathlib.Path(__file__).parent
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        sit = AQUI / "situacao.log"
        corpo = json.dumps({"migracao_auto": {"situacao": sit.read_text() if sit.exists() else "feita"}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(corpo)
    def log_message(self, *a): pass
if __name__ == "__main__":
    http.server.HTTPServer(("127.0.0.1", int((AQUI / "porta.log").read_text())), H).serve_forever()
"""


def no_ar(porta):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/status", timeout=1) as r:
            return json.load(r)
    except OSError:
        return None


def esperar(porta):
    for _ in range(100):
        if no_ar(porta):
            return True
        time.sleep(0.1)
    return False


def derrubar(porta):
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Get-NetTCPConnection -LocalPort {porta} -State Listen -ErrorAction SilentlyContinue | "
                    "ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }"], capture_output=True)


@pytest.fixture
def notebook(repos):  # noqa: F811
    autor, note = repos
    for nome in ("reiniciar_bpa.ps1",):
        shutil.copy(BPA / nome, autor / "bpa" / nome)
    publicar(autor, {"bpa/executar.py": FALSO, "bpa/reiniciar_bpa.ps1": (BPA / "reiniciar_bpa.ps1").read_text()})
    git(note, "pull", "-q", "--ff-only")
    porta = porta_livre()
    (note / "bpa" / "porta.log").write_text(str(porta))
    ligado = subprocess.Popen([sys.executable, "executar.py"], cwd=note / "bpa")
    assert esperar(porta)
    yield autor, note, porta, ligado
    ligado.kill()
    derrubar(porta)


def reiniciar(note, porta, instalar=False):
    # saída pra DEVNULL: o BPA religado herda o canal e prenderia a captura
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(note / "bpa" / "reiniciar_bpa.ps1"), "-Porta", str(porta), "-Python", sys.executable,
                           "-Tarefa", "nao-existe", "-ServicoServidor", "nao-existe", *(["-Instalar"] if instalar else [])],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=200).returncode


def test_fecha_atualiza_e_liga_de_novo(notebook):
    autor, note, porta, ligado = notebook
    novo = publicar(autor, {"bpa/bpa_local/main.py": "VERSAO = 2\n"})
    assert reiniciar(note, porta) == 0
    assert git(note, "rev-parse", "HEAD") == novo
    assert ligado.wait(timeout=5) is not None  # o antigo foi fechado
    assert no_ar(porta)                        # e outro está no lugar


def test_nao_fecha_com_migracao_rodando(notebook):
    _, note, porta, ligado = notebook
    (note / "bpa" / "situacao.log").write_text("rodando")
    assert reiniciar(note, porta) == 1
    assert ligado.poll() is None


# Instalador de mentira: só registra que rodou e deixa a marca, como o de verdade
INSTALAR = """
Set-Content (Join-Path $PSScriptRoot "rodou.log") "sim"
Set-Content (Join-Path $PSScriptRoot "instalado.log") (Get-FileHash $PSCommandPath).Hash
"""


@pytest.mark.parametrize("instalar,rodou", [(True, True), (False, False)])
def test_instalador_so_roda_quando_confirmado(notebook, instalar, rodou):
    autor, note, porta, _ = notebook
    publicar(autor, {"bpa/instalar.ps1": INSTALAR})
    assert reiniciar(note, porta, instalar) == 0
    assert (note / "bpa" / "rodou.log").exists() is rodou


def test_instalador_ja_rodado_nao_roda_de_novo(notebook):
    autor, note, porta, _ = notebook
    publicar(autor, {"bpa/instalar.ps1": INSTALAR})
    reiniciar(note, porta, True)
    (note / "bpa" / "rodou.log").unlink()
    assert reiniciar(note, porta, True) == 0
    assert not (note / "bpa" / "rodou.log").exists()
    assert no_ar(porta)


def test_bpa_dispara_a_propria_atualizacao(notebook, monkeypatch):
    """O caso do botão: quem chama o script é o próprio BPA, que o script fecha."""
    autor, note, porta, ligado = notebook
    novo = publicar(autor, {"bpa/bpa_local/main.py": "VERSAO = 3\n"})
    ligado.kill()
    ligado.wait()
    # BPA de mentira que, ao receber o pedido, chama o serviço de verdade
    chama = FALSO.replace("    def log_message", """    def do_POST(self):
        import sys, types
        sys.path.insert(0, %r)
        from bpa_local import config
        from bpa_local.services import atualizacao
        config.BASE = AQUI
        atualizacao.aplicar(False, ("-Porta", (AQUI / "porta.log").read_text(), "-Python", sys.executable,
                                    "-Tarefa", "nao-existe", "-ServicoServidor", "nao-existe"))
        self.send_response(200); self.end_headers()
    def log_message""" % str(BPA))
    (note / "bpa" / "executar.py").write_text(chama, encoding="utf-8")
    git(note, "update-index", "--assume-unchanged", "bpa/executar.py")
    antigo = subprocess.Popen([sys.executable, "executar.py"], cwd=note / "bpa")
    try:
        assert esperar(porta)
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{porta}/", method="POST"), timeout=10)
        assert antigo.wait(timeout=60) is not None
        for _ in range(600):
            if git(note, "rev-parse", "HEAD") == novo and no_ar(porta):
                break
            time.sleep(0.1)
        assert git(note, "rev-parse", "HEAD") == novo
        assert no_ar(porta)
    finally:
        antigo.kill()
