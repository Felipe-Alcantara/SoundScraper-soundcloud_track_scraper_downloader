"""Laço de download do CLI: uma linha por faixa e progresso legível.

As opções comuns continuam em ``options.build_ydl_options`` (compartilhadas com
o backend); aqui só se silencia o log cru do yt-dlp para o terminal.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from .metadata import AddCustomMetadataPP
from .options import build_ydl_options, rename_downloaded_files


LIMPA_LINHA = "\r" + " " * 40 + "\r"
_CORES_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class _SemLog:
    """Logger do yt-dlp que descarta tudo: o CLI relata cada faixa por conta própria.

    Só ``quiet`` não basta: o yt-dlp ainda escreve os erros no stderr.
    """

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        pass

    def error(self, msg: str) -> None:
        pass


def formatar_progresso(evento: dict[str, Any]) -> str | None:
    """Linha de progresso para um evento do ``progress_hook`` do yt-dlp."""
    if evento.get("status") != "downloading":
        return None
    total = evento.get("total_bytes") or evento.get("total_bytes_estimate")
    if not total:
        return None
    porcentagem = 100 * evento.get("downloaded_bytes", 0) / total
    return f"   ↓ {porcentagem:3.0f}% de {total / 1_048_576:.1f} MB"


def _motivo(exc: Exception) -> str:
    texto = _CORES_ANSI.sub("", str(exc)).strip()
    primeira_linha = (texto.splitlines() or [type(exc).__name__])[0]
    return primeira_linha.removeprefix("ERROR: ")


def _hook_de_progresso() -> Callable[[dict[str, Any]], None]:
    def hook(evento: dict[str, Any]) -> None:
        linha = formatar_progresso(evento)
        if linha:
            print(f"\r{linha}", end="", flush=True)
        elif evento.get("status") == "finished":
            print(LIMPA_LINHA, end="", flush=True)

    return hook


def baixar_urls(
    urls: Sequence[str],
    output_dir: Path,
    audio_format: str,
    ffmpeg_path: str | None,
    *,
    output_fn: Callable[[str], None] = print,
    mostrar_progresso: bool | None = None,
    ydl_factory: Callable[[dict[str, Any]], Any] | None = None,
) -> tuple[int, int]:
    """Baixa as URLs em sequência e devolve ``(sucessos, falhas)``."""
    if ydl_factory is None:
        import yt_dlp

        ydl_factory = yt_dlp.YoutubeDL
    if mostrar_progresso is None:
        mostrar_progresso = sys.stdout.isatty()

    options = build_ydl_options(output_dir, audio_format, ffmpeg_path)
    options.update(quiet=True, no_warnings=True, noprogress=True, logger=_SemLog())
    if mostrar_progresso:
        options["progress_hooks"] = [_hook_de_progresso()]

    ja_existiam = frozenset(os.listdir(output_dir))
    sucessos = falhas = 0
    total = len(urls)
    for indice, url in enumerate(urls, start=1):
        output_fn(f"[{indice}/{total}] ⬇️  {url}")
        try:
            with ydl_factory(options) as ydl:
                ydl.add_post_processor(AddCustomMetadataPP(), when="pre_process")
                info = ydl.extract_info(url, download=True) or {}
        except Exception as exc:
            if mostrar_progresso:
                print(LIMPA_LINHA, end="", flush=True)
            output_fn(f"   ❌ {_motivo(exc)}")
            falhas += 1
            continue
        output_fn(f"   ✅ {info.get('title') or url}")
        rename_downloaded_files(output_dir, log=output_fn, ignorar=ja_existiam)
        sucessos += 1
    return sucessos, falhas
