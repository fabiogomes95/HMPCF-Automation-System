"""Notas de versão do botão "Atualizar"."""
import subprocess

from bpa_local.services import atualizacao


def test_separa_novidades_de_correcoes_so_do_bpa(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True)

    def commit(arquivo, titulo):
        (tmp_path / arquivo).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / arquivo).write_text(titulo, encoding="utf-8")
        git("add", "-A")
        git("commit", "-m", titulo)

    git("init", "-q")
    commit("bpa/a.py", "feat(bpa): versão instalada")
    git("tag", "instalada")
    commit("bpa/b.py", "feat(bpa): botão de impressão")
    commit("bpa/c.py", "fix: não repete a folha")
    commit("bpa/d.py", "chore(docs): anotação")
    commit("backend/e.py", "feat(diretoria): não é do notebook")
    monkeypatch.setattr(atualizacao, "RAIZ", tmp_path)

    assert atualizacao.notas("instalada", "HEAD") == {
        "novidades": ["Botão de impressão"], "correcoes": ["Não repete a folha"]}
