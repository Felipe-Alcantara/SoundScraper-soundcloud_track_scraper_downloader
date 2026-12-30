# 🤖 IA.md — Contexto operacional do SoundScraper

> Memória técnica do projeto para retomada rápida por IA ou por um novo mantenedor.
> Baseado no template do Felixo System Design. Registre **o que foi decidido, testado e aprendido**.
> Datas em `[YYYY-MM-DD]`. Mantenha cada item curto e registre o **porquê**.

---

## 🎯 OBJETIVO DO PROJETO

[2026-06-11] Ferramenta para arquivar coleções do SoundCloud: coleta os links de faixas de um
perfil/álbum/playlist e baixa o áudio em FLAC/MP3 com metadados e capa. Dois modos: **interface Web**
(FastAPI + WebSocket + React) e **CLI**. Público: uso pessoal/open source. Prioridade: simplicidade e
funcionar **cross-platform** (Windows, Linux, macOS).

---

## 🏁 METAS & MILESTONES

- [2026-06-11] ✅ Portabilidade cross-platform (FFmpeg, abertura de pasta, detecção de Chrome).
- [2026-06-11] ✅ `start_app.py` padrão (instala + builda + sobe + abre, com restart/--dev/--no-browser/--no-install).
- [2026-06-11] ✅ Refatoração da coleta no padrão de scraping (DTO + adapters + registry + pipeline).
- [2026-06-11] ✅ README reescrito (Web + CLI) e suíte de testes honesta (162 passando).

---

## 🛠️ STACK & DEPENDÊNCIAS

[2026-06-11] Backend: Python 3.10+ (testado 3.12) · FastAPI · uvicorn · websockets.
[2026-06-11] Frontend: React 19 · Vite 6 · Tailwind 3 (build em `frontend/dist/`, servido pelo backend em prod).
[2026-06-11] Coleta/Download: yt-dlp · mutagen · selenium · webdriver_manager · FFmpeg (sistema ou embutido).
[2026-06-11] Dev/build: pytest · pyinstaller. Runtime em `deps/requirements.txt`; dev em `deps/requirements-dev.txt`.

---

## 📐 DECISÕES DE ARQUITETURA

[2026-06-11] Camadas: `core/` (núcleo reutilizável + CLI) ← `backend/services/` (adapta o núcleo ao WebSocket)
← `backend/api/routes/` (REST/WS) ← `frontend/` (UI desacoplada por WebSocket). Motivo: separar regra de
negócio de I/O e de UI; permitir CLI e Web compartilharem a mesma lógica.

[2026-06-11] Coleta em `core/scraping/` no padrão do GUIA-SCRAPING-MULTIFORMATO (recorte pertinente):
DTO puro (`models.TrackLink`), `SourceAdapter` (Strategy), `registry` das 7 opções, `parsers` puros
(testáveis offline) e `pipeline` com fallback. Ordem: **API v2 HTTP primeiro** (sem navegador, robusto,
cross-platform) e **Selenium como fallback**. Motivo: método mais fácil/estável primeiro; somar um método novo
é registrar um adapter.

[2026-06-11] `browser_handler.py` mantém suas funções públicas, mas delega o **parsing** a `scraping.parsers`
(fonte única de verdade). Motivo: centralizar parsing sem quebrar os 41 testes que fixam a API do módulo nem o
build do EXE.

[2026-06-11] Não migrado para Playwright (decisão do mantenedor): Selenium já está integrado, testado e
empacotado no EXE via Selenium Manager. Playwright/Postgres/captura manual/public_url do guia **não se aplicam**
a um coletor de links para download.

---

## 🎨 DECISÕES DE DESIGN & CONVENÇÕES

[2026-06-11] Código e identificadores em PT-BR/EN misto (mantida a convenção existente do repo).
[2026-06-11] Lógica dependente de SO centralizada em `core/platform_utils.py` (FFmpeg, abrir pasta) — nada de
`os.startfile`/`.exe` hardcoded espalhado.
[2026-06-11] Limites de coleta configuráveis por env (`SOUNDSCRAPER_MAX_TRACKS`, `_MAX_PAGES`, `_TIMEOUT_MS`,
`_SCROLL_ROUNDS`) em `scraping/config.py`.
[2026-06-11] Commits em Conventional Commits (feat/fix/docs/refactor/test/chore), pequenos e por área.

