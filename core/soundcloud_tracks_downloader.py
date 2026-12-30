"""CLI do SoundScraper — entry point do executável da Release (``soundscraper``).

Uso:
    soundscraper                        menu principal
    soundscraper <link> [<link> ...]    baixa direto (faixa, álbum/playlist, perfil, link curto)
    soundscraper --arquivo links.txt    baixa uma lista
    soundscraper --sim <link>           baixa álbuns e perfis sem perguntar
    soundscraper --instalar             instala o comando ``soundscraper`` neste computador

Links vêm de ``scraping.links``, o download de ``downloading.runner`` e a
instalação de ``instalador``; este módulo só cuida da conversa no terminal.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from crash_logger import inicializar_logger
from dependency_manager import check_and_install_requirements as _check_dependencies
from downloading.runner import baixar_urls
from atualizador import atualizar
from instalador import instalar
from platform_utils import ensure_ffmpeg, open_folder
from scraping import cli
from scraping.links import classify_link, profile_url, resolve_link
from scraping.registry import CHOICES, DEFAULT_CHOICE, get_choice


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS_FILE = PROJECT_ROOT / "deps" / "requirements.txt"
DEFAULT_OUTPUT_DIR = "SoundCloud_Downloads"
SET_CHOICE = "5"

InputFn = Callable[[str], str]
OutputFn = Callable[[str], None]

BANNER = (
    "\n╔" + "═" * 68 + "╗\n"
    + "║" + "🎵  SOUNDSCRAPER — SoundCloud no terminal".center(67) + "║\n"
    + "╚" + "═" * 68 + "╝"
)
MENU = """
  [1] Baixar por link (faixa, álbum/playlist, perfil ou link curto)
  [2] Baixar uma lista de links de um arquivo .txt
  [3] Instalar o comando `soundscraper` neste computador
  [0] Sair
"""


def check_and_install_requirements() -> bool:
    """Mantém o helper legado para execução direta do módulo."""
    if getattr(sys, "frozen", False):
        return True
    return _check_dependencies(REQUIREMENTS_FILE)


def _selecionar_pasta() -> str:
    """Abre o seletor nativo e oferece entrada textual como fallback."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(title="Selecione a pasta para salvar as músicas")
        root.destroy()
        if folder:
            return folder
        print("⚠️  Nenhuma pasta selecionada no diálogo.\n")
    except Exception as exc:
        print(f"⚠️  Não foi possível abrir o seletor de pastas: {exc}\n")

    print("💡 Digite o caminho da pasta ou deixe em branco para 'SoundCloud_Downloads'")
    try:
        folder = input("📂 Caminho da pasta: ").strip()
    except EOFError:
        folder = ""
    return folder


def _solicitar_formato() -> str:
    """Solicita FLAC ou MP3, usando MP3 como padrão compatível."""
    print("═" * 70)
    print("🎵  ESCOLHA O FORMATO DE ÁUDIO")
    print("═" * 70)
    print("\n  [1] 🎼  FLAC — qualidade máxima (sem perdas)")
    print("  [2] 🎧  MP3 — alta qualidade (320kbps)\n")
    try:
        selected = input("💿 Digite sua escolha (1 ou 2, padrão=2): ").strip()
    except EOFError:
        selected = ""
    if selected == "1":
        print("\n✅ Formato selecionado: FLAC (Lossless)\n")
        return "flac"
    print("\n✅ Formato selecionado: MP3 (320kbps)\n")
    return "mp3"


def ler_arquivo_links(caminho: str | Path) -> list[str]:
    """Links de um .txt, um por linha; ignora linhas vazias e comentários (#)."""
    linhas = Path(caminho).read_text(encoding="utf-8-sig").splitlines()
    return [linha.strip() for linha in linhas if linha.strip() and not linha.strip().startswith("#")]


def _coletor_padrao(output_fn: OutputFn) -> Callable[[str, str], list[str]]:
    def coletar(url: str, escolha: str) -> list[str]:
        from scraping import pipeline
        from scraping.config import ScraperConfig

        return pipeline.collect(url, escolha, ScraperConfig.from_env(), output_fn).urls

    return coletar


