"""Testes da escolha do FFmpeg que vai dentro do executável da Release."""

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "build_ci", Path(__file__).resolve().parent.parent / "tools" / "build_ci.py"
)
build_ci = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(build_ci)


def _pasta(base: Path, *nomes: str) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    for nome in nomes:
        (base / nome).write_bytes(b"x")
    return base


def test_leva_ffmpeg_e_ffprobe_da_mesma_pasta(tmp_path):
    pasta = _pasta(tmp_path / "usr" / "bin", "ffmpeg", "ffprobe")
    binarios = build_ci.binarios_do_ffmpeg(
        env={}, which=lambda _: str(pasta / "ffmpeg"), windows=False
    )
    assert binarios == [str(pasta / "ffmpeg"), str(pasta / "ffprobe")]


def test_recusa_o_shim_do_chocolatey(tmp_path):
    shims = _pasta(tmp_path / "chocolatey" / "bin", "ffmpeg.exe", "ffprobe.exe")
    with pytest.raises(RuntimeError, match="Chocolatey"):
        build_ci.binarios_do_ffmpeg(
            env={}, which=lambda _: str(shims / "ffmpeg.exe"), windows=True
        )


def test_ffmpeg_bin_dir_tem_prioridade_sobre_o_path(tmp_path):
    shims = _pasta(tmp_path / "chocolatey" / "bin", "ffmpeg.exe", "ffprobe.exe")
    real = _pasta(tmp_path / "chocolatey" / "lib" / "ffmpeg" / "bin", "ffmpeg.exe", "ffprobe.exe")
    binarios = build_ci.binarios_do_ffmpeg(
        env={"FFMPEG_BIN_DIR": str(real)}, which=lambda _: str(shims / "ffmpeg.exe"), windows=True
    )
    assert binarios == [str(real / "ffmpeg.exe"), str(real / "ffprobe.exe")]


def test_sem_ffprobe_falha(tmp_path):
    pasta = _pasta(tmp_path / "bin", "ffmpeg")
    with pytest.raises(RuntimeError, match="ffprobe"):
        build_ci.binarios_do_ffmpeg(env={}, which=lambda _: str(pasta / "ffmpeg"), windows=False)


def test_sem_ffmpeg_no_path_falha():
    with pytest.raises(RuntimeError, match="ffmpeg"):
        build_ci.binarios_do_ffmpeg(env={}, which=lambda _: None, windows=False)