---

## 🧪 TESTES IMPORTANTES

[2026-06-12] ✅ Suíte completa: 162 testes, offline (mocking + fixtures sanitizadas), ~2s
(test_downloader cresceu para 37; contagem revisada de 155 → 162).
[2026-06-11] ✅ `test_scraping_pipeline.py` (22): parsers da API v2, registry das 7 opções, pipeline
fail-safe/fallback — sem rede.
[2026-06-11] ✅ `test_downloader.py::TestFfmpegPath`: agora exercita `platform_utils.find_ffmpeg()` de verdade
(nome por SO, bundle, PATH, None) — antes falhava sempre fora do Windows.

---

## 🐛 BUGS & FIXES RELEVANTES

[2026-06-11] BUG: app só funcionava no Windows. CAUSA: caminho `ffmpeg.exe` hardcoded (core + backend) e
`os.startfile` (Windows-only). FIX: `core/platform_utils.py` com `find_ffmpeg()` (bundle → projeto → PATH) e
`open_folder()` (startfile/open/xdg-open); detecção de Chrome/Chromium em Linux/macOS em `browser_handler`.

[2026-06-11] BUG: badge "132 passing" falso; `test_ffmpeg_exists_in_project` assertava um binário `.exe` não
versionado. FIX: teste reescrito para validar comportamento real de `find_ffmpeg()` em qualquer SO.

[2026-06-11] BUG: web app não subia a partir de `deps/requirements.txt`. CAUSA: faltavam fastapi/uvicorn/
websockets. FIX: adicionados ao requirements; criado `requirements-dev.txt`.
[2026-08-26] BUG: smoke test do EXE Windows falhava antes do banner com `UnicodeEncodeError` em `crash_logger`.
CAUSA: o PyInstaller iniciava stdout/stderr em cp1252, ignorando a configuração UTF-8 do processo pai. FIX:
`crash_logger.inicializar_logger()` reconfigura os streams para UTF-8 com substituição segura de caracteres.
[2026-08-26] BUG: `start_app.py` falhava em distribuições Linux com PEP 668 (`externally-managed-environment`).
FIX: o script cria/reutiliza `.venv/`, instala `deps/requirements.txt` nele e usa seu Python para iniciar o
Uvicorn; `--no-install` continua usando o ambiente virtual existente ou o interpretador atual.

---

## 🔗 INTEGRAÇÕES & SERVIÇOS EXTERNOS

[2026-06-11] SoundCloud API v2 (pública) via HTTP/urllib: extrai `client_id` dos scripts da home e consulta as
rotas REST (`/resolve`, `/users/{id}/{collection}`, `/tracks/{id}`). Sem credenciais/segredos.
[2026-06-11] yt-dlp + FFmpeg para download/conversão. FFmpeg resolvido em runtime (não versionado no repo além
do build do Windows).

---

## 📝 NOTAS GERAIS

[2026-06-11] FFmpeg **não é versionado** (só LICENSE/docs em `deps/ffmpeg/`); em Linux/macOS use o FFmpeg do
sistema (`apt install ffmpeg` / `brew install ffmpeg`).
[2026-06-11] O empacotamento via PyInstaller (`tools/build_exe.py`/`.spec`) gera **EXE de Windows**; build para
Linux/macOS é um trabalho futuro.
[2026-08-26] CI de build adicionado: `.github/workflows/build.yml` dispara em todo push para `main` (e manual)
com matriz ubuntu-latest/windows-latest. Cada job instala FFmpeg via apt/choco, roda `pytest`, executa
`tools/build_ci.py` (script cross-platform novo, usa `os.pathsep` para separadores do PyInstaller) e sobe o
artefato nomeado `soundcloud-downloader-{sufixo}-{sha}`. Smoke test verifica tamanho >10 MB e banner na saída.
`tools/build_exe.py` permanece para build local Windows; `build_ci.py` é exclusivo do CI.
[2026-08-27] GitHub Release automática adicionada ao mesmo workflow: tag `vX.Y.Z` publica Release com os
dois binários (renomeados sem o SHA, ex. `soundcloud-downloader-linux-x86_64`). Push para `main` continua só
validando; nada é publicado sem tag. `.github/scripts/retry.sh` (backoff no HTTP 5xx transitório do
`gh release create`) e `.github/scripts/release-version.sh` (`is_tag_newer`, `sort -V`) foram trazidos do
Felixo AI Core, que resolveu o mesmo par de defeitos em 26/08/2026 — reaproveitados como estavam, sem reescrever.
`.gitattributes` novo trava `*.sh` em LF (os scripts rodam no runner Linux do job `release`).
[2026-06-11] CLI tem entry point único na raiz: `run_cli.py` (coleta + download), que resolve o sys.path para
core/ — não precisa `cd core`. Subcomandos: `scrape`, `download`.

