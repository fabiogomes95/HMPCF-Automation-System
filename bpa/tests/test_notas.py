"""Notas de versão do botão "Atualizar" (lidas do CHANGELOG.md)."""
from bpa_local.services import atualizacao

CHANGELOG = """# Histórico
## 2.1.0 — 01/02/2027
### Novidades
- Botão novo
### Correções
- Folha certa
## 2.0.1 — 05/01/2027
### Correções
- Outra correção
## 2.0.0 — 23/12/2026
### Novidades
- Já instalado
"""


def test_so_as_versoes_mais_novas_que_a_instalada():
    assert atualizacao.notas(CHANGELOG, "2.0.0") == {
        "novidades": ["Botão novo"], "correcoes": ["Folha certa", "Outra correção"]}
    assert atualizacao.notas(CHANGELOG, "2.1.0") == {"novidades": [], "correcoes": []}


def test_versao_do_repositorio_e_a_do_topo_do_historico():
    texto = (atualizacao.RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    topo = next(linha for linha in texto.splitlines() if linha.startswith("## "))
    assert topo.split()[1] == atualizacao.NUMERO
