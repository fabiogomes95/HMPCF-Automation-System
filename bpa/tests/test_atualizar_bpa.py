"""Atualização automática do BPA nos notebooks (bpa/atualizar_bpa.ps1), com
repositórios git de mentira: o "GitHub" é uma pasta local."""
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="script do Windows")

SCRIPT = Path(__file__).resolve().parents[1] / "atualizar_bpa.ps1"


def git(pasta, *args):
    return subprocess.run(["git", "-C", str(pasta), *args], check=True, capture_output=True, text=True).stdout.strip()


def gravar(pasta, nome, texto):
    arq = pasta / nome
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(texto, encoding="utf-8")


def publicar(autor, arquivos):
    for nome, texto in arquivos.items():
        gravar(autor, nome, texto)
        git(autor, "add", "-f", nome)
    git(autor, "commit", "-m", "versao nova")
    git(autor, "push", "-q", "origin", "main")
    return git(autor, "rev-parse", "HEAD")


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def repos(tmp_path):
    origem, autor, note = tmp_path / "github.git", tmp_path / "autor", tmp_path / "notebook"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origem)], check=True)
    subprocess.run(["git", "clone", "-q", str(origem), str(autor)], check=True, capture_output=True)
    for chave, valor in (("user.name", "t"), ("user.email", "t@t"), ("core.autocrlf", "false")):
        git(autor, "config", chave, valor)
    git(autor, "checkout", "-q", "-b", "main")
    (autor / "bpa").mkdir()
    shutil.copy(SCRIPT, autor / "bpa" / SCRIPT.name)
    git(autor, "add", "bpa")
    publicar(autor, {".gitignore": ".env\n*.log\nbpa/bpa_lotes/*.txt\n", "bpa/requirements.txt": "",
                     "bpa/bpa_local/__init__.py": "", "bpa/bpa_local/main.py": "VERSAO = 1\n"})
    subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", str(origem), str(note)], check=True, capture_output=True)
    gravar(note, "bpa/.env", "SEGREDO=local\n")
    gravar(note, "bpa/bpa_lotes/01-01-2026.txt", "lote local\n")
    return autor, note


def atualizar(note, porta=None, prazo=10, servico="nao-existe"):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(note / "bpa" / SCRIPT.name),
                        "-Python", sys.executable, "-Porta", str(porta or porta_livre()), "-TimeoutSeg", str(prazo),
                        "-ServicoServidor", servico],
                       capture_output=True, timeout=120)
    assert r.returncode == 0
    log = note / "bpa" / "atualizacao.log"
    return log.read_text(encoding="utf-8-sig") if log.exists() else ""


def locais_intactos(note):
    assert (note / "bpa/.env").read_text(encoding="utf-8") == "SEGREDO=local\n"
    assert (note / "bpa/bpa_lotes/01-01-2026.txt").read_text(encoding="utf-8") == "lote local\n"


def test_atualiza_sem_tocar_nos_arquivos_locais(repos):
    autor, note = repos
    novo = publicar(autor, {"bpa/bpa_local/main.py": "VERSAO = 2\n"})
    assert "Atualizado" in atualizar(note)
    assert git(note, "rev-parse", "HEAD") == novo
    locais_intactos(note)


@pytest.mark.parametrize("arquivos", [
    {"bpa/bpa_local/main.py": "import modulo_que_nao_existe\n"},
    {"bpa/requirements.txt": "./pasta-que-nao-existe\n"},
    {"bpa/executar.py": "def quebrado(:\n"},
    {"bpa/atualizar_bpa.ps1": "function {{{\n"},
])
def test_versao_quebrada_volta_para_a_anterior(repos, arquivos):
    autor, note = repos
    antes = git(note, "rev-parse", "HEAD")
    publicar(autor, arquivos)
    assert "FALHOU" in atualizar(note)
    assert git(note, "rev-parse", "HEAD") == antes
    assert git(note, "status", "--porcelain", "--untracked-files=no") == ""
    locais_intactos(note)


def test_sem_internet_segue_com_a_versao_local(repos, tmp_path):
    _, note = repos
    git(note, "remote", "set-url", "origin", str(tmp_path / "nao-existe"))
    assert "segue com a versao local" in atualizar(note)


def test_github_lento_respeita_o_prazo(repos):
    _, note = repos
    mudo = socket.socket()
    mudo.bind(("127.0.0.1", 0))
    mudo.listen()  # aceita a conexão e nunca responde
    try:
        git(note, "remote", "set-url", "origin", f"http://127.0.0.1:{mudo.getsockname()[1]}/r.git")
        inicio = time.monotonic()
        assert "demorou" in atualizar(note, prazo=3)
        assert time.monotonic() - inicio < 30
    finally:
        mudo.close()


def test_arquivo_mexido_no_notebook_nao_e_sobrescrito(repos):
    autor, note = repos
    publicar(autor, {"bpa/bpa_local/main.py": "VERSAO = 2\n"})
    gravar(note, "bpa/bpa_local/main.py", "VERSAO = 'mexido aqui'\n")
    assert "alterados neste PC" in atualizar(note)
    assert "mexido aqui" in (note / "bpa/bpa_local/main.py").read_text(encoding="utf-8")


def test_versao_que_traz_env_ou_lote_e_recusada(repos):
    autor, note = repos
    antes = git(note, "rev-parse", "HEAD")
    publicar(autor, {"bpa/.env": "SEGREDO=do github\n"})
    assert "recusada" in atualizar(note)
    assert git(note, "rev-parse", "HEAD") == antes
    locais_intactos(note)


def test_bpa_ligado_nao_troca_o_codigo(repos):
    autor, note = repos
    antes = git(note, "rev-parse", "HEAD")
    publicar(autor, {"bpa/bpa_local/main.py": "VERSAO = 2\n"})
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        atualizar(note, porta=s.getsockname()[1])
    assert git(note, "rev-parse", "HEAD") == antes


def test_no_servidor_nao_mexe_no_codigo(repos):
    autor, note = repos
    antes = git(note, "rev-parse", "HEAD")
    publicar(autor, {"bpa/bpa_local/main.py": "VERSAO = 2\n"})
    atualizar(note, servico="EventLog")  # um serviço que existe em todo Windows
    assert git(note, "rev-parse", "HEAD") == antes