[2026-06-11] `core/soundcloud_tracks_downloader.py` agora tem guarda `if __name__ == '__main__': main()` — roda
direto/no EXE (PyInstaller executa como __main__) e é importável sem disparar o fluxo interativo (necessário
para o run_cli.py). Resolve a pendência anterior do main() no escopo global.

---

## 🧠 RESUMOS DE DECISÃO

[2026-06-11] CONTEXTO: aplicar o GUIA-SCRAPING-MULTIFORMATO sem quebrar os 41 testes de `browser_handler` nem o
build do EXE. ALTERNATIVAS: (a) reescrever browser_handler e migrar tudo para os adapters; (b) criar o pacote
`scraping/` novo e fazer browser_handler delegar o parsing. DECISÃO: (b) — parsing centralizado em
`scraping.parsers`, funções públicas de browser_handler preservadas. VALIDAÇÃO: 162 testes verdes; backend e CLI
importam; `start_app.py` sobe e responde `/api/info` no Linux.

[2026-08-27] CONTEXTO: CI já builda os dois binários em todo push (26/08), mas sem Release ninguém externo tinha
onde baixar — só CI Artifacts, 30 dias. ALTERNATIVAS: (a) tag-driven — Release só nasce numa tag `vX.Y.Z`; (b)
rolling/nightly — toda build do `main` sobrescreve uma Release `latest`, sem versionamento semântico. DECISÃO:
(a) — o repositório já tem 5 tags manuais marcando versões estáveis (`v1.0` a `2.5`); o público é quem baixa
para usar, não quem acompanha a ponta do `main`; rolling trocaria um hábito já estabelecido por builds sem
versão. VALIDAÇÃO: tag `v2.5.1` publicada de ponta a ponta contra o CI real (não simulação) — Release criada com
os dois binários anexados, marcada "Latest" corretamente sobre a `2.5` anterior (`is_tag_newer` decidiu certo:
`2.5.1 > 2.5`), changelog automático gerado. Baixado o binário Linux da Release publicada (146 MB) para conferir
que é um artefato real, não só um passo verde no Actions.

[2026-06-11] CONTEXTO: ordem dos métodos de coleta. DECISÃO: HTTP API v2 primeiro (mais fácil/robusto, sem
navegador), Selenium como fallback; pipeline para de tentar no primeiro método com resultado. VALIDAÇÃO: testes
de fallback/fail-safe em `test_scraping_pipeline.py`.

## ✅ FECHAMENTO DO GATE — 2026-09-02

[2026-09-02] BASELINE MEDIDO antes da execução: no checkout de `origin/main` foram reproduzidos 173 testes
Python, 52 achados Ruff e frontend sem `node_modules`; o Python global não tinha Selenium/FastAPI. O baseline do
briefing registrava 169 testes, então a contagem local foi mantida como evidência medida do checkout recebido.

[2026-09-02] ESCOPO/DECISÃO: alinhamento ao Felixo System Design em branch `refactor/fecha-gate-felixo`. O
repositório passou a ter `AGENTS.md`, `CLAUDE.md`, `pyproject.toml`, dependências Python pinadas, `ruff`,
`pip-audit`, `tools/quality_gate.py` e um workflow que bloqueia artefatos Linux/Windows até o gate passar.
`Padrão de qualidade - Felixo System Design/` foi sincronizado a partir da referência lida e continua ignorado;
seu `.git` não foi mantido no checkout.