def _escolha_pela_secao(url: str) -> str:
    """Opção do menu que corresponde à seção do link de perfil (``/likes`` → Curtidas)."""
    secao = url.removeprefix(profile_url(url))
    return next((c for c, spec in CHOICES.items() if spec.url_suffix == secao), DEFAULT_CHOICE)


def montar_fila(
    links: Iterable[str],
    *,
    input_fn: InputFn | None = None,
    output_fn: OutputFn = print,
    resolver: Callable[[str], str] = resolve_link,
    collector: Callable[[str, str], list[str]] | None = None,
    sem_perguntar: bool = False,
) -> tuple[list[str], int]:
    """Transforma links em URLs de faixas; devolve ``(fila sem repetição, falhas)``.

    Faixa entra direto; álbum/playlist e perfil perguntam antes (decisão do
    mantenedor), a não ser com ``sem_perguntar`` (``--sim``). Pular por escolha
    do usuário não conta como falha.
    """
    reader = input_fn or input
    coletar = collector or _coletor_padrao(output_fn)
    fila: list[str] = []
    falhas = 0
    for bruto in links:
        try:
            url = resolver(bruto)
        except ValueError as exc:
            output_fn(f"❌ {bruto.strip()}: {exc}")
            falhas += 1
            continue

        tipo = classify_link(url)
        if tipo == "track":
            fila.append(url)
            continue

        if tipo == "set":
            urls = coletar(url, SET_CHOICE)
            if not urls:
                output_fn(f"❌ {url}: nenhuma faixa encontrada.")
                falhas += 1
                continue
            if sem_perguntar:
                output_fn(f"📀 Álbum/playlist {url}: {len(urls)} faixa(s).")
                fila.extend(urls)
                continue
            try:
                resposta = reader(
                    f"📀 Álbum/playlist {url}: {len(urls)} faixa(s). "
                    "Baixar todas? (S/N, padrão=S): "
                ).strip().upper()
            except EOFError:
                resposta = "N"
            if resposta not in ("", "S"):
                output_fn("⏭️  Álbum/playlist pulado.")
                continue
            fila.extend(urls)
            continue

        perfil = profile_url(url)
        output_fn(f"👤 Perfil: {perfil}")
        if sem_perguntar:
            alvo, escolha = perfil, _escolha_pela_secao(url)
            output_fn(f"   Coletando: {get_choice(escolha).name}")
        else:
            try:
                alvo, escolha = cli.prompt_collection_target(perfil, reader, output_fn)
            except SystemExit:
                output_fn("⏭️  Perfil pulado.")
                continue
        urls = coletar(alvo if get_choice(escolha).is_set else perfil, escolha)
        if not urls:
            output_fn(f"❌ {perfil}: nenhuma faixa encontrada.")
            falhas += 1
            continue
        fila.extend(urls)
    return list(dict.fromkeys(fila)), falhas


