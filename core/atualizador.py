"""``soundscraper --atualizar``: troca o executável em uso pelo da Release mais nova.

A comparação é pelo SHA-256 que o GitHub publica para cada arquivo da Release, então o
binário não precisa saber a própria versão. O download só substitui o executável depois
de o hash conferir.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path

from instalador import COMMAND_NAME, RELEASES_URL


API_URL = (
    "https://api.github.com/repos/"
    "Felipe-Alcantara/SoundScraper-soundcloud_track_scraper_downloader/releases/latest"
)
ASSETS = {
    "win32": "soundcloud-downloader-windows-x86_64.exe",
    "linux": "soundcloud-downloader-linux-x86_64",
}
TIMEOUT = 30


def _abrir(url: str, opener: Callable):
    return opener(urllib.request.Request(url, headers={"User-Agent": COMMAND_NAME}), timeout=TIMEOUT)


def _sha256(caminho: Path) -> str:
    return "sha256:" + hashlib.sha256(caminho.read_bytes()).hexdigest()


def atualizar(
    *,
    executable: str = sys.executable,
    frozen: bool | None = None,
    platform: str = sys.platform,
    opener: Callable = urllib.request.urlopen,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Baixa a Release mais nova e a coloca no lugar do executável. Retorna o código de saída."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    nome = ASSETS.get(platform)
    if not frozen or not nome:
        output_fn("❌ O --atualizar só funciona no executável da Release para Windows ou Linux.")
        output_fn(f"   Releases: {RELEASES_URL}")
        return 1

    destino = Path(executable)
    novo = destino.with_name(destino.name + ".novo")
    antigo = destino.with_name(destino.name + ".antigo")
    try:
        antigo.unlink(missing_ok=True)  # sobra da atualização anterior no Windows
    except OSError:
        pass

    try:
        with _abrir(API_URL, opener) as resposta:
            release = json.load(resposta)
        ativo = next(a for a in release["assets"] if a["name"] == nome)
        versao, digest = release["tag_name"], ativo.get("digest")
        if not digest:
            output_fn(f"❌ A Release {versao} não publica o hash do arquivo; nada foi alterado.")
            output_fn(f"   Baixe à mão em {RELEASES_URL}")
            return 1
        if _sha256(destino) == digest:
            output_fn(f"✅ O `{COMMAND_NAME}` já está na versão mais nova ({versao}).")
            return 0

        output_fn(f"⬇️  Baixando a versão {versao}...")
        soma = hashlib.sha256()
        with _abrir(ativo["browser_download_url"], opener) as resposta, novo.open("wb") as arquivo:
            while bloco := resposta.read(1024 * 1024):
                soma.update(bloco)
                arquivo.write(bloco)
        if "sha256:" + soma.hexdigest() != digest:
            novo.unlink()
            output_fn("❌ O download não confere com o hash da Release; nada foi alterado.")
            return 1

        novo.chmod(0o755)
        # O Windows não deixa sobrescrever um .exe em execução, mas deixa renomeá-lo.
        os.replace(destino, antigo)
        try:
            os.replace(novo, destino)
        except OSError:
            os.replace(antigo, destino)
            raise
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        try:
            novo.unlink(missing_ok=True)
        except OSError:
            pass
        output_fn(f"❌ Não foi possível atualizar: {exc}")
        output_fn(f"   Baixe à mão em {RELEASES_URL}")
        return 1

    try:
        antigo.unlink()
    except OSError:
        pass  # no Windows o antigo está em uso; some na próxima atualização
    output_fn(f"✅ Atualizado para a versão {versao}: {destino}")
    return 0
