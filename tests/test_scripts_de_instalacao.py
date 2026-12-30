"""Testes dos scripts de instalação de uma linha, com o download substituído.

O ``install.sh`` roda nos testes do Linux e o ``install.ps1`` nos do Windows.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
BINARIO = b'#!/bin/sh\necho "rodou $@" > "$MARCA"\n'


def _release(nome, digest):
    ativo = {"name": nome, "digest": digest, "browser_download_url": "https://x/bin"}
    return json.dumps({"tag_name": "v9.9.9", "assets": [ativo]}, indent=2)


def _rodar_sh(tmp_path, digest, sistema="Linux"):
    falso = tmp_path / "bin"
    falso.mkdir()
    (tmp_path / "release.json").write_text(
        _release("soundcloud-downloader-linux-x86_64", digest), encoding="utf-8"
    )
    (tmp_path / "binario").write_bytes(BINARIO)
    (falso / "uname").write_text(f'#!/bin/sh\n[ "$1" = -s ] && echo {sistema} || echo x86_64\n')
    (falso / "curl").write_text(
        "#!/bin/sh\n"
        'while [ $# -gt 0 ]; do case "$1" in -o) saida="$2"; shift;; http*) url="$1";; esac; shift; done\n'
        f'case "$url" in */download/*) cp "{tmp_path.as_posix()}/binario" "$saida";; '
        f'*) cp "{tmp_path.as_posix()}/release.json" "$saida";; esac\n'
    )
    for nome in ("uname", "curl"):
        (falso / nome).chmod(0o755)
    marca = tmp_path / "marca"
    env = {**os.environ, "PATH": f"{falso}{os.pathsep}{os.environ['PATH']}", "MARCA": str(marca)}
    resultado = subprocess.run(
        ["sh"], input=(RAIZ / "install.sh").read_bytes(), env=env, capture_output=True
    )
    return resultado.returncode, marca


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh é do Linux")
def test_sh_confere_o_hash_e_instala(tmp_path):
    codigo, marca = _rodar_sh(tmp_path, "sha256:" + hashlib.sha256(BINARIO).hexdigest())
    assert codigo == 0
    assert marca.read_text().strip() == "rodou --instalar"


@pytest.mark.skipif(sys.platform == "win32", reason="install.sh é do Linux")
@pytest.mark.parametrize("digest,sistema", [("sha256:" + "0" * 64, "Linux"), (None, "Linux"), (None, "Darwin")])
def test_sh_nao_roda_o_que_nao_confere(tmp_path, digest, sistema):
    codigo, marca = _rodar_sh(tmp_path, digest, sistema)
    assert codigo != 0
    assert not marca.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="install.ps1 é do Windows")
@pytest.mark.parametrize("digest", ["sha256:" + "0" * 64, None])
def test_ps1_nao_roda_o_que_nao_confere(tmp_path, digest):
    release = tmp_path / "release.json"
    release.write_text(_release("soundcloud-downloader-windows-x86_64.exe", digest), encoding="utf-8")
    comando = (
        f"function Invoke-RestMethod {{ Get-Content -Raw '{release}' | ConvertFrom-Json }}; "
        "function Invoke-WebRequest { param($Uri, $OutFile, [switch]$UseBasicParsing) "
        "Set-Content -Path $OutFile -Value 'nao e um executavel' }; "
        f"Get-Content -Raw -Encoding UTF8 '{RAIZ / 'install.ps1'}' | Invoke-Expression"
    )
    resultado = subprocess.run(
        [shutil.which("powershell") or "pwsh", "-NoProfile", "-NonInteractive", "-Command", comando],
        capture_output=True,
    )
    assert resultado.returncode != 0
    assert b"hash" in resultado.stdout + resultado.stderr