def _baixar(
    links: Sequence[str],
    obter_destino: Callable[[], tuple[Path, str]],
    *,
    abrir_pasta: bool,
    sem_perguntar: bool = False,
    output_fn: OutputFn = print,
) -> int:
    """Monta a fila, baixa e resume. Retorna o código de saída."""
    fila, falhas = montar_fila(links, output_fn=output_fn, sem_perguntar=sem_perguntar)
    if not fila:
        output_fn("Nada para baixar.")
        return 1 if falhas else 0

    output_dir, audio_format = obter_destino()
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        output_fn(f"❌ Não foi possível usar a pasta {output_dir}: {exc}")
        return 1
    ffmpeg_path = ensure_ffmpeg()
    if not ffmpeg_path:
        output_fn("⚠️  FFmpeg indisponível; o download pode falhar.")

    output_fn(f"\n🎵 {len(fila)} faixa(s) → {output_dir} ({audio_format.upper()})\n")
    sucessos, erros = baixar_urls(fila, output_dir, audio_format, ffmpeg_path, output_fn=output_fn)
    output_fn(f"\n🎉 Concluído: {sucessos} baixada(s)" + (f", {erros} com erro" if erros else ""))
    output_fn(f"📂 Pasta: {output_dir.resolve()}")
    if abrir_pasta and sucessos:
        open_folder(str(output_dir.resolve()))
    return 1 if (falhas or erros) else 0


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="soundscraper",
        description="Baixa músicas do SoundCloud: faixa, álbum/playlist, perfil ou link curto.",
        epilog="Sem argumentos, abre o menu principal.",
    )
    parser.add_argument("links", nargs="*", help="links do SoundCloud (inclusive on.soundcloud.com)")
    parser.add_argument("-f", "--formato", type=str.lower, choices=["mp3", "flac"],
                        help="formato do áudio (padrão: mp3)")
    parser.add_argument("-p", "--pasta", help=f"pasta de destino (padrão: ./{DEFAULT_OUTPUT_DIR})")
    parser.add_argument("-a", "--arquivo", help="arquivo .txt com um link por linha")
    parser.add_argument("--sim", action="store_true",
                        help="baixa álbuns e perfis sem perguntar "
                             "(perfil: a seção do link, ou todas as faixas)")
    parser.add_argument("--instalar", action="store_true",
                        help="instala o comando `soundscraper` neste computador")
    parser.add_argument("--atualizar", action="store_true",
                        help="baixa a Release mais nova e troca este executável")
    return parser


def _destino_interativo(args: argparse.Namespace) -> tuple[Path, str]:
    pasta = args.pasta
    if not pasta:
        print("═" * 70)
        print("📁  PASTA DE DESTINO")
        print("═" * 70)
        pasta = _selecionar_pasta() or DEFAULT_OUTPUT_DIR
    return Path(pasta).expanduser(), args.formato or _solicitar_formato()


def _menu(args: argparse.Namespace) -> int:
    codigo = 0
    while True:
        print(MENU)
        try:
            opcao = input("👉 Escolha uma opção: ").strip()
            if opcao == "0":
                return codigo
            if opcao == "3":
                instalar()
                continue
            if opcao == "1":
                links = [input("🔗 Cole o link do SoundCloud: ")]
            elif opcao == "2":
                caminho = input("📄 Caminho do arquivo .txt: ").strip().strip('"')
                try:
                    links = ler_arquivo_links(caminho)
                except (OSError, UnicodeDecodeError) as exc:
                    print(f"❌ Não foi possível ler {caminho}: {exc}")
                    continue
            else:
                print(f"Opção inválida: {opcao!r}. Escolha 1, 2, 3 ou 0.")
                continue
        except EOFError:
            print()
            return codigo

        codigo = _baixar(links, lambda: _destino_interativo(args), abrir_pasta=True,
                         sem_perguntar=args.sim)
        try:
            repetir = input("\n🔄 Deseja baixar mais? (S/N, padrão=N): ").strip().upper()
        except EOFError:
            repetir = "N"
        if repetir != "S":
            print("\nObrigado por usar o SoundScraper! 🎵\n")
            return codigo


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point do executável e do ``run_cli.py``."""
    args = construir_parser().parse_args(argv)
    inicializar_logger(verbose=False)
    print(BANNER)

    if args.instalar:
        return instalar()
    if args.atualizar:
        return atualizar()

    links = list(args.links)
    if args.arquivo:
        try:
            links += ler_arquivo_links(args.arquivo)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"❌ Não foi possível ler {args.arquivo}: {exc}")
            return 1
        if not links:
            print(f"❌ Nenhum link encontrado em {args.arquivo}.")
            return 1

    if not links:
        return _menu(args)

    # cmd e PowerShell não expandem "~" sozinhos.
    destino = (Path(args.pasta or DEFAULT_OUTPUT_DIR).expanduser(), args.formato or "mp3")
    return _baixar(links, lambda: destino, abrir_pasta=False, sem_perguntar=args.sim)


if __name__ == "__main__":
    if not check_and_install_requirements():
        raise SystemExit(1)
    raise SystemExit(main())
