"""Instala o comando ``soundscraper`` a partir do executável da Release.

O binário se copia para uma pasta do usuário e garante que ela esteja no PATH:
``%LOCALAPPDATA%\\Programs\\SoundScraper`` no Windows (PATH do usuário no
registro) e ``~/.local/bin`` no Linux/macOS (só orienta; não edita o shell).
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Mapping
from pathlib import Path


COMMAND_NAME = "soundscraper"
RELEASES_URL = (
    "https://github.com/Felipe-Alcantara/"
    "SoundScraper-soundcloud_track_scraper_downloader/releases/latest"
)
SHELL_PATH_HINT = 'export PATH="$HOME/.local/bin:$PATH"'


def install_dir(platform: str, env: Mapping[str, str], home: Path) -> Path:
    """Pasta onde o comando fica instalado em cada sistema."""
    if platform == "win32":
        base = env.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
        return Path(base) / "Programs" / "SoundScraper"
    return home / ".local" / "bin"


def _chave_windows(diretorio: str) -> str:
    return diretorio.rstrip("\\/").lower()


def path_com_diretorio(path_atual: str, diretorio: str, sep: str = ";") -> str | None:
    """Novo valor do PATH com ``diretorio`` no fim, ou ``None`` se ele já está lá."""
    partes = [parte for parte in path_atual.split(sep) if parte]
    if any(_chave_windows(parte) == _chave_windows(diretorio) for parte in partes):
        return None
    return sep.join([*partes, diretorio])


def _ler_path_do_usuario() -> tuple[str, int]:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            valor, tipo = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            return "", winreg.REG_EXPAND_SZ
    return valor, tipo


def _gravar_path_do_usuario(valor: str, tipo: int) -> None:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "Path", 0, tipo, valor)


def _avisar_mudanca_de_ambiente() -> None:
    """Faz o Explorer recarregar o PATH para os terminais abertos depois."""
    import ctypes

    hwnd_broadcast, wm_settingchange, smto_abortifhung = 0xFFFF, 0x001A, 0x0002
    resultado = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(
        hwnd_broadcast, wm_settingchange, 0, "Environment",
        smto_abortifhung, 5000, ctypes.byref(resultado),
    )


def adicionar_ao_path_do_usuario(diretorio: Path) -> bool:
    """Acrescenta ``diretorio`` ao PATH do usuário no Windows; ``False`` se já estava."""
    atual, tipo = _ler_path_do_usuario()
    novo = path_com_diretorio(atual, str(diretorio))
    if novo is None:
        return False
    _gravar_path_do_usuario(novo, tipo)
    _avisar_mudanca_de_ambiente()
    return True


def _no_path(diretorio: Path, env: Mapping[str, str]) -> bool:
    alvo = os.path.normpath(str(diretorio))
    return any(
        os.path.normpath(os.path.expanduser(parte)) == alvo
        for parte in env.get("PATH", "").split(os.pathsep)
        if parte
    )


def instalar(
    *,
    executable: str = sys.executable,
    frozen: bool | None = None,
    platform: str = sys.platform,
    env: Mapping[str, str] = os.environ,
    home: Path | None = None,
    path_updater: Callable[[Path], bool] | None = None,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Copia o executável como ``soundscraper`` e garante o PATH. Retorna o código de saída."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    home = Path.home() if home is None else home
    if not frozen:
        output_fn(f"❌ O comando `{COMMAND_NAME}` é instalado a partir do executável da Release.")
        output_fn(f"   Baixe em {RELEASES_URL} e rode: soundcloud-downloader --instalar")
        return 1

    pasta = install_dir(platform, env, home)
    destino = pasta / (f"{COMMAND_NAME}.exe" if platform == "win32" else COMMAND_NAME)
    origem = Path(executable)
    if destino.exists() and origem.resolve() == destino.resolve():
        output_fn(f"✅ O comando `{COMMAND_NAME}` já está instalado em {destino}.")
    else:
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, destino)
            if platform != "win32":
                destino.chmod(0o755)
        except OSError as exc:
            output_fn(f"❌ Não foi possível copiar para {destino}: {exc}")
            output_fn(f"   Feche os terminais que estejam usando o `{COMMAND_NAME}` e tente de novo.")
            return 1
        output_fn(f"✅ Comando instalado em {destino}")

    if platform == "win32":
        try:
            if (path_updater or adicionar_ao_path_do_usuario)(pasta):
                output_fn(f"✅ Pasta adicionada ao PATH do usuário: {pasta}")
        except OSError as exc:
            output_fn(f"⚠️  Não foi possível atualizar o PATH ({exc}). Adicione manualmente: {pasta}")
    elif not _no_path(pasta, env):
        output_fn(f"⚠️  {pasta} não está no PATH. Acrescente esta linha ao ~/.bashrc ou ~/.zshrc:")
        output_fn(f"   {SHELL_PATH_HINT}")

    if platform == "win32":
        # Windows Terminal e VS Code passam o ambiente antigo para as abas novas.
        output_fn("👉 Feche e abra de novo o terminal (no Windows Terminal ou no VS Code, feche o")
        output_fn(f"   aplicativo inteiro, não só a aba) e digite: {COMMAND_NAME}")
    else:
        output_fn(f"👉 Abra um terminal novo e digite: {COMMAND_NAME}")
    return 0
