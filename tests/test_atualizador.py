"""Testes do ``soundscraper --atualizar`` (sem rede: o opener é injetado)."""

import hashlib
import io
import json
import os

import pytest

from atualizador import atualizar

NOVO = b"binario novo"
ANTIGO = b"binario antigo"


def _sha(conteudo: bytes) -> str:
    return "sha256:" + hashlib.sha256(conteudo).hexdigest()


def _opener(digest, baixado=NOVO, nome="soundcloud-downloader-windows-x86_64.exe", pedidos=None):
    release = {
        "tag_name": "v9.9.9",
        "assets": [{"name": nome, "digest": digest, "browser_download_url": "https://x/bin"}],
    }

    def abrir(request, timeout):
        if pedidos is not None:
            pedidos.append(request.full_url)
        corpo = baixado if request.full_url == "https://x/bin" else json.dumps(release).encode()
        return io.BytesIO(corpo)

    return abrir


def _rodar(tmp_path, opener, platform="win32", frozen=True):
    exe = tmp_path / "soundscraper.exe"
    exe.write_bytes(ANTIGO)
    saida = []
    codigo = atualizar(
        executable=str(exe), frozen=frozen, platform=platform, opener=opener, output_fn=saida.append
    )
    return codigo, exe, "\n".join(saida)


def test_troca_o_executavel_pela_release_nova(tmp_path):
    codigo, exe, saida = _rodar(tmp_path, _opener(_sha(NOVO)))
    assert codigo == 0
    assert exe.read_bytes() == NOVO
    assert "v9.9.9" in saida
    assert not (tmp_path / "soundscraper.exe.novo").exists()


def test_ja_atualizado_nao_baixa(tmp_path):
    pedidos = []
    codigo, exe, saida = _rodar(tmp_path, _opener(_sha(ANTIGO), pedidos=pedidos))
    assert codigo == 0
    assert exe.read_bytes() == ANTIGO
    assert "já está" in saida
    assert "https://x/bin" not in pedidos


def test_download_que_nao_confere_com_o_hash_e_descartado(tmp_path):
    codigo, exe, saida = _rodar(tmp_path, _opener(_sha(NOVO), baixado=b"corrompido"))
    assert codigo == 1
    assert exe.read_bytes() == ANTIGO
    assert os.listdir(tmp_path) == ["soundscraper.exe"]


def test_release_sem_hash_e_recusada(tmp_path):
    codigo, exe, _ = _rodar(tmp_path, _opener(None))
    assert codigo == 1
    assert exe.read_bytes() == ANTIGO


def test_falha_de_rede_explica_e_mantem_o_executavel(tmp_path):
    def sem_rede(request, timeout):
        raise OSError("sem rede")

    codigo, exe, saida = _rodar(tmp_path, sem_rede)
    assert codigo == 1
    assert exe.read_bytes() == ANTIGO
    assert "releases/latest" in saida


def test_troca_que_falha_devolve_o_antigo(tmp_path, monkeypatch):
    real = os.replace

    def replace(origem, destino):
        if str(origem).endswith(".novo"):
            raise OSError("travado")
        real(origem, destino)

    monkeypatch.setattr(os, "replace", replace)
    codigo, exe, _ = _rodar(tmp_path, _opener(_sha(NOVO)))
    assert codigo == 1
    assert exe.read_bytes() == ANTIGO


@pytest.mark.parametrize("platform,frozen", [("win32", False), ("darwin", True)])
def test_recusa_fora_do_binario_publicado(tmp_path, platform, frozen):
    pedidos = []
    codigo, exe, _ = _rodar(tmp_path, _opener(_sha(NOVO), pedidos=pedidos), platform, frozen)
    assert codigo == 1
    assert exe.read_bytes() == ANTIGO
    assert pedidos == []
