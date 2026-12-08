# Design — CLI da Release: comando `soundscraper`, link isolado e argumentos

- **Data:** 2026-12-08
- **Autor:** agente "Melhorias no soundscrapper" (Claude Code), com decisões do mantenedor
- **Estado:** aprovado para planejamento após revisão do mantenedor

## 1. Intenção

O mantenedor usa no dia a dia o **executável da GitHub Release**
(`soundcloud-downloader(.exe)`, gerado por PyInstaller a partir de
`core/soundcloud_tracks_downloader.py`). Hoje esse binário só tem um fluxo
interativo pensado para coletar um **perfil**. Ele quer:

1. abrir o programa digitando `soundscraper` em qualquer terminal, usando a
   versão instalada da Release;
2. baixar uma música a partir de um **link isolado**, inclusive o link curto de
   compartilhamento `https://on.soundcloud.com/<código>`;
3. um CLI melhor: argumentos diretos, menu principal, saída limpa e lote por
   arquivo.

## 2. Estado atual (medido em 2026-12-08)

- `core/scraping/cli.py:38` — `normalize_profile_url` reduz qualquer link ao
  primeiro segmento do caminho: o link de uma faixa vira o perfil do artista.
- `on.soundcloud.com` é recusado pelas validações do CLI
  (`core/scraping/cli.py:30`), do backend (`backend/core/validation.py`,
  `SOUNDCLOUD_HOSTS`) e do frontend (`isValidSoundCloudInput`).
- O link curto do mantenedor responde com `302` para
  `https://soundcloud.com/atlanticrecords/internet-tar-19?utm_source=clipboard&utm_medium=text&utm_campaign=social_sharing&si=<id>`.
- O yt-dlp 2026.02.04 instalado não tem extractor para `on.soundcloud.com`.
- O binário não aceita argumentos; `run_cli.py` aceita apenas `scrape`/`download`.
- O smoke test do CI (`.github/workflows/build.yml`) executa o binário com stdin
  vazio e exige a palavra `SOUNDSCRAPER` na saída.
- O build (`tools/build_ci.py`, `tools/soundcloud_tracks_downloader.spec`) usa
  `--paths core` e lista `hidden-import`s explícitos.

## 3. Objetivos

- `soundscraper` (sem argumentos) abre um **menu principal**.
- `soundscraper <link> [<link> ...]` baixa direto, sem perguntar pasta nem formato.
- `soundscraper --arquivo links.txt` baixa uma lista.
- `-f/--formato mp3|flac` e `-p/--pasta DIR` controlam a saída.
- `soundscraper --instalar` (e a opção equivalente no menu) instala o comando.
- Links aceitos: faixa, álbum/playlist (`/sets/`), perfil (com ou sem seção
  `/tracks`, `/likes`, ...), link curto `on.soundcloud.com`, `m.soundcloud.com`,
  com ou sem `https://`, com ou sem parâmetros de rastreamento.
- Saída de download limpa: uma linha por faixa e um progresso legível, sem o
  log cru do yt-dlp.

## 4. Não objetivos (ficam como tasks separadas)

- Aceitar link curto na **interface Web** (backend + frontend).
- Script de instalação de uma linha (`install.ps1`/`install.sh`) — abordagem B.
- `soundscraper --atualizar` — abordagem C.
- Escolher faixas individuais dentro de um álbum (ex.: `1,3,5-7`).
- Flag `--sim` para pular as confirmações em scripts.
- Abrir a interface Web pelo binário (a Release não empacota o frontend).

## 5. Anti-objetivos

- Quebrar o fluxo antigo: `python run_cli.py`, `python run_cli.py scrape` e o
  binário sem argumentos continuam funcionando com stdin interativo.
- Fazer o smoke test do CI falhar: com stdin vazio (EOF), o programa imprime o
  banner com `SOUNDSCRAPER` e encerra com código 0.
- Mexer no PATH do sistema inteiro ou em arquivos de shell do usuário sem aviso.
- Baixar um álbum ou perfil inteiro sem confirmação (decisão do mantenedor:
  **sempre perguntar** quando o link não for de uma faixa).

## 6. Abordagens consideradas para o comando `soundscraper`

| | Abordagem | Troca |
| --- | --- | --- |
| **A (escolhida)** | O executável se instala: `--instalar` copia o próprio binário como `soundscraper` para uma pasta do usuário e garante o PATH | Código Python dentro do binário, cross-platform e testável offline; atualizar = baixar a Release nova e rodar `--instalar` de novo |
| B | Script de uma linha (`irm … \| iex` / `curl … \| sh`) baixa a Release e instala | Não exige baixar o .exe à mão, mas são dois scripts fora do pytest, com risco de `curl \| sh` |
| C | A + `--atualizar` consultando a API do GitHub | Conveniente, porém trocar um .exe em execução no Windows exige renomear o antigo; mais risco |

