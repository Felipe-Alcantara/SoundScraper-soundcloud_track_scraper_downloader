# CLI da Release — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O executável da Release ganha `--instalar` (comando `soundscraper`), menu principal, argumentos diretos, lote por arquivo, saída limpa e suporte a link isolado/curto `on.soundcloud.com`.

**Architecture:** Links ficam em `core/scraping/links.py` (puro, rede injetável); o laço de download vira `core/downloading/runner.py`; a instalação em `core/instalador.py`; `core/soundcloud_tracks_downloader.py` continua sendo o entry point do binário e passa a ter `argparse`, menu e montagem da fila.

**Tech Stack:** Python 3.10+, argparse, urllib, yt-dlp 2026.02.04, PyInstaller, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-08-cli-release-design.md`

## Global Constraints

- Tudo em português (mensagens, docstrings, commits); comentários só para o porquê.
- Só `core/`, `run_cli.py`, `tools/`, testes e documentação mudam; backend e frontend não.
- Comando instalado: `soundscraper` (`soundscraper.exe` no Windows).
- Destino: `%LOCALAPPDATA%\Programs\SoundScraper\` (Windows) · `~/.local/bin/` (Linux/macOS).
- Logs do binário congelado: `%LOCALAPPDATA%\SoundScraper\logs` · `~/Library/Logs/SoundScraper` · `${XDG_STATE_HOME:-~/.local/state}/soundscraper/logs`.
- Modo direto: formato padrão `mp3`, pasta padrão `SoundCloud_Downloads` (relativa ao diretório atual), não abre a pasta.
- Código de saída: `0` sucesso total ou set/perfil pulado pelo usuário; `1` link inválido, resolução ou download com falha; `2` erro de argumento.
- Com stdin vazio o binário imprime `SOUNDSCRAPER` e sai com `0` (smoke test do CI).
- Testes offline; gate final `python tools/quality_gate.py`.

## Review Focus

1. Linha vazia seguida de EOF no menu (é o que o smoke do CI envia) → re-pergunta e sai com 0. Teste em Task 5.
2. Link curto que redireciona para fora do SoundCloud ou não redireciona → erro claro só daquele link; os demais seguem. Teste em Task 1 e Task 5.
3. `--arquivo` inexistente ou sem nenhum link válido → mensagem e código 1, sem traceback. Teste em Task 5.
4. `--instalar` rodado pelo próprio comando já instalado → "já instalado", sem copiar sobre si mesmo. Teste em Task 3.
5. Mesma faixa por dois caminhos (link curto + link completo) → baixada uma vez. Teste em Task 5.

---

### Task 1: Normalizar, resolver e classificar links

**Files:**
- Create: `core/scraping/links.py`
- Test: `tests/test_links.py`

**Interfaces:**
- Produces:
  - `SHORT_LINK_HOSTS = frozenset({"on.soundcloud.com"})`
  - `PROFILE_SECTIONS = frozenset({"tracks", "popular-tracks", "albums", "sets", "reposts", "likes", "followers", "following", "comments", "spotlight"})`
  - `normalize_link(value: str) -> str` — `ValueError` com motivo em português
  - `classify_link(url: str) -> Literal["track", "set", "profile"]`
  - `profile_url(url: str) -> str` — `https://soundcloud.com/<artista>`
  - `resolve_link(value: str, opener: Callable[[str], str] | None = None) -> str` — `opener(url)` devolve a URL final após redirecionamentos

- [ ] **Step 1: Escrever os testes**