[2026-09-02] ARQUITETURA: `browser_handler.py`, `soundcloud_track_scraper.py` e
`soundcloud_tracks_downloader.py` foram reduzidos a fachadas compatíveis. HTTP legado, entrada do CLI,
opções/metadados de download e validações de URL foram separados em módulos reutilizáveis. O registry das sete
escolhas é a fonte única para nomes, sufixos, tipos da API e seletores.

[2026-09-02] FRONTEND: adicionados ESLint flat config com plugin JSX, testes Node offline, validação de domínio,
labels/ARIA/foco visível, mensagens de erro acessíveis e redução de movimento. `npm audit fix --package-lock-only`
eliminou os 8 avisos encontrados na árvore inicial; o lockfile resultante fecha com 0 vulnerabilidades.

[2026-09-02] LAUNCHER: `start_app.py` agora oferece `Iniciar`, `Instalar`, `Configurar`, `Status` e `Sair`, com
cores ANSI respeitando `NO_COLOR`, `.env` não secreto preservando chaves desconhecidas e flags legados para
automação. O executável congelado reconhece o bundle, encerra limpo em EOF e não tenta ler `/tmp/deps`.

[2026-09-02] VALIDAÇÃO FINAL MEDIDA: `python tools/quality_gate.py` passou com Ruff limpo, `pip-audit` sem
vulnerabilidades, 181 testes Python, `npm ci`, ESLint, 3 testes Node, Vite build e `npm audit --audit-level=high`.
`tools/build_ci.py` gerou o binário Linux de 123,4 MB; o smoke `timeout 10s ./dist/soundcloud-downloader </dev/null`
encerrou com código 0 e imprimiu o banner. O build Windows foi configurado no workflow, mas não foi executado
localmente neste ambiente.

[2026-09-02] LIMITAÇÕES/PENDÊNCIAS: não foi feito download real contra o SoundCloud, nem validação visual manual
em navegador, Windows local ou macOS. O CI cobre Linux/Windows; macOS permanece validação manual. O npm ainda
emite aviso de suporte encerrado para a série ESLint 9.39.5 porque o plugin JSX usado declara compatibilidade até
ESLint 9; acompanhar atualização do plugin antes de migrar para ESLint 10.


## 🖥️ CLI DA RELEASE — 2026-12-08

[2026-12-08] CONTEXTO: o mantenedor usa no dia a dia o **executável da Release** e pediu: abrir o programa
com um comando em qualquer terminal, baixar a partir de um link isolado (inclusive o link curto
`https://on.soundcloud.com/...`) e um CLI melhor (argumentos, menu, saída limpa, lote por arquivo). Medido
antes: link de faixa virava o perfil do artista (`scraping/cli.py` cortava no 1º segmento), `on.soundcloud.com`
era recusado nas três validações e o yt-dlp não tem extractor para ele (o link responde `302` para
`soundcloud.com/<artista>/<faixa>?utm_...&si=...`). Design: `docs/superpowers/specs/2026-12-08-cli-release-design.md`;
plano: `docs/superpowers/plans/2026-12-08-cli-release.md`.

[2026-12-08] DECISÃO (mantenedor): instalação pela abordagem **A** — o próprio binário roda `--instalar` e se copia
como `soundscraper` para `%LOCALAPPDATA%\Programs\SoundScraper` (pasta acrescentada ao PATH do usuário no
registro, preservando o tipo do valor) ou `~/.local/bin` (só orienta a linha do PATH; não edita o shell). Script
`curl | sh`/`irm | iex` (B) e `--atualizar` (C) ficaram para depois. Álbum/playlist e perfil **sempre perguntam**
antes de baixar; faixa baixa direto.

