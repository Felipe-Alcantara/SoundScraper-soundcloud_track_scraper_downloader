#!/usr/bin/env python3
"""
run_cli.py — SoundScraper no terminal (modo CLI), em um único comando.

Ponto de entrada do uso por terminal, de qualquer pasta do projeto (resolve o
sys.path de core/, então não é preciso 'cd core').

Uso:
    python run_cli.py                    # menu principal (o mesmo do executável)
    python run_cli.py <link> [-f flac]   # baixa direto; aceita os mesmos argumentos do `soundscraper`
    python run_cli.py --help             # todos os argumentos
    python run_cli.py scrape             # só coleta os links (gera o .txt) e encerra

Tudo, exceto 'scrape', é o CLI de core/soundcloud_tracks_downloader.py, o mesmo
entry point do executável da Release.
Cross-platform (Windows, Linux, macOS).
"""

import sys
from pathlib import Path

# Garante que os módulos de core/ sejam importáveis a partir de qualquer diretório.
ROOT = Path(__file__).resolve().parent
CORE = ROOT / "core"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if args and args[0].lower() == "scrape":
        from soundcloud_track_scraper import soundcloud_track_scraper
        filename = soundcloud_track_scraper()
        print(f"\n📁 Links salvos em: {filename}")
        print("➡️  Para baixar essas faixas: python run_cli.py --arquivo " + filename)
        return 0

    # 'all' e 'download' são os nomes antigos do fluxo completo.
    if args and args[0].lower() in ("all", "download"):
        args = args[1:]

    import soundcloud_tracks_downloader
    return soundcloud_tracks_downloader.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