```python
@pytest.mark.parametrize("raw, esperado", [
    ("soundcloud.com/a/b?utm_source=x#t", "https://soundcloud.com/a/b"),
    ("https://m.soundcloud.com/a/b/", "https://soundcloud.com/a/b"),
    ("https://www.soundcloud.com/a", "https://soundcloud.com/a"),
    ("on.soundcloud.com/UVdJ?x=1", "https://on.soundcloud.com/UVdJ"),
])
def test_normalize_link(raw, esperado): assert normalize_link(raw) == esperado

@pytest.mark.parametrize("raw", ["", "https://evil.com/a", "https://soundcloud.com", "https://soundcloud.com.evil.com/a"])
def test_normalize_link_recusa(raw): with pytest.raises(ValueError): normalize_link(raw)

@pytest.mark.parametrize("url, tipo", [
    ("https://soundcloud.com/a", "profile"),
    ("https://soundcloud.com/a/tracks", "profile"),
    ("https://soundcloud.com/a/likes", "profile"),
    ("https://soundcloud.com/a/sets", "profile"),
    ("https://soundcloud.com/a/sets/disco", "set"),
    ("https://soundcloud.com/a/faixa", "track"),
    ("https://soundcloud.com/a/faixa/s-AbC12", "track"),
])
def test_classify_link(url, tipo): ...

def test_resolve_link_curto_remove_rastreamento():
    final = "https://soundcloud.com/atlanticrecords/internet-tar-19?utm_source=clipboard&si=8b7d"
    assert resolve_link("https://on.soundcloud.com/UVdJAq4KBuzU92WpEk", opener=lambda u: final) \
        == "https://soundcloud.com/atlanticrecords/internet-tar-19"

def test_resolve_link_nao_curto_nao_usa_rede(): opener que levanta AssertionError; resolve_link("soundcloud.com/a/b", opener=...) == "https://soundcloud.com/a/b"
def test_resolve_link_destino_fora_do_soundcloud(): opener -> "https://example.com/x" → ValueError
def test_resolve_link_sem_redirecionar(): opener devolve o próprio link curto → ValueError
def test_resolve_link_falha_de_rede(): opener levanta OSError("timeout") → ValueError cuja mensagem contém "link curto"
def test_profile_url(): profile_url("https://soundcloud.com/a/sets/x") == "https://soundcloud.com/a"
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_links.py -q` → `ModuleNotFoundError: scraping.links`

- [ ] **Step 3: Implementar `core/scraping/links.py`**

Hosts aceitos por `normalize_link`: `soundcloud.com`, `www.soundcloud.com`, `m.soundcloud.com` (saem como `https://soundcloud.com/<caminho>`) e `on.soundcloud.com` (sai como `https://on.soundcloud.com/<código>`); sempre sem query, fragmento ou barra final. O opener padrão usa `urllib.request.urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).geturl()`; `OSError`/`ValueError` viram `ValueError("Não foi possível abrir o link curto: …")`. O módulo não importa nada de Selenium nem de outros adapters.

- [ ] **Step 4: Rodar e ver passar** — mesmo comando → PASS

- [ ] **Step 5: Commit** — `feat(cli): normaliza, resolve e classifica links do SoundCloud`

---

### Task 2: Logs do binário em pasta de dados do usuário e logger silencioso

**Files:**
- Modify: `core/crash_logger.py` (`_get_logs_folder`, `inicializar_logger`)
- Test: `tests/test_crash_logger.py` (substituir `test_frozen_mode_uses_exe_directory`)

**Interfaces:**
- Produces: `_user_logs_dir(platform: str = sys.platform, env: Mapping[str, str] = os.environ, home: str | None = None) -> str`; `inicializar_logger(verbose: bool = True) -> str | None`

- [ ] **Step 1: Escrever os testes**

```python
def test_frozen_mode_uses_user_data_dir(mock_frozen, temp_dir, monkeypatch):
    mock_frozen(temp_dir)
    monkeypatch.setattr(cl, "_user_logs_dir", lambda: os.path.join(temp_dir, "dados", "logs"))
    assert cl._get_logs_folder() == os.path.join(temp_dir, "dados", "logs")
    assert os.path.isdir(cl._get_logs_folder())

def test_user_logs_dir_windows(): cl._user_logs_dir("win32", {"LOCALAPPDATA": r"C:\L"}, "C:\\H") == os.path.join(r"C:\L", "SoundScraper", "logs")
def test_user_logs_dir_macos(): cl._user_logs_dir("darwin", {}, "/h") == os.path.join("/h", "Library", "Logs", "SoundScraper")
def test_user_logs_dir_linux_xdg(): cl._user_logs_dir("linux", {"XDG_STATE_HOME": "/s"}, "/h") == os.path.join("/s", "soundscraper", "logs")
def test_user_logs_dir_linux_padrao(): cl._user_logs_dir("linux", {}, "/h") == os.path.join("/h", ".local", "state", "soundscraper", "logs")

def test_inicializar_logger_silencioso(temp_dir, capsys): com _get_logs_folder → temp_dir, inicializar_logger(verbose=False) não imprime nada (restaurar stdout/stderr como no teste existente)
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_crash_logger.py -q`