O mantenedor escolheu **A**. B e C ficam como tasks.

## 7. Comportamento

### 7.1 Entrada

```
soundscraper                         → menu principal
soundscraper <link>...               → modo direto
soundscraper --arquivo links.txt     → modo direto, links do arquivo
soundscraper --instalar              → instala o comando e encerra
soundscraper -f flac -p ~/Música <link>
soundscraper --help
```

- No modo direto, o formato padrão é **MP3** e a pasta padrão é
  `SoundCloud_Downloads` dentro do diretório atual (o mesmo padrão histórico).
  O modo direto **não** abre a pasta no gerenciador de arquivos.
- `--formato` e `--pasta` também valem no menu: quando informados, o menu não
  pergunta formato/pasta.
- `--arquivo`: uma URL por linha; linhas vazias e linhas que começam com `#`
  são ignoradas. Pode ser combinado com links posicionais.

### 7.2 Menu principal (sem argumentos)

```
╔════════════════════════════════════════╗
║        🎵  SOUNDSCRAPER                ║
╚════════════════════════════════════════╝
  [1] Baixar por link (faixa, álbum/playlist, perfil ou link curto)
  [2] Baixar uma lista de links de um arquivo .txt
  [3] Instalar o comando `soundscraper` neste computador
  [0] Sair
```

- Depois de cada download, pergunta "Deseja baixar mais? (S/N)"; `S` volta ao
  menu (comportamento atual do loop).
- No menu, pasta e formato são perguntados como hoje (seletor nativo com
  fallback em texto; FLAC/MP3) e a pasta é aberta ao final.
- EOF em qualquer pergunta do menu encerra com código 0.

### 7.3 Tratamento de cada link

1. **Normalizar**: aceitar sem esquema; trocar `m.`/`www.` por
   `soundcloud.com`; descartar query e fragmento (`utm_*`, `si`, ...).
2. **Resolver link curto**: se o host for `on.soundcloud.com`, fazer uma
   requisição HTTP que segue redirecionamentos e usar a URL final, que é então
   normalizada. Falha de rede ou destino fora de `soundcloud.com` → erro claro
   para aquele link, e os demais seguem.
3. **Classificar** pelo caminho:
   - 1 segmento → **perfil**;
   - segundo segmento igual a `sets` com 3+ segmentos → **álbum/playlist**;
   - segundo segmento em `{tracks, popular-tracks, albums, sets, reposts, likes,
     followers, following, comments, spotlight}` → **perfil** (a seção é
     ignorada; o menu de 7 opções decide);
   - demais casos com 2+ segmentos → **faixa** (links privados com token
     `/<artista>/<faixa>/s-XXXX` continuam sendo faixa).
4. **Agir pelo tipo**:
   - **faixa** → entra na fila de download sem perguntar;
   - **álbum/playlist** → coleta as faixas pelo `pipeline.collect` (escolha `5`,
     URL do set), mostra "Álbum/playlist `<url>`: N faixa(s). Baixar todas?
     (S/N, padrão=S)"; EOF ou `N` → pula aquele set e avisa;
   - **perfil** → mostra o menu atual de 7 opções
     (`cli.prompt_collection_target`) e coleta pelo pipeline; EOF → pula.
5. A fila final é deduplicada preservando a ordem e baixada em sequência.

### 7.4 Saída do download

- yt-dlp com `quiet`, `no_warnings` e `noprogress`, mais um `progress_hook`
  que reescreve uma única linha (`\r`) com porcentagem e tamanho **apenas**
  quando o stdout é um terminal.
- Uma linha por faixa: `[3/10] ⬇️ <url>` → `✅ <título>` ou `❌ <motivo curto>`.
- Resumo final: sucessos, falhas e pasta.
- As opções compartilhadas (`build_ydl_options`) não mudam para o backend; o
  ajuste de saída é aplicado só no CLI.

### 7.5 `--instalar`

- Só faz sentido no binário congelado (`sys.frozen`). Rodando do código-fonte,
  explica que o comando vem do executável da Release e encerra com código 1.
- **Windows:** copia `sys.executable` para
  `%LOCALAPPDATA%\Programs\SoundScraper\soundscraper.exe`; se a pasta não está
  no `Path` do usuário (`HKCU\Environment`), acrescenta-a preservando o tipo do
  valor (`REG_EXPAND_SZ`) e avisa o sistema (`WM_SETTINGCHANGE`). Orienta abrir
  um terminal novo.
- **Linux/macOS:** copia para `~/.local/bin/soundscraper` com permissão de
  execução. Se `~/.local/bin` não estiver no `PATH`, imprime a linha a
  acrescentar no perfil do shell — não edita arquivos de shell.