[2026-12-08] ARQUITETURA: `scraping/links.py` (normaliza, resolve link curto com opener injetável e classifica
faixa/set/perfil), `downloading/runner.py` (laço do CLI com yt-dlp `quiet` + linha de progresso; as opções
compartilhadas com o backend não mudaram), `instalador.py` e `soundcloud_tracks_downloader.py` como entry point
com `argparse` + menu + `montar_fila`. `run_cli.py` repassa argumentos e mantém `scrape`/`all`/`download`.
No binário congelado os logs foram para a pasta de dados do usuário (senão `--instalar` criaria `logs/` dentro de
`~/.local/bin`) e o logger ganhou modo silencioso.

[2026-12-08] VALIDAÇÃO MEDIDA: `python tools/quality_gate.py` (ver commit de docs desta entrada); 257 testes
Python offline após a revisão final (logger silencioso do yt-dlp, `HTTPException`/4xx no link curto,
`~` em `-p`, pasta inválida sem crash e aviso do Windows Terminal). Download real: `python run_cli.py -p <tmp> https://on.soundcloud.com/UVdJAq4KBuzU92WpEk` resolveu
para `atlanticrecords/internet-tar-19` e gravou um MP3 de 8,3 MB com metadados, código 0. `echo "" | python
run_cli.py` imprime o banner `SOUNDSCRAPER` e sai com 0 (mesma condição do smoke do CI).

[2026-12-08] LIMITAÇÕES/PENDÊNCIAS: `--instalar` não foi executado de verdade no Windows (mexeria no PATH real do
usuário) nem no macOS; a escrita no registro é coberta só pela regra (`path_com_diretorio`), não pelo `winreg`
real. Link curto ainda não é aceito na interface Web. O `pipeline.collect` devolve sets em ordem alfabética.
Publicar em produção exige uma tag `vX.Y.Z`.

[2026-12-08] CI VERMELHO PRÉ-EXISTENTE: o último run do `main` (`6768646`, 2026-09-02) falhou em "Testes frontend" só
no Windows — logs expirados (HTTP 410). Causa inferida: `node --test tests/*.test.js` roda pelo `cmd.exe`, que não
expande glob, e o Node 20 do CI só passou a expandir padrões no `--test` a partir do Node 21 (local, Node 25, passa).
Correção: `node-version: "22"` no workflow. Além disso, `npm audit` passou a acusar 5 alertas novos (vite ≤ 6.4.3,
cross-spawn, brace-expansion, source-map-js, postcss-selector-parser); `npm audit fix --package-lock-only` resolveu
dentro das faixas do `package.json` (vite 6.4.6), mesmo método de 2026-09-02. Sem as duas, nenhuma tag gera Release.