- [ ] **Step 3: Implementar** — no ramo `frozen`, `_get_logs_folder` usa `_user_logs_dir()` e cria a pasta com `os.makedirs(..., exist_ok=True)`; fora dele, nada muda. `inicializar_logger(verbose=False)` faz o mesmo trabalho sem nenhum `print`.

- [ ] **Step 4: Rodar e ver passar** — mesmo comando → PASS

- [ ] **Step 5: Commit** — `fix(logs): grava logs do executável na pasta de dados do usuário`

---

### Task 3: `--instalar` — instalar o comando `soundscraper`

**Files:**
- Create: `core/instalador.py`
- Modify: `tools/soundcloud_tracks_downloader.spec` (`hiddenimports`), `tools/build_ci.py`, `tools/build_exe.py` (`--hidden-import instalador`)
- Test: `tests/test_instalador.py`; `tests/test_downloader.py::TestSpecFile` (o spec cita `instalador`)

**Interfaces:**
- Produces:
  - `COMMAND_NAME = "soundscraper"`
  - `install_dir(platform: str, env: Mapping[str, str], home: Path) -> Path`
  - `path_com_diretorio(path_atual: str, diretorio: str, sep: str = ";") -> str | None` — novo valor do PATH, ou `None` se já contém (comparação sem caixa e sem barra final)
  - `instalar(*, executable: str = sys.executable, frozen: bool | None = None, platform: str = sys.platform, env: Mapping[str, str] = os.environ, home: Path | None = None, path_updater: Callable[[Path], bool] | None = None, output_fn: Callable[[str], None] = print) -> int`
  - `adicionar_ao_path_do_usuario(diretorio: Path) -> bool` — Windows: lê/escreve `HKCU\Environment\Path` via `winreg` preservando o tipo (`REG_EXPAND_SZ` quando ausente) e envia `WM_SETTINGCHANGE` com `ctypes.windll.user32.SendMessageTimeoutW`; retorna `True` se acrescentou

- [ ] **Step 1: Escrever os testes**

```python
def test_recusa_fora_do_binario(tmp_path): instalar(frozen=False, ...) == 1 e a saída cita "executável da Release"
def test_linux_copia_e_avisa_path(tmp_path):
    exe = tmp_path / "soundcloud-downloader"; exe.write_bytes(b"bin")
    out = []
    assert instalar(executable=str(exe), frozen=True, platform="linux", env={"PATH": "/usr/bin"}, home=tmp_path, output_fn=out.append) == 0
    destino = tmp_path / ".local" / "bin" / "soundscraper"
    assert destino.read_bytes() == b"bin"
    assert any('export PATH="$HOME/.local/bin:$PATH"' in linha for linha in out)
def test_linux_sem_aviso_quando_ja_no_path(tmp_path): env PATH contém str(tmp_path/".local"/"bin") → nenhuma linha com "export PATH"
def test_ja_instalado_nao_copia(tmp_path): executable == destino → 0, saída contém "já", arquivo intacto
def test_windows_copia_e_atualiza_path(tmp_path):
    chamadas = []; env={"LOCALAPPDATA": str(tmp_path)}
    instalar(executable=..., frozen=True, platform="win32", env=env, home=tmp_path, path_updater=lambda d: chamadas.append(d) or True, output_fn=...) == 0
    assert (tmp_path / "Programs" / "SoundScraper" / "soundscraper.exe").exists()
    assert chamadas == [tmp_path / "Programs" / "SoundScraper"]
def test_copia_travada_explica(tmp_path, monkeypatch): shutil.copy2 levanta PermissionError → 1 e a saída contém "Feche"
def test_path_com_diretorio(): path_com_diretorio(r"C:\A;C:\B", r"c:\b\\") is None; path_com_diretorio(r"C:\A", r"C:\B") == r"C:\A;C:\B"; path_com_diretorio("", r"C:\B") == r"C:\B"
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_instalador.py -q`

