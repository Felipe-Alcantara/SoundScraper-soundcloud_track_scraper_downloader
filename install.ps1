# Instala o comando `soundscraper` no Windows a partir da Release mais nova:
#   irm https://raw.githubusercontent.com/Felipe-Alcantara/SoundScraper-soundcloud_track_scraper_downloader/main/install.ps1 | iex
# Mensagens sem acento de proposito: o PowerShell 5.1 le este arquivo como ANSI quando nao ha BOM.
# Tudo dentro de um bloco para nao deixar variaveis no terminal de quem rodou com `iex`.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'  # a barra de progresso do 5.1 deixa o download lento
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $repo = 'Felipe-Alcantara/SoundScraper-soundcloud_track_scraper_downloader'
    $nome = 'soundcloud-downloader-windows-x86_64.exe'
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers @{ 'User-Agent' = 'soundscraper' }
    $ativo = @($release.assets | Where-Object { $_.name -eq $nome })[0]
    if (-not $ativo -or -not $ativo.digest) {
        throw "A Release nao publica o hash de $nome. Baixe a mao: https://github.com/$repo/releases/latest"
    }

    $pasta = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $pasta | Out-Null
    try {
        $exe = Join-Path $pasta $nome
        Write-Host "Baixando o SoundScraper $($release.tag_name)..."
        Invoke-WebRequest $ativo.browser_download_url -OutFile $exe -UseBasicParsing
        # Sem Get-FileHash: o PowerShell 5.1 aberto a partir do 7 herda os modulos do 7 e nao o encontra.
        $sha = [Security.Cryptography.SHA256]::Create()
        $fluxo = [IO.File]::OpenRead($exe)
        try { $hash = 'sha256:' + [BitConverter]::ToString($sha.ComputeHash($fluxo)).Replace('-', '').ToLower() }
        finally { $fluxo.Dispose(); $sha.Dispose() }
        if ($hash -ne $ativo.digest) {
            throw "O download nao confere com o hash da Release; nada foi instalado."
        }
        & $exe --instalar
        if ($LASTEXITCODE -ne 0) { throw "A instalacao falhou (codigo $LASTEXITCODE)." }
    }
    finally {
        Remove-Item -Recurse -Force $pasta -ErrorAction SilentlyContinue
    }
}
