"""Testes do --instalar: cópia do executável e PATH, sem tocar no sistema real."""

import os
import shutil

import pytest

import instalador
from instalador import instalar, path_com_diretorio


def _exe(tmp_path, nome="soundcloud-downloader"):
    exe = tmp_path / "download" / nome
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"bin")
    return exe


def test_recusa_fora_do_binario(tmp_path):
    saida = []
    codigo = instalar(executable=str(_exe(tmp_path)), frozen=False, platform="linux",
                      env={"PATH": ""}, home=tmp_path, output_fn=saida.append)
    assert codigo == 1
    assert any("executável da Release" in linha for linha in saida)
    assert not (tmp_path / ".local" / "bin" / "soundscraper").exists()


def test_linux_copia_e_avisa_path(tmp_path):
    saida = []
    codigo = instalar(executable=str(_exe(tmp_path)), frozen=True, platform="linux",
                      env={"PATH": "/usr/bin"}, home=tmp_path, output_fn=saida.append)
    destino = tmp_path / ".local" / "bin" / "soundscraper"
    assert codigo == 0
    assert destino.read_bytes() == b"bin"
    if os.name != "nt":
        assert os.access(destino, os.X_OK)
    assert any('export PATH="$HOME/.local/bin:$PATH"' in linha for linha in saida)


def test_linux_sem_aviso_quando_ja_no_path(tmp_path):
    saida = []
    env = {"PATH": os.pathsep.join(["/usr/bin", str(tmp_path / ".local" / "bin")])}
    assert instalar(executable=str(_exe(tmp_path)), frozen=True, platform="linux",
                    env=env, home=tmp_path, output_fn=saida.append) == 0
    assert not any("export PATH" in linha for linha in saida)


def test_ja_instalado_nao_copia(tmp_path, monkeypatch):
    destino = tmp_path / ".local" / "bin" / "soundscraper"
    destino.parent.mkdir(parents=True)
    destino.write_bytes(b"instalado")
    monkeypatch.setattr(shutil, "copy2", lambda *a, **k: pytest.fail("não deveria copiar"))
    saida = []
    assert instalar(executable=str(destino), frozen=True, platform="linux",
                    env={"PATH": str(destino.parent)}, home=tmp_path, output_fn=saida.append) == 0
    assert any("já" in linha for linha in saida)
    assert destino.read_bytes() == b"instalado"


def test_windows_copia_e_atualiza_path(tmp_path):
    chamadas = []
    codigo = instalar(executable=str(_exe(tmp_path, "soundcloud-downloader.exe")), frozen=True,
                      platform="win32", env={"LOCALAPPDATA": str(tmp_path)}, home=tmp_path,
                      path_updater=lambda d: chamadas.append(d) or True, output_fn=lambda _: None)
    pasta = tmp_path / "Programs" / "SoundScraper"
    assert codigo == 0
    assert (pasta / "soundscraper.exe").read_bytes() == b"bin"
    assert chamadas == [pasta]


def test_copia_travada_explica(tmp_path, monkeypatch):
    def travado(*args, **kwargs):
        raise PermissionError("arquivo em uso")

    monkeypatch.setattr(shutil, "copy2", travado)
    saida = []
    assert instalar(executable=str(_exe(tmp_path)), frozen=True, platform="linux",
                    env={"PATH": ""}, home=tmp_path, output_fn=saida.append) == 1
    assert any("Feche" in linha for linha in saida)


def test_path_com_diretorio():
    assert path_com_diretorio(r"C:\A;C:\B", "c:\\b\\") is None
    assert path_com_diretorio(r"C:\A", r"C:\B") == r"C:\A;C:\B"
    assert path_com_diretorio("", r"C:\B") == r"C:\B"
    assert path_com_diretorio("C:\\A;", r"C:\B") == r"C:\A;C:\B"


def test_adicionar_ao_path_preserva_tipo_do_registro(monkeypatch, tmp_path):
    gravado = {}
    monkeypatch.setattr(instalador, "_ler_path_do_usuario", lambda: (r"C:\A", 2))
    monkeypatch.setattr(instalador, "_gravar_path_do_usuario",
                        lambda valor, tipo: gravado.update(valor=valor, tipo=tipo))
    monkeypatch.setattr(instalador, "_avisar_mudanca_de_ambiente", lambda: None)
    assert instalador.adicionar_ao_path_do_usuario(tmp_path) is True
    assert gravado == {"valor": rf"C:\A;{tmp_path}", "tipo": 2}


def test_adicionar_ao_path_nao_duplica(monkeypatch, tmp_path):
    monkeypatch.setattr(instalador, "_ler_path_do_usuario", lambda: (str(tmp_path), 2))
    monkeypatch.setattr(instalador, "_gravar_path_do_usuario",
                        lambda *a: pytest.fail("não deveria gravar"))
    assert instalador.adicionar_ao_path_do_usuario(tmp_path) is False


def test_windows_orienta_fechar_o_aplicativo_do_terminal(tmp_path):
    saida = []
    instalar(executable=str(_exe(tmp_path, "soundcloud-downloader.exe")), frozen=True,
             platform="win32", env={"LOCALAPPDATA": str(tmp_path)}, home=tmp_path,
             path_updater=lambda d: True, output_fn=saida.append)
    assert any("Windows Terminal" in linha for linha in saida)
