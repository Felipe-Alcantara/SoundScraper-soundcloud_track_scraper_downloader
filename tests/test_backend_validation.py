"""Testes offline dos contratos de entrada da API."""

import asyncio
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.api.routes.download import DownloadRequest
from backend.api.routes.scraper import ScrapeRequest
from backend.core.validation import normalize_soundcloud_url, validate_track_url


def test_normalize_soundcloud_url_rejects_domain_prefix_attack():
    assert normalize_soundcloud_url("https://soundcloud.com.evil.example/artist") is None


def test_normalize_soundcloud_url_accepts_username_and_removes_query():
    assert normalize_soundcloud_url("artist_01") == "https://soundcloud.com/artist_01"
    assert normalize_soundcloud_url("https://soundcloud.com/artist?ref=clipboard") == (
        "https://soundcloud.com/artist"
    )


def test_validate_track_url_requires_soundcloud_host():
    assert validate_track_url("soundcloud.com/artist/track") == (
        "https://soundcloud.com/artist/track"
    )
    with pytest.raises(ValueError):
        validate_track_url("https://example.com/track")


def test_scrape_request_validates_choice_and_control_characters():
    request = ScrapeRequest(url=" soundcloud.com/artist ", choice="3")
    assert request.url == "soundcloud.com/artist"
    with pytest.raises(ValidationError):
        ScrapeRequest(url="soundcloud.com/artist\n", choice="9")


def test_download_request_normalizes_tracks_and_output_dir():
    request = DownloadRequest(
        tracks=["soundcloud.com/artist/track"],
        output_dir=" /tmp/downloads ",
        format="mp3",
    )
    assert request.tracks == ["https://soundcloud.com/artist/track"]
    assert request.output_dir == "/tmp/downloads"


def _coletar(monkeypatch, destino, collect):
    """Roda a coleta da interface Web com um link curto que leva a ``destino`` (sem rede)."""
    from backend.services import scraper_service
    from scraping import links, pipeline

    eventos = []

    async def enviar(evento):
        eventos.append(evento)

    monkeypatch.setattr(links, "_seguir_redirecionamentos", lambda _url: destino)
    monkeypatch.setattr(pipeline, "collect", collect)
    faixas = asyncio.run(scraper_service.run_scraper("https://on.soundcloud.com/X", "5", enviar))
    return faixas, eventos


def test_scrape_short_link_to_track_is_the_list(monkeypatch):
    faixas, eventos = _coletar(monkeypatch, "https://soundcloud.com/a/faixa?si=1",
                               lambda *_: pytest.fail("não deveria coletar"))
    assert faixas == ["https://soundcloud.com/a/faixa"]
    assert eventos[-1]["type"] == "done"


def test_scrape_short_link_to_set_collects_the_destination(monkeypatch):
    alvos = []

    def collect(alvo, *_):
        alvos.append(alvo)
        return SimpleNamespace(urls=["https://soundcloud.com/a/um"])

    faixas, _ = _coletar(monkeypatch, "https://soundcloud.com/a/sets/disco", collect)
    assert alvos == ["https://soundcloud.com/a/sets/disco"]
    assert faixas == ["https://soundcloud.com/a/um"]


def test_scrape_short_link_outside_soundcloud_is_an_error(monkeypatch):
    faixas, eventos = _coletar(monkeypatch, "https://example.com/x",
                               lambda *_: pytest.fail("não deveria coletar"))
    assert faixas == []
    assert eventos[-1] == {"type": "error", "message": "O link precisa apontar para soundcloud.com."}