- [ ] **Step 3: Implementar `core/instalador.py`** e declarar `instalador` nos três scripts de build. Copiar com `shutil.copy2`; no Linux/macOS aplicar `chmod 0o755`. `frozen=None` lê `getattr(sys, "frozen", False)`; `home=None` usa `Path.home()`; `path_updater=None` usa `adicionar_ao_path_do_usuario` só quando `platform == "win32"`. Ao final, orientar a abrir um terminal novo e rodar `soundscraper`.

- [ ] **Step 4: Rodar e ver passar** — `.venv/Scripts/python.exe -m pytest tests/test_instalador.py tests/test_downloader.py -q` → PASS

- [ ] **Step 5: Commit** — `feat(cli): instala o comando soundscraper a partir do executável`

---

### Task 4: Laço de download reutilizável com saída limpa

**Files:**
- Create: `core/downloading/runner.py`
- Modify: `tools/*` (hidden-import `downloading.runner`, ao lado de `downloading.options`)
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: `build_ydl_options`, `rename_downloaded_files`, `AddCustomMetadataPP`
- Produces:
  - `formatar_progresso(evento: dict) -> str | None` — só para `status == "downloading"`; usa `total_bytes` ou `total_bytes_estimate`
  - `baixar_urls(urls: Sequence[str], output_dir: Path, audio_format: str, ffmpeg_path: str | None, *, output_fn: Callable[[str], None] = print, mostrar_progresso: bool | None = None, ydl_factory: Callable[[dict], Any] | None = None) -> tuple[int, int]` — `(sucessos, falhas)`

- [ ] **Step 1: Escrever os testes**

```python
class FakeYDL:  # context manager; registra opções e URLs; extract_info levanta para URLs com "falha"
    ...
def test_baixar_urls_conta_e_resume(tmp_path):
    saida = []
    assert baixar_urls(["https://soundcloud.com/a/ok", "https://soundcloud.com/a/falha"], tmp_path, "mp3", None,
                       output_fn=saida.append, mostrar_progresso=False, ydl_factory=FakeYDL) == (1, 1)
    assert any(l.startswith("[1/2]") for l in saida) and any("[2/2]" in l for l in saida)
    assert any("✅" in l and "Título ok" in l for l in saida) and any("❌" in l for l in saida)
def test_baixar_urls_silencia_ytdlp(tmp_path): as opções recebidas têm quiet=True, no_warnings=True, noprogress=True
def test_formatar_progresso():
    assert formatar_progresso({"status": "downloading", "downloaded_bytes": 4_194_304, "total_bytes": 8_388_608}) == "   ↓  50% de 8.0 MB"
    assert formatar_progresso({"status": "finished"}) is None
    assert formatar_progresso({"status": "downloading", "downloaded_bytes": 10}) is None
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_runner.py -q`

- [ ] **Step 3: Implementar** — `ydl.extract_info(url, download=True)` dá o título para a linha `✅`; o motivo do `❌` é a primeira linha de `str(exc)` sem o prefixo `ERROR: `. `mostrar_progresso=None` usa `sys.stdout.isatty()`; quando ativo, o hook escreve `"\r" + linha` com `end=""` e quebra a linha ao terminar. Após cada sucesso, `rename_downloaded_files(output_dir, log=output_fn)`. `build_ydl_options` não muda.

- [ ] **Step 4: Rodar e ver passar** — mesmo comando → PASS

- [ ] **Step 5: Commit** — `feat(cli): extrai o laço de download com progresso limpo`

---

### Task 5: Entry point — argumentos, fila de links e menu

**Files:**
- Modify: `core/soundcloud_tracks_downloader.py` (substitui o `main()` atual; mantém `_selecionar_pasta`, `_solicitar_formato`, `check_and_install_requirements`)
- Test: `tests/test_cli_app.py`