[2026-12-08] FFMPEG DO BINÁRIO DA RELEASE: o `tools/build_ci.py` empacotava só o `shutil.which("ffmpeg")`. No runner
Windows isso é o shim do Chocolatey (392 KB, só redireciona para `lib\`) e o `ffprobe` não ia junto. No computador
do usuário o shim aponta para um caminho inexistente e o `find_ffmpeg` prefere o embutido, então o download parava
em "ffprobe and ffmpeg not found" mesmo com FFmpeg no PATH (medido com `--instalar` real da Release v2.6.0).
Correção: `binarios_do_ffmpeg()` no `build_ci.py` (também usada pelo `.spec`) leva ffmpeg + ffprobe da mesma pasta,
recusa `chocolatey\bin` e aceita `FFMPEG_BIN_DIR`, que o workflow do Windows aponta para `lib\ffmpeg`. 262 testes.

[2026-12-08] DEPLOY: Releases v2.6.0 (`1058049`) e v2.6.1 (`7a6440e`, a correção do FFmpeg), ambas com CI verde;
a v2.6.1 é a Latest e o executável do Windows passou de 31 MB para 112 MB (ffmpeg + ffprobe reais). `--instalar`
validado de verdade no Windows com o binário da v2.6.1: PATH do usuário `REG_EXPAND_SZ` preservado, 21 entradas
antigas na mesma ordem + a nova no fim, `%VAR%` intactas, 1315 → 1375 caracteres; num terminal novo `soundscraper`
resolve pelo PATH, o segundo `--instalar` diz "já está instalado" e o link curto gera o MP3 (8,3 MB, código 0).
Seguem sem validação real: `--instalar` no Linux/macOS e o FFmpeg embutido do binário Linux fora do CI.

[2026-12-23] DECISÃO: NÃO HAVERÁ SERVIDOR MCP DO SOUNDSCRAPER, nem só para buscar e listar. Os termos da API do
SoundCloud (https://developers.soundcloud.com/docs/api/terms-of-use, vigentes desde 30/03/2024, relidos hoje) proíbem
salvar em arquivo, raspar e usar o conteúdo como entrada de IA, e contam textos e dados das faixas como conteúdo. O
catálogo do Felixo AI Core mostra a recusa com o motivo (PR 165 de lá). O aviso do README passou a citar as cláusulas e
o art. 46, II da Lei 9.610/1998. Reler os termos antes de reabrir a questão.

[2026-12-23] FIX: O LAUNCHER ENCERRAVA QUALQUER PROGRAMA NA PORTA 8000. O `restart` (e o "Reiniciar?" do menu) dava
`taskkill /F` / `kill -9` em quem estivesse na porta, e o `start` abria no navegador o serviço alheio. Agora só é
encerrado o processo cuja linha de comando tem `backend.main:app` e a pasta deste checkout (`own_server_pids`; o
`--app-dir` garante a pasta mesmo sem `.venv`). Porta de outro programa: aviso, saída 1 e nada encerrado. Um backend
aberto por `run_web.py` não é reconhecido e precisa de Ctrl+C. O modo dev passa `VITE_API_ORIGIN` ao Vite, que antes
chamava sempre a 8000. Testes sobem processos reais em porta livre; nunca usar a 8000 neles.

[2026-12-29] QUATRO TASKS PEQUENAS, SEM TESTE EXECUTADO: (1) `rename_downloaded_files` ganhou `ignorar`, e o CLI e o
backend passam os nomes que já estavam na pasta: antes a correção de nomes mexia em qualquer arquivo com "_" que a pessoa
tivesse ali. (2) `pipeline._dedupe` mantém a ordem devolvida pelo SoundCloud (era alfabética); no álbum isso supõe que a
API manda as faixas completas antes das que só têm id. (3) `--sim` pula as perguntas de álbum e perfil; o perfil usa a
seção do link ou todas as faixas. (4) A interface Web aceita `on.soundcloud.com` e, se o destino é uma faixa, a lista é a
própria faixa. PENDENTE: um download real de álbum antes de publicar.

[2026-12-29] REVISÃO NO PC: gate completo passou, e uma prova com yt-dlp de mentira confirmou as quatro tasks (sem
perguntas, ordem do álbum, link curto e arquivo da pessoa intacto). Corrigido junto: `rename_downloaded_files` não
renomeia por cima de um arquivo que já existe; no Linux e no macOS isso apagava o da pessoa sem avisar.
ARMADILHA: `test_port_of_another_program_is_never_killed` falha quando o `.venv` fica dentro do projeto (também na main):
o caminho do Python do teste contém a raiz e o processo parece nosso. Rodar o gate com um Python de fora da pasta.

---

> **Origem do template**: Felixo System Design — https://github.com/Felipe-Alcantara/Felixo-System-Design

[2026-12-30] ATUALIZAÇÃO E INSTALAÇÃO DE UMA LINHA (abordagens B e C do design da CLI): `core/atualizador.py`
(`--atualizar`) compara o SHA-256 do executável em uso com o `digest` que o GitHub publica para o arquivo da
Release `latest`, baixa para `<exe>.novo`, confere e troca por renomeação (o Windows não sobrescreve um `.exe` em
execução; o `.antigo` some na atualização seguinte). `install.ps1`/`install.sh` fazem a mesma conferência antes de
rodar `--instalar`. Sem hash na Release, nada é baixado nem executado. Validado em 30/12 na v2.8.0, em Ubuntu e
Windows limpos (`verificar-instalacao.yml`, run 52692436166): instalação de uma linha e `--atualizar` num binário
diferente do publicado. LIMITE: macOS não tem executável.
