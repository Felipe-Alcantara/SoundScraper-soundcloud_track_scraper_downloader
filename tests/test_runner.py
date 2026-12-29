"""Testes do laço de download do CLI, com um yt-dlp falso (sem rede)."""

from downloading.runner import baixar_urls, formatar_progresso


class FakeYDL:
    """Imita yt_dlp.YoutubeDL: registra opções e falha para URLs com 'falha'."""

    instancias = []

    def __init__(self, options):
        self.options = options
        self.urls = []
        self.post_processors = []
        FakeYDL.instancias.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def add_post_processor(self, pp, when=None):
        self.post_processors.append((pp, when))

    def extract_info(self, url, download=True):
        self.urls.append(url)
        if "falha" in url:
            raise RuntimeError("ERROR: [soundcloud] 123: Unable to download JSON\ndetalhe")
        return {"title": "Título ok"}


def test_baixar_urls_conta_e_resume(tmp_path):
    saida = []
    resultado = baixar_urls(
        ["https://soundcloud.com/a/ok", "https://soundcloud.com/a/falha"],
        tmp_path, "mp3", None,
        output_fn=saida.append, mostrar_progresso=False, ydl_factory=FakeYDL,
    )
    assert resultado == (1, 1)
    assert any(linha.startswith("[1/2]") for linha in saida)
    assert any(linha.startswith("[2/2]") for linha in saida)
    assert any("✅" in linha and "Título ok" in linha for linha in saida)
    falha = [linha for linha in saida if "❌" in linha]
    assert falha and "[soundcloud] 123: Unable to download JSON" in falha[0]
    assert "ERROR:" not in falha[0] and "detalhe" not in falha[0]


def test_baixar_urls_silencia_ytdlp(tmp_path):
    FakeYDL.instancias.clear()
    baixar_urls(["https://soundcloud.com/a/ok"], tmp_path, "flac", None,
                output_fn=lambda _: None, mostrar_progresso=False, ydl_factory=FakeYDL)
    opcoes = FakeYDL.instancias[0].options
    assert opcoes["quiet"] is True
    assert opcoes["no_warnings"] is True
    assert opcoes["noprogress"] is True
    assert FakeYDL.instancias[0].post_processors


def test_baixar_urls_renomeia_depois_do_sucesso(tmp_path):
    class GravaArquivo(FakeYDL):
        def extract_info(self, url, download=True):
            (tmp_path / "NA - Artista_-_Faixa.mp3").write_bytes(b"x")
            return {"title": "Faixa"}

    baixar_urls(["https://soundcloud.com/a/ok"], tmp_path, "mp3", None,
                output_fn=lambda _: None, mostrar_progresso=False, ydl_factory=GravaArquivo)
    assert [p.name for p in tmp_path.iterdir()] == ["Artista - Faixa.mp3"]


def test_baixar_urls_nao_renomeia_o_que_ja_estava_na_pasta(tmp_path):
    (tmp_path / "minha_demo_antiga.mp3").write_bytes(b"x")

    class GravaArquivo(FakeYDL):
        def extract_info(self, url, download=True):
            (tmp_path / "NA - Artista_-_Faixa.mp3").write_bytes(b"x")
            return {"title": "Faixa"}

    baixar_urls(["https://soundcloud.com/a/ok"], tmp_path, "mp3", None,
                output_fn=lambda _: None, mostrar_progresso=False, ydl_factory=GravaArquivo)
    assert {p.name for p in tmp_path.iterdir()} == {"minha_demo_antiga.mp3", "Artista - Faixa.mp3"}


def test_formatar_progresso():
    evento = {"status": "downloading", "downloaded_bytes": 4_194_304, "total_bytes": 8_388_608}
    assert formatar_progresso(evento) == "   ↓  50% de 8.0 MB"
    estimado = {"status": "downloading", "downloaded_bytes": 1_048_576,
                "total_bytes_estimate": 4_194_304}
    assert formatar_progresso(estimado) == "   ↓  25% de 4.0 MB"
    assert formatar_progresso({"status": "finished"}) is None
    assert formatar_progresso({"status": "downloading", "downloaded_bytes": 10}) is None


def test_baixar_urls_silencia_erros_do_ytdlp(tmp_path, capsys):
    FakeYDL.instancias.clear()
    baixar_urls(["https://soundcloud.com/a/ok"], tmp_path, "mp3", None,
                output_fn=lambda _: None, mostrar_progresso=False, ydl_factory=FakeYDL)
    logger = FakeYDL.instancias[0].options["logger"]
    logger.debug("d")
    logger.warning("w")
    logger.error("ERROR: e")
    saida = capsys.readouterr()
    assert saida.out == "" and saida.err == ""


def test_motivo_remove_cores_e_prefixo(tmp_path):
    class ErroColorido(FakeYDL):
        def extract_info(self, url, download=True):
            raise RuntimeError("\x1b[0;31mERROR:\x1b[0m [soundcloud] 1: falhou")

    saida = []
    baixar_urls(["https://soundcloud.com/a/x"], tmp_path, "mp3", None,
                output_fn=saida.append, mostrar_progresso=False, ydl_factory=ErroColorido)
    falha = next(linha for linha in saida if "❌" in linha)
    assert falha == "   ❌ [soundcloud] 1: falhou"


def test_progresso_e_limpo_antes_do_erro(tmp_path, capsys):
    class FalhaNoMeio(FakeYDL):
        def extract_info(self, url, download=True):
            for hook in self.options.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 1, "total_bytes": 2})
            raise RuntimeError("ERROR: caiu")

    baixar_urls(["https://soundcloud.com/a/x"], tmp_path, "mp3", None,
                mostrar_progresso=True, ydl_factory=FalhaNoMeio)
    out = capsys.readouterr().out
    progresso = out.index("50%")
    limpeza = out.index("\r" + " " * 40 + "\r", progresso)
    assert limpeza < out.index("❌")
