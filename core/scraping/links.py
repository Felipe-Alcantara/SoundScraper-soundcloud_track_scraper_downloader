"""Normalização, resolução e classificação de links do SoundCloud.

Puro, exceto ``resolve_link``, que acessa a rede só para links curtos
(``on.soundcloud.com``) e recebe o ``opener`` por injeção para ser testável
offline.
"""

from __future__ import annotations

import http.client
from collections.abc import Callable
from typing import Literal
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


SHORT_LINK_HOSTS = frozenset({"on.soundcloud.com"})
SOUNDCLOUD_HOSTS = frozenset({"soundcloud.com", "www.soundcloud.com", "m.soundcloud.com"})
PROFILE_SECTIONS = frozenset(
    {
        "tracks",
        "popular-tracks",
        "albums",
        "sets",
        "reposts",
        "likes",
        "followers",
        "following",
        "comments",
        "spotlight",
    }
)
LinkKind = Literal["track", "set", "profile"]


def normalize_link(value: str) -> str:
    """Devolve o link sem esquema variável, query, fragmento ou barra final."""
    raw = value.strip()
    if not raw:
        raise ValueError("Nenhum link foi informado.")

    parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
    hostname = (parsed.hostname or "").lower()
    path = "/".join(part for part in parsed.path.split("/") if part)
    if hostname in SHORT_LINK_HOSTS:
        base = "https://on.soundcloud.com"
    elif hostname in SOUNDCLOUD_HOSTS:
        base = "https://soundcloud.com"
    else:
        raise ValueError("O link precisa apontar para soundcloud.com.")
    if not path:
        raise ValueError("O link precisa conter um artista, faixa ou playlist.")
    return f"{base}/{path}"


def classify_link(url: str) -> LinkKind:
    """Classifica um link já normalizado de soundcloud.com."""
    parts = urlsplit(url).path.strip("/").split("/")
    if len(parts) == 1:
        return "profile"
    if parts[1] == "sets" and len(parts) >= 3:
        return "set"
    if parts[1] in PROFILE_SECTIONS:
        return "profile"
    return "track"


def profile_url(url: str) -> str:
    """Reduz qualquer link normalizado ao perfil do artista."""
    return f"https://soundcloud.com/{urlsplit(url).path.strip('/').split('/')[0]}"


def _seguir_redirecionamentos(url: str) -> str:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urlopen(request, timeout=15) as response:
            return response.geturl()
    except HTTPError as exc:
        # O redirecionamento já aconteceu; um 4xx na página final não invalida o destino.
        return exc.url


def resolve_link(value: str, opener: Callable[[str], str] | None = None) -> str:
    """Normaliza o link e, se for curto, troca pelo destino do redirecionamento."""
    link = normalize_link(value)
    if urlsplit(link).hostname not in SHORT_LINK_HOSTS:
        return link

    try:
        final = (opener or _seguir_redirecionamentos)(link)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise ValueError(f"Não foi possível abrir o link curto {link}: {exc}") from exc

    resolved = normalize_link(final)
    if urlsplit(resolved).hostname in SHORT_LINK_HOSTS:
        raise ValueError(f"O link curto {link} não levou a uma página do SoundCloud.")
    return resolved
