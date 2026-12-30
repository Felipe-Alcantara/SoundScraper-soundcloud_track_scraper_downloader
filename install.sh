#!/bin/sh
# Instala o comando `soundscraper` no Linux a partir da Release mais nova:
#   curl -fsSL https://raw.githubusercontent.com/Felipe-Alcantara/SoundScraper-soundcloud_track_scraper_downloader/main/install.sh | sh
# Tudo dentro de main(): um download cortado no meio não executa metade do script.
set -eu

main() {
    repo="Felipe-Alcantara/SoundScraper-soundcloud_track_scraper_downloader"
    nome="soundcloud-downloader-linux-x86_64"
    if [ "$(uname -s)" != "Linux" ] || [ "$(uname -m)" != "x86_64" ]; then
        echo "A Release só tem executável para Linux x86_64 e Windows." >&2
        echo "Nos outros sistemas, rode pelo código-fonte: https://github.com/$repo" >&2
        exit 1
    fi

    pasta=$(mktemp -d)
    trap 'rm -rf "$pasta"' EXIT
    curl -fsSL -o "$pasta/release.json" "https://api.github.com/repos/$repo/releases/latest"
    # O hash vem depois do nome, dentro do mesmo item da lista de arquivos.
    digest=$(tr ',' '\n' < "$pasta/release.json" |
        awk -v nome="\"$nome\"" 'index($0, "\"name\"") && index($0, nome) { achou = 1 }
                               achou && index($0, "\"digest\"") { print; exit }' |
        sed -n 's/.*sha256:\([0-9a-f]\{64\}\).*/\1/p')
    if [ -z "$digest" ]; then
        echo "A Release não publica o hash de $nome. Baixe à mão: https://github.com/$repo/releases/latest" >&2
        exit 1
    fi

    echo "Baixando o SoundScraper..."
    curl -fsSL -o "$pasta/$nome" "https://github.com/$repo/releases/latest/download/$nome"
    if ! echo "$digest  $pasta/$nome" | sha256sum -c - >/dev/null 2>&1; then
        echo "O download não confere com o hash da Release; nada foi instalado." >&2
        exit 1
    fi
    chmod +x "$pasta/$nome"
    "$pasta/$nome" --instalar
}

main "$@"