**Interfaces:**
- Consumes: Task 1 (`resolve_link`, `classify_link`, `profile_url`), Task 2 (`inicializar_logger(verbose=False)`), Task 3 (`instalar`), Task 4 (`baixar_urls`), `cli.prompt_collection_target`, `pipeline.collect`
- Produces:
  - `construir_parser() -> argparse.ArgumentParser` — `links` (`nargs="*"`), `-f/--formato {mp3,flac}`, `-p/--pasta`, `-a/--arquivo`, `--instalar`; `prog="soundscraper"`
  - `ler_arquivo_links(caminho: str | Path) -> list[str]` — ignora linhas vazias e iniciadas por `#`; propaga `OSError`
  - `montar_fila(links: Iterable[str], *, input_fn=input, output_fn=print, resolver=resolve_link, collector: Callable[[str, str], list[str]] | None = None) -> tuple[list[str], int]` — `(urls únicas na ordem, falhas)`; `collector(url, escolha)` padrão chama `pipeline.collect(url, escolha, ScraperConfig.from_env(), output_fn).urls`
  - `main(argv: Sequence[str] | None = None) -> int`

Regras de `montar_fila` (spec §7.3): faixa entra direto; set → `collector(url, "5")`, pergunta `Álbum/playlist <url>: N faixa(s). Baixar todas? (S/N, padrão=S): `, `N`/EOF pula sem contar falha, coleta vazia conta falha; perfil → `cli.prompt_collection_target(profile_url(url), input_fn, output_fn)` (EOF levanta `SystemExit` → pula), depois `collector(alvo if spec.is_set else perfil, escolha)`; `ValueError` do resolver → `❌ <link>: <motivo>` e falha.

Fluxo de `main` (spec §7.1–7.2): `inicializar_logger(verbose=False)` (import no topo do módulo, para os testes trocarem) → banner com `SOUNDSCRAPER` → `--instalar` retorna `instalar()` → com links/`--arquivo`, modo direto (formato `args.formato or "mp3"`, pasta `args.pasta or "SoundCloud_Downloads"`, sem abrir pasta) → sem links, menu `[1]` link, `[2]` arquivo, `[3]` instalar, `[0]` sair; entrada inválida re-pergunta; EOF sai com 0; no menu, depois da fila, pergunta pasta (`_selecionar_pasta`) e formato (`_solicitar_formato`) a menos que vindos de `-p`/`-f`, baixa, abre a pasta e pergunta `Deseja baixar mais? (S/N, padrão=N)`. Código de saída conforme Global Constraints. `ensure_ffmpeg()` antes de baixar, como hoje.

- [ ] **Step 1: Escrever os testes** (`monkeypatch` em `inicializar_logger`, `ensure_ffmpeg`, `baixar_urls`, `instalar`, `resolve_link`/collector conforme o caso)

```python
def test_modo_direto_faixa_sem_perguntas(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path); chamadas = registra baixar_urls → (1, 0); input levanta AssertionError
    assert stdl.main(["https://soundcloud.com/a/faixa"]) == 0
    assert chamadas == [(["https://soundcloud.com/a/faixa"], Path("SoundCloud_Downloads"), "mp3")]
def test_modo_direto_formato_e_pasta(...): main(["-f", "flac", "-p", str(tmp_path/"m"), link]) → baixar_urls recebe ("flac", tmp_path/"m")
def test_modo_direto_falha_de_download_retorna_1(...): baixar_urls → (0, 1) ⇒ main(...) == 1
def test_arquivo_ignora_vazios_e_comentarios(tmp_path): ler_arquivo_links(f) com "# c\n\nlink1\n  link2  \n" == ["link1", "link2"]
def test_arquivo_inexistente_retorna_1(tmp_path, capsys): main(["--arquivo", str(tmp_path/"nao.txt")]) == 1 e saída sem "Traceback"
def test_fila_deduplica_link_curto_e_completo(): resolver devolve o mesmo permalink para os dois ⇒ fila com 1 URL
def test_fila_link_invalido_conta_falha(): resolver levanta ValueError("fora") ⇒ ([], 1) e saída com "❌"
def test_fila_set_confirma(): collector -> ["u1", "u2"]; input "S" ⇒ (["u1", "u2"], 0); a pergunta cita "2 faixa(s)"
def test_fila_set_recusado_nao_conta_falha(): input "n" ⇒ ([], 0)
def test_fila_set_eof_pula(): input levanta EOFError ⇒ ([], 0)
def test_fila_perfil_usa_menu_de_7_opcoes(): input responde "3" ⇒ collector chamado com ("https://soundcloud.com/a", "3")
def test_menu_eof_sai_com_0_e_mostra_banner(capsys): input levanta EOFError ⇒ main([]) == 0 e "SOUNDSCRAPER" na saída
def test_menu_linha_vazia_depois_eof(capsys): input devolve "" e depois EOFError ⇒ main([]) == 0
def test_instalar_delega(monkeypatch): instalar → 0 ⇒ main(["--instalar"]) == 0
def test_formato_invalido_retorna_2(): with pytest.raises(SystemExit) as e: main(["-f", "wav", "x"]); e.value.code == 2
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_cli_app.py -q`

