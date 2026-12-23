"""Atalho "HMPCF - Atualizar BPA" (bpa/reiniciar_bpa.ps1), com um BPA de mentira."""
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


def reiniciar(note, porta):
    # saída pra DEVNULL: o BPA religado herda o canal e prenderia a captura
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(note / "bpa" / "reiniciar_bpa.ps1"), "-Porta", str(porta), "-Python", sys.executable,
                           "-Tarefa", "nao-existe", "-ServicoServidor", "nao-existe", "-SemPausa"],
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
