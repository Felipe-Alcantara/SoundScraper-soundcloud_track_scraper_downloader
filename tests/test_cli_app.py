"""Testes do CLI da Release: argumentos, fila de links e menu (sem rede)."""

import builtins
from pathlib import Path

import pytest

import soundcloud_tracks_downloader as stdl


def _entradas(*respostas):
    """input() falso: devolve as respostas em ordem e depois EOF."""
    fila = list(respostas)

    def ler(_prompt=""):
        if not fila:
            raise EOFError
        return fila.pop(0)

    return ler


@pytest.fixture
def cli(monkeypatch, tmp_path):
    """Isola o main(): sem logger real, sem FFmpeg real e sem downloads."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stdl, "inicializar_logger", lambda verbose=True: None)
    monkeypatch.setattr(stdl, "ensure_ffmpeg", lambda *a, **k: "ffmpeg")
    monkeypatch.setattr(stdl, "open_folder", lambda *a, **k: False)
    chamadas = []

    def baixar(urls, output_dir, audio_format, ffmpeg_path, **kwargs):
        chamadas.append((list(urls), output_dir, audio_format))
        return cli.resultado

    cli.resultado = (1, 0)
    monkeypatch.setattr(stdl, "baixar_urls", baixar)
    cli.chamadas = chamadas
    return cli


def test_modo_direto_faixa_sem_perguntas(cli, monkeypatch):
    monkeypatch.setattr(builtins, "input", lambda *_: pytest.fail("não deveria perguntar"))
    assert stdl.main(["https://soundcloud.com/a/faixa?utm_source=x"]) == 0
    assert cli.chamadas == [(["https://soundcloud.com/a/faixa"], Path("SoundCloud_Downloads"), "mp3")]


def test_modo_direto_formato_e_pasta(cli, tmp_path):
    destino = tmp_path / "m"
    assert stdl.main(["-f", "FLAC", "-p", str(destino), "soundcloud.com/a/faixa"]) == 0
    assert cli.chamadas == [(["https://soundcloud.com/a/faixa"], destino, "flac")]
    assert destino.is_dir()


def test_modo_direto_falha_de_download_retorna_1(cli):
    cli.resultado = (0, 1)
    assert stdl.main(["https://soundcloud.com/a/faixa"]) == 1


def test_modo_direto_link_invalido_retorna_1(cli, capsys):
    assert stdl.main(["https://example.com/x"]) == 1
    assert cli.chamadas == []
    assert "❌" in capsys.readouterr().out


def test_ler_arquivo_ignora_vazios_e_comentarios(tmp_path):
    arquivo = tmp_path / "links.txt"
    arquivo.write_text("﻿# comentário\n\nlink1\n  link2  \n", encoding="utf-8")
    assert stdl.ler_arquivo_links(arquivo) == ["link1", "link2"]


def test_arquivo_baixa_os_links(cli, tmp_path):
    arquivo = tmp_path / "links.txt"
    arquivo.write_text("https://soundcloud.com/a/um\n# x\nhttps://soundcloud.com/a/dois\n", encoding="utf-8")
    assert stdl.main(["--arquivo", str(arquivo)]) == 0
    assert cli.chamadas[0][0] == ["https://soundcloud.com/a/um", "https://soundcloud.com/a/dois"]


def test_arquivo_inexistente_retorna_1(cli, tmp_path, capsys):
    assert stdl.main(["--arquivo", str(tmp_path / "nao.txt")]) == 1
    saida = capsys.readouterr()
    assert "Traceback" not in saida.out + saida.err
    assert cli.chamadas == []


def test_fila_deduplica_link_curto_e_completo():
    def resolver(link):
        return "https://soundcloud.com/a/faixa"

    fila, falhas = stdl.montar_fila(["https://on.soundcloud.com/X", "soundcloud.com/a/faixa"],
                                    resolver=resolver, output_fn=lambda _: None)
    assert (fila, falhas) == (["https://soundcloud.com/a/faixa"], 0)


def test_fila_link_invalido_conta_falha():
    def resolver(link):
        raise ValueError("fora do SoundCloud")

    saida = []
    assert stdl.montar_fila(["x"], resolver=resolver, output_fn=saida.append) == ([], 1)
    assert any("❌" in linha and "fora do SoundCloud" in linha for linha in saida)


def test_fila_link_que_continua_depois_da_falha():
    def resolver(link):
        if "ruim" in link:
            raise ValueError("ruim")
        return link

    fila, falhas = stdl.montar_fila(["ruim", "https://soundcloud.com/a/b"],
                                    resolver=resolver, output_fn=lambda _: None)
    assert (fila, falhas) == (["https://soundcloud.com/a/b"], 1)


def test_fila_set_confirma():
    perguntas = []

    def ler(prompt=""):
        perguntas.append(prompt)
        return "S"

    fila, falhas = stdl.montar_fila(["https://soundcloud.com/a/sets/disco"], input_fn=ler,
                                    output_fn=lambda _: None,
                                    collector=lambda url, escolha: ["u1", "u2"])
    assert (fila, falhas) == (["u1", "u2"], 0)
    assert "2 faixa(s)" in perguntas[0]


def test_fila_set_usa_escolha_de_playlist():
    coletas = []
    stdl.montar_fila(["https://soundcloud.com/a/sets/disco"], input_fn=_entradas(""),
                     output_fn=lambda _: None,
                     collector=lambda url, escolha: coletas.append((url, escolha)) or ["u1"])
    assert coletas == [("https://soundcloud.com/a/sets/disco", "5")]


def test_fila_set_recusado_nao_conta_falha():
    assert stdl.montar_fila(["https://soundcloud.com/a/sets/disco"], input_fn=_entradas("n"),
                            output_fn=lambda _: None,
                            collector=lambda url, escolha: ["u1"]) == ([], 0)


def test_fila_set_eof_pula():
    assert stdl.montar_fila(["https://soundcloud.com/a/sets/disco"], input_fn=_entradas(),
                            output_fn=lambda _: None,
                            collector=lambda url, escolha: ["u1"]) == ([], 0)


def test_fila_set_vazio_conta_falha():
    assert stdl.montar_fila(["https://soundcloud.com/a/sets/disco"], input_fn=_entradas("S"),
                            output_fn=lambda _: None,
                            collector=lambda url, escolha: []) == ([], 1)


def test_fila_perfil_usa_menu_de_7_opcoes():
    coletas = []
    fila, falhas = stdl.montar_fila(["https://soundcloud.com/a/likes"], input_fn=_entradas("3"),
                                    output_fn=lambda _: None,
                                    collector=lambda url, escolha: coletas.append((url, escolha)) or ["u1"])
    assert coletas == [("https://soundcloud.com/a", "3")]
    assert (fila, falhas) == (["u1"], 0)


def test_fila_perfil_eof_pula():
    assert stdl.montar_fila(["https://soundcloud.com/a"], input_fn=_entradas(),
                            output_fn=lambda _: None,
                            collector=lambda url, escolha: pytest.fail("não deveria coletar")) == ([], 0)


@pytest.mark.parametrize(("link", "alvo", "escolha"), [
    ("https://soundcloud.com/a/sets/disco", "https://soundcloud.com/a/sets/disco", "5"),
    ("https://soundcloud.com/a", "https://soundcloud.com/a", "1"),
    ("https://soundcloud.com/a/likes", "https://soundcloud.com/a", "7"),
    ("https://soundcloud.com/a/followers", "https://soundcloud.com/a", "3"),
])
def test_sim_baixa_sem_perguntar(cli, monkeypatch, link, alvo, escolha):
    coletas = []
    monkeypatch.setattr(builtins, "input", lambda *_: pytest.fail("não deveria perguntar"))
    monkeypatch.setattr(stdl, "_coletor_padrao",
                        lambda _out: lambda url, opcao: coletas.append((url, opcao)) or ["u1"])
    assert stdl.main(["--sim", link]) == 0
    assert coletas == [(alvo, escolha)]
    assert cli.chamadas[0][0] == ["u1"]


def test_menu_eof_sai_com_0_e_mostra_banner(cli, monkeypatch, capsys):
    monkeypatch.setattr(builtins, "input", _entradas())
    assert stdl.main([]) == 0
    assert "SOUNDSCRAPER" in capsys.readouterr().out


def test_menu_linha_vazia_depois_eof(cli, monkeypatch):
    monkeypatch.setattr(builtins, "input", _entradas(""))
    assert stdl.main([]) == 0


def test_menu_baixa_por_link_com_destino_dos_argumentos(cli, monkeypatch, tmp_path):
    monkeypatch.setattr(builtins, "input", _entradas("1", "https://soundcloud.com/a/faixa", "N"))
    assert stdl.main(["-f", "mp3", "-p", str(tmp_path / "d")]) == 0
    assert cli.chamadas == [(["https://soundcloud.com/a/faixa"], tmp_path / "d", "mp3")]


def test_menu_instalar(cli, monkeypatch):
    chamadas = []
    monkeypatch.setattr(stdl, "instalar", lambda: chamadas.append(1) or 0)
    monkeypatch.setattr(builtins, "input", _entradas("3", "0"))
    assert stdl.main([]) == 0
    assert chamadas == [1]


def test_instalar_delega(cli, monkeypatch):
    monkeypatch.setattr(stdl, "instalar", lambda: 0)
    assert stdl.main(["--instalar"]) == 0


def test_formato_invalido_retorna_2(cli):
    with pytest.raises(SystemExit) as erro:
        stdl.main(["-f", "wav", "https://soundcloud.com/a/b"])
    assert erro.value.code == 2


def test_arquivo_com_bytes_invalidos_retorna_1(cli, tmp_path):
    arquivo = tmp_path / "links.txt"
    arquivo.write_bytes(b"\xff\xfe\x00lixo")
    assert stdl.main(["--arquivo", str(arquivo)]) == 1


def test_run_cli_repassa_link(monkeypatch):
    import run_cli

    recebidos = []
    monkeypatch.setattr(stdl, "main", lambda argv=None: recebidos.append(argv) or 7)
    assert run_cli.main(["https://soundcloud.com/a/b", "-f", "flac"]) == 7
    assert recebidos == [["https://soundcloud.com/a/b", "-f", "flac"]]


def test_run_cli_download_compat(monkeypatch):
    import run_cli

    recebidos = []
    monkeypatch.setattr(stdl, "main", lambda argv=None: recebidos.append(argv) or 0)
    assert run_cli.main(["download"]) == 0
    assert recebidos == [[]]


def test_pasta_com_til_e_expandida(cli, monkeypatch, tmp_path):
    casa = tmp_path / "casa"
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("USERPROFILE", str(casa))
    assert stdl.main(["-p", "~/musica", "https://soundcloud.com/a/faixa"]) == 0
    assert cli.chamadas[0][1] == casa / "musica"


def test_pasta_invalida_retorna_1_sem_crash(cli, tmp_path, capsys):
    arquivo = tmp_path / "sou_um_arquivo"
    arquivo.write_text("x", encoding="utf-8")
    assert stdl.main(["-p", str(arquivo), "https://soundcloud.com/a/faixa"]) == 1
    assert "❌" in capsys.readouterr().out
    assert cli.chamadas == []


def test_atualizar_chama_o_atualizador_sem_abrir_o_menu(monkeypatch):
    import soundcloud_tracks_downloader as app

    monkeypatch.setattr(app, "atualizar", lambda: 7)
    monkeypatch.setattr(app, "inicializar_logger", lambda **_: None)
    monkeypatch.setattr(app, "_menu", lambda _args: pytest.fail("abriu o menu"))
    assert app.main(["--atualizar"]) == 7