- Se o binário em execução já é o destino, informa "já instalado" e não copia.
- Reinstalar por cima de uma versão antiga substitui o arquivo.

## 8. Arquitetura

Preserva `core/` → `backend/services/` → `backend/api/` → `frontend/`. Tudo
nesta mudança vive em `core/` (o binário não inclui backend nem frontend).

| Peça | Onde | Responsabilidade |
| --- | --- | --- |
| Links | `core/scraping/links.py` (novo) | normalizar, resolver link curto (rede injetável) e classificar — puro e testável offline |
| Logs | `core/crash_logger.py` | pasta de logs do binário congelado em diretório de dados do usuário |
| Instalação | `core/instalador.py` (novo) | destino por SO, cópia, PATH do usuário; escrita de registro/PATH injetável para testes |
| Download | `core/soundcloud_tracks_downloader.py` | extrair o laço de download para uma função reutilizável; `main(argv)` com `argparse`, menu e modo direto |
| Compatibilidade | `run_cli.py` | repassar argumentos ao `main(argv)`; manter `scrape`, `download` e `all` |
| Build | `tools/build_ci.py`, `tools/soundcloud_tracks_downloader.spec`, `tools/build_exe.py` | declarar os módulos novos como `hidden-import` |
| Documentação | `README.md`, `IA.md` | instalação do comando, exemplos de uso, decisão registrada |

## 9. Testes

Comportamento, offline, no padrão da suíte atual:

- `links.py`: normalização (sem esquema, `m.`, query), classificação dos quatro
  tipos e das seções de perfil, link privado, resolução de link curto com
  opener falso (sucesso, destino fora do SoundCloud, falha de rede).
- `main(argv)`: modo direto com faixa (sem perguntas, MP3 e pasta padrão),
  `--arquivo` ignorando vazios e `#`, set pedindo confirmação, EOF no menu
  encerrando com 0 e imprimindo `SOUNDSCRAPER`, `run_cli.py` repassando argumentos.
- `instalador.py`: destino por SO, cópia para diretório temporário, "já
  instalado", PATH do usuário acrescentado uma única vez (registro falso),
  aviso de PATH no Linux, recusa fora do binário congelado.
- Gate completo: `python tools/quality_gate.py`.

## 10. Entrega

- Commits pequenos em Conventional Commits.
- O CI do `main` valida o build Linux/Windows e o smoke test.
- **Publicar a versão em produção exige uma tag `vX.Y.Z`** (gera a Release
  pública). Como é uma ação externa, a tag só é criada com confirmação do
  mantenedor.
- Validação manual pendente fora do CI: `--instalar` no Windows real e no
  macOS, e um download real do link curto.

## 11. Respostas da revisão do construtor

Decididas pelo agente (o mantenedor pode corrigir na leitura):

- **macOS:** não entra job nem asset macOS na Release. O CI continua Linux e
  Windows (`AGENTS.md`: macOS é suportado por desenho e validado manualmente). O
  ramo macOS do `--instalar` existe para quem compilar localmente.
- **Logs do binário:** hoje `core/crash_logger.py:_get_logs_folder` grava em
  `logs/` ao lado do executável, o que depois do `--instalar` sujaria
  `~/.local/bin`. No binário congelado, os logs passam para uma pasta de dados do
  usuário: `%LOCALAPPDATA%\SoundScraper\logs` no Windows,
  `~/Library/Logs/SoundScraper` no macOS e
  `${XDG_STATE_HOME:-~/.local/state}/soundscraper/logs` no Linux. Rodando do
  código-fonte, nada muda. As mensagens de erro já imprimem o caminho real.
- **Código de saída** do modo direto e do `--arquivo`: `0` quando tudo o que foi
  pedido deu certo; `1` quando algum link é inválido, a resolução falha ou algum
  download falha. Um set ou perfil pulado por escolha do usuário (`N`/EOF) não
  conta como falha. `2` fica para erro de argumento (padrão do `argparse`).
- **`soundscraper.exe` em uso no Windows:** se a cópia falhar por arquivo
  travado, o programa explica e pede para fechar o outro terminal. Não há truque
  de renomear o arquivo.
- **Ordem do álbum:** o `pipeline.collect` devolve as URLs ordenadas
  alfabeticamente, então um álbum é baixado nessa ordem. Os nomes dos arquivos
  não levam número de faixa, então o resultado não muda. Fica registrado como
  limitação conhecida.

## 12. Decisões deixadas ao construtor

- Nomes internos de funções e a divisão fina entre `main`, menu e modo direto.
- Texto exato das mensagens, desde que em português e com o mesmo tom do CLI.
- Formato da linha de progresso.
