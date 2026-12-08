"""Testes de normalização, resolução e classificação de links do SoundCloud."""

import pytest

from scraping.links import classify_link, normalize_link, profile_url, resolve_link


@pytest.mark.parametrize(
    "raw, esperado",
    [
        ("soundcloud.com/a/b?utm_source=x#t", "https://soundcloud.com/a/b"),
        ("https://m.soundcloud.com/a/b/", "https://soundcloud.com/a/b"),
        ("https://www.soundcloud.com/a", "https://soundcloud.com/a"),
        ("on.soundcloud.com/UVdJ?x=1", "https://on.soundcloud.com/UVdJ"),
    ],
)
def test_normalize_link(raw, esperado):
    assert normalize_link(raw) == esperado


@pytest.mark.parametrize(
    "raw",
    ["", "   ", "https://evil.com/a", "https://soundcloud.com", "https://soundcloud.com.evil.com/a"],
)
def test_normalize_link_recusa(raw):
    with pytest.raises(ValueError):
        normalize_link(raw)


@pytest.mark.parametrize(
    "url, tipo",
    [
        ("https://soundcloud.com/a", "profile"),
        ("https://soundcloud.com/a/tracks", "profile"),
        ("https://soundcloud.com/a/likes", "profile"),
        ("https://soundcloud.com/a/sets", "profile"),
        ("https://soundcloud.com/a/sets/disco", "set"),
        ("https://soundcloud.com/a/faixa", "track"),
        ("https://soundcloud.com/a/faixa/s-AbC12", "track"),
    ],
)
def test_classify_link(url, tipo):
    assert classify_link(url) == tipo


def test_resolve_link_curto_remove_rastreamento():
    final = (
        "https://soundcloud.com/atlanticrecords/internet-tar-19"
        "?utm_source=clipboard&si=8b7d"
    )
    resolvido = resolve_link("https://on.soundcloud.com/UVdJAq4KBuzU92WpEk", opener=lambda u: final)
    assert resolvido == "https://soundcloud.com/atlanticrecords/internet-tar-19"


def test_resolve_link_nao_curto_nao_usa_rede():
    def opener(url):
        raise AssertionError("não deveria acessar a rede")

    assert resolve_link("soundcloud.com/a/b", opener=opener) == "https://soundcloud.com/a/b"


def test_resolve_link_destino_fora_do_soundcloud():
    with pytest.raises(ValueError):
        resolve_link("https://on.soundcloud.com/X", opener=lambda u: "https://example.com/x")


def test_resolve_link_sem_redirecionar():
    with pytest.raises(ValueError):
        resolve_link("https://on.soundcloud.com/X", opener=lambda u: u)


def test_resolve_link_falha_de_rede():
    def opener(url):
        raise OSError("timeout")

    with pytest.raises(ValueError, match="link curto"):
        resolve_link("https://on.soundcloud.com/X", opener=opener)


def test_profile_url():
    assert profile_url("https://soundcloud.com/a/sets/x") == "https://soundcloud.com/a"


def test_resolve_link_erro_de_protocolo_http():
    import http.client

    def opener(url):
        raise http.client.BadStatusLine("lixo")

    with pytest.raises(ValueError, match="link curto"):
        resolve_link("https://on.soundcloud.com/X", opener=opener)


def test_resolve_link_usa_destino_mesmo_com_erro_http_na_pagina_final(monkeypatch):
    from urllib.error import HTTPError

    import scraping.links as links

    def urlopen(request, timeout=None):
        raise HTTPError("https://soundcloud.com/a/b?si=1", 404, "Not Found", {}, None)

    monkeypatch.setattr(links, "urlopen", urlopen)
    assert resolve_link("https://on.soundcloud.com/X") == "https://soundcloud.com/a/b"
