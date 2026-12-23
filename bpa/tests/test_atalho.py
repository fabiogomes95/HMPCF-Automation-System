import sys

import pytest

from bpa_local.services import atalho

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="atalho do Windows")


def test_cria_so_no_notebook_ja_instalado(tmp_path):
    novo = tmp_path / "HMPCF - Atualizar BPA.lnk"
    atalho.criar(str(tmp_path))
    assert not novo.exists()  # sem o atalho "HMPCF - BPA": não é notebook instalado

    (tmp_path / "HMPCF - BPA.lnk").write_bytes(b"x")
    atalho.criar(str(tmp_path))
    assert novo.stat().st_size > 0


def test_nao_sobrescreve_o_que_ja_existe(tmp_path):
    (tmp_path / "HMPCF - BPA.lnk").write_bytes(b"x")
    novo = tmp_path / "HMPCF - Atualizar BPA.lnk"
    novo.write_bytes(b"meu")
    atalho.criar(str(tmp_path))
    assert novo.read_bytes() == b"meu"