- [ ] **Step 3: Implementar** as interfaces acima em `core/soundcloud_tracks_downloader.py`; o bloco `__main__` continua chamando `check_and_install_requirements()` fora do binário e `raise SystemExit(main())`.

- [ ] **Step 4: Rodar e ver passar** — `.venv/Scripts/python.exe -m pytest tests/ -q` → tudo PASS

- [ ] **Step 5: Commit** — `feat(cli): adiciona menu principal, argumentos e lote por arquivo`

---

### Task 6: `run_cli.py` repassa argumentos

**Files:**
- Modify: `run_cli.py`
- Test: `tests/test_cli_app.py`

**Interfaces:**
- Produces: `run_cli.main(argv: Sequence[str] | None = None) -> int` — `scrape` mantém o fluxo atual; `all`/`download` como primeiro argumento são descartados; o resto vai para `soundcloud_tracks_downloader.main(resto)` e o código de saída dele é devolvido

- [ ] **Step 1: Escrever os testes**

```python
def test_run_cli_repassa_link(monkeypatch): substitui stdl.main por fake que registra argv e devolve 7 ⇒ run_cli.main(["https://soundcloud.com/a/b", "-f", "flac"]) == 7 com argv ["https://soundcloud.com/a/b", "-f", "flac"]
def test_run_cli_download_compat(monkeypatch): run_cli.main(["download"]) chama o fake com []
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv/Scripts/python.exe -m pytest tests/test_cli_app.py -q -k run_cli`
- [ ] **Step 3: Implementar** — `downloader_main` passa a ser chamado com a lista de argumentos e seu retorno é propagado.
- [ ] **Step 4: Rodar e ver passar** — mesmo comando → PASS
- [ ] **Step 5: Commit** — `feat(cli): run_cli repassa argumentos ao novo CLI`

---

### Task 7: Documentação, gate e validação real

**Files:**
- Modify: `README.md` (seções "Baixar o executável" e "Modo CLI", tabela de testes e contagens), `IA.md` (entrada datada append-only)

- [ ] **Step 1: README** — instalar com `soundcloud-downloader --instalar`, exemplos da spec §7.1, link curto, tipos de link, código de saída, onde ficam os logs do executável.
- [ ] **Step 2: IA.md** — entrada `[2026-12-08]` com contexto, decisão (abordagem A e respostas da revisão), validação medida e limitações.
- [ ] **Step 3: Gate** — `.venv/Scripts/python.exe tools/quality_gate.py` → todas as etapas OK.
- [ ] **Step 4: Validação real** — `.venv/Scripts/python.exe run_cli.py --help`; `.venv/Scripts/python.exe run_cli.py -p <scratchpad> https://on.soundcloud.com/UVdJAq4KBuzU92WpEk` baixa um MP3; `echo "" | .venv/Scripts/python.exe run_cli.py` imprime `SOUNDSCRAPER` e sai com 0.
- [ ] **Step 5: Commit e push** — `docs: documenta o comando soundscraper e o novo CLI`; `git push origin main`; acompanhar `gh run watch` até o estado final.
