"""
build_ci.py — Build cross-platform do executável CLI do SoundScraper para CI.

Diferente de build_exe.py (Windows local), este script é reproduzível em qualquer
runner GitHub Actions (ubuntu-latest, windows-latest) sem paths absolutos locais.

Pré-requisitos esperados no ambiente de CI:
  - FFmpeg (ffmpeg + ffprobe) no PATH ou em FFMPEG_BIN_DIR (apt / choco no workflow)
  - Dependências Python instaladas (deps/requirements-dev.txt)
  - PyInstaller instalado

Uso:
    python tools/build_ci.py
"""

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _localizar_selenium_manager() -> tuple[Path, str]:
    """
    Encontra o binário selenium-manager empacotado com o selenium instalado.
    Retorna (caminho_absoluto, destino_no_bundle).
    """
    try:
        selenium_pkg = importlib.import_module("selenium")
    except ImportError:
        print("ERRO: selenium não está instalado.")
        sys.exit(1)

    selenium_dir = Path(selenium_pkg.__file__).resolve().parent

    if os.name == "nt":
        rel = Path("webdriver") / "common" / "windows" / "selenium-manager.exe"
        destino = "selenium/webdriver/common/windows"
    else:
        rel = Path("webdriver") / "common" / "linux" / "selenium-manager"
        destino = "selenium/webdriver/common/linux"

    sm_path = selenium_dir / rel
    if not sm_path.exists():
        print(f"ERRO: selenium-manager não encontrado em {sm_path}")
        sys.exit(1)

    return sm_path, destino


def binarios_do_ffmpeg(env=os.environ, which=shutil.which, windows: bool = os.name == "nt") -> list[str]:
    """ffmpeg e ffprobe reais a empacotar; o yt-dlp procura os dois na mesma pasta.

    ``FFMPEG_BIN_DIR`` aponta a pasta quando o PATH só tem atalhos (shims do
    Chocolatey, que no computador do usuário apontam para um caminho inexistente).
    """
    pasta = env.get("FFMPEG_BIN_DIR")
    if not pasta:
        ffmpeg = which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg não encontrado no PATH (instale via apt/choco no CI)")
        pasta = str(Path(ffmpeg).parent)
    caminho = Path(pasta)
    if caminho.name.lower() == "bin" and caminho.parent.name.lower() == "chocolatey":
        raise RuntimeError(
            f"{pasta} só tem os atalhos (shims) do Chocolatey; "
            "defina FFMPEG_BIN_DIR com a pasta real do ffmpeg"
        )
    sufixo = ".exe" if windows else ""
    binarios = [caminho / f"{nome}{sufixo}" for nome in ("ffmpeg", "ffprobe")]
    faltando = [b.name for b in binarios if not b.is_file()]
    if faltando:
        raise RuntimeError(f"Faltam em {pasta}: {', '.join(faltando)}")
    return [str(b) for b in binarios]


def _par(src: Path | str, dst: str) -> str:
    """Formata um par src{sep}dst para --add-data / --add-binary."""
    return f"{src}{os.pathsep}{dst}"


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    core_dir = project_root / "core"
    entry_point = core_dir / "soundcloud_tracks_downloader.py"
    dist_dir = project_root / "dist"
    build_dir = project_root / "build"

    exe_nome = "soundcloud-downloader"

    print("")
    print("╔" + "═" * 68 + "╗")
    print("║" + "  SOUNDSCRAPER — Build CI (cross-platform)".center(68) + "║")
    print("╚" + "═" * 68 + "╝")
    print("")

    # ── Validações ──────────────────────────────────────────────────────────
    erros: list[str] = []

    if not entry_point.exists():
        erros.append(f"Entry point não encontrado: {entry_point}")

    ffmpeg_binarios: list[str] = []
    try:
        ffmpeg_binarios = binarios_do_ffmpeg()
        print(f"  FFmpeg: {', '.join(ffmpeg_binarios)}")
    except RuntimeError as exc:
        erros.append(str(exc))

    sm_path, sm_destino = _localizar_selenium_manager()
    print(f"  Selenium Manager: {sm_path}")

    try:
        import PyInstaller  # noqa: F401
        print(f"  PyInstaller: {PyInstaller.__version__}")  # type: ignore[attr-defined]
    except ImportError:
        erros.append("PyInstaller não está instalado")

    if erros:
        print("\nERROS encontrados:")
        for e in erros:
            print(f"  • {e}")
        sys.exit(1)

    # ── Limpar builds anteriores ─────────────────────────────────────────────
    for pasta in [dist_dir, build_dir]:
        if pasta.exists():
            shutil.rmtree(pasta)
            print(f"  Removido: {pasta}")

    # ── Montar comando PyInstaller ───────────────────────────────────────────
    scraping_pkg = core_dir / "scraping"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--console",
        "--name", exe_nome,
        "--distpath", str(dist_dir),
        "--workpath", str(build_dir),
        "--specpath", str(build_dir),
        "--paths", str(core_dir),

        # Binários externos
        "--add-binary", _par(sm_path, sm_destino),
        *[arg for binario in ffmpeg_binarios for arg in ("--add-binary", _par(binario, "ffmpeg/bin"))],

        # Módulos do core
        "--add-data", _par(core_dir / "soundcloud_track_scraper.py", "."),
        "--add-data", _par(core_dir / "browser_handler.py", "."),
        "--add-data", _par(core_dir / "crash_logger.py", "."),
        "--add-data", _par(core_dir / "platform_utils.py", "."),
        "--add-data", _par(scraping_pkg, "scraping"),

        # Hidden imports
        "--hidden-import", "soundcloud_track_scraper",
        "--hidden-import", "browser_handler",
        "--hidden-import", "crash_logger",
        "--hidden-import", "platform_utils",
        "--hidden-import", "instalador",
        "--hidden-import", "atualizador",
        "--collect-submodules", "scraping",
        "--hidden-import", "selenium",
        "--hidden-import", "selenium.webdriver.common.selenium_manager",
        "--hidden-import", "yt_dlp",
        "--hidden-import", "mutagen",
        "--hidden-import", "downloading",
        "--hidden-import", "downloading.options",
        "--hidden-import", "downloading.metadata",
        "--hidden-import", "downloading.runner",
        "--hidden-import", "scraping.cli",
        "--hidden-import", "scraping.legacy_http",
        "--collect-submodules", "downloading",
        "--clean",

        str(entry_point),
    ]

    print("\nIniciando PyInstaller...")
    resultado = subprocess.run(cmd, cwd=str(project_root))

    # ── Resultado ────────────────────────────────────────────────────────────
    sufixo = ".exe" if os.name == "nt" else ""
    exe_path = dist_dir / f"{exe_nome}{sufixo}"

    if resultado.returncode != 0 or not exe_path.exists():
        print("\nERRO: Build falhou.")
        sys.exit(1)

    tamanho_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"\nBuild concluído: {exe_path} ({tamanho_mb:.1f} MB)")

    # Limpa pasta de trabalho intermediária
    if build_dir.exists():
        shutil.rmtree(build_dir)


if __name__ == "__main__":
    main()
