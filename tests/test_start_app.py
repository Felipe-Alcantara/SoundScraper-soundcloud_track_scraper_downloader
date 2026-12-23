"""Testes do launcher da interface web."""

import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from unittest.mock import patch

import pytest

import run_web
import start_app


def test_python_executable_falls_back_to_current_interpreter(tmp_path):
    with patch.object(start_app, "VENV_DIR", tmp_path / ".venv"):
        assert start_app.python_executable() == sys.executable


def test_python_executable_uses_project_virtual_environment(tmp_path):
    venv_dir = tmp_path / ".venv"
    python_path = venv_dir / ("Scripts" if start_app.os.name == "nt" else "bin") / (
        "python.exe" if start_app.os.name == "nt" else "python"
    )
    python_path.parent.mkdir(parents=True)
    python_path.touch()

    with patch.object(start_app, "VENV_DIR", venv_dir):
        assert start_app.python_executable() == str(python_path)


def test_install_python_deps_creates_venv_before_installing(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.touch()
    venv_python = str(tmp_path / ".venv" / "bin" / "python")

    with (
        patch.object(start_app, "ROOT", tmp_path),
        patch.object(start_app, "REQUIREMENTS", requirements),
        patch.object(start_app, "VENV_DIR", tmp_path / ".venv"),
        patch.object(
            start_app,
            "python_executable",
            side_effect=[sys.executable, venv_python],
        ),
        patch.object(start_app.subprocess, "run") as run,
    ):
        start_app.install_python_deps()

    assert run.call_count == 2
    assert run.call_args_list[0].args[0] == [
        sys.executable,
        "-m",
        "venv",
        str(tmp_path / ".venv"),
    ]
    assert run.call_args_list[1].args[0] == [
        venv_python,
        "-m",
        "pip",
        "install",
        "-r",
        str(requirements),
    ]


def test_save_config_preserves_unknown_env_entries(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SOUNDSCRAPER_TOKEN=keep-me\nSOUNDSCRAPER_PORT=9000\n", encoding="utf-8")

    with patch.object(start_app, "ENV_FILE", env_file):
        start_app.save_config(host="0.0.0.0", port=8100, dev_port=5174, open_browser=False)

    content = env_file.read_text(encoding="utf-8")
    assert "SOUNDSCRAPER_TOKEN=keep-me" in content
    assert "SOUNDSCRAPER_PORT=8100" in content
    assert "SOUNDSCRAPER_HOST=0.0.0.0" in content
    assert "SOUNDSCRAPER_DEV_PORT=5174" in content
    assert "SOUNDSCRAPER_OPEN_BROWSER=false" in content


def test_interactive_menu_has_descriptive_exit_option(capsys):
    with patch("builtins.input", return_value="0"):
        assert start_app.interactive_menu() == 0

    output = capsys.readouterr().out
    assert "Iniciar" in output
    assert "Instalar" in output
    assert "Configurar" in output
    assert "Status" in output
    assert "Sair" in output


def test_main_keeps_legacy_automation_flags():
    with (
        patch.object(start_app, "port_in_use", return_value=False),
        patch.object(start_app, "run_production", return_value=0) as run_production,
    ):
        assert start_app.main(["--no-install", "--no-browser"]) == 0

    run_production.assert_called_once_with(False)


@contextmanager
def _servidor_na_porta(*args):
    """Sobe um processo de verdade numa porta livre (nunca a 8000) e aponta o launcher para ela."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    code = f"from http.server import *; HTTPServer(('127.0.0.1', {port}), BaseHTTPRequestHandler).serve_forever()"
    process = subprocess.Popen([sys.executable, "-c", code, *args])
    try:
        for _ in range(100):
            if start_app.port_in_use("127.0.0.1", port):
                break
            time.sleep(0.1)
        with (
            patch.object(start_app, "load_config"),
            patch.object(start_app, "HOST", "127.0.0.1"),
            patch.object(start_app, "PORT", port),
            patch.object(start_app, "run_production", return_value=0) as run_production,
            patch.object(start_app.webbrowser, "open") as browser,
        ):
            yield process, run_production, browser
    finally:
        process.kill()
        process.wait()


@pytest.mark.parametrize("command", ["start", "restart"])
def test_port_of_another_program_is_never_killed(command, capsys):
    # Outro projeto FastAPI com o mesmo módulo, numa pasta de nome parecido, também não é nosso.
    with _servidor_na_porta("backend.main:app", f"{start_app.ROOT}-outro") as (process, run_production, browser):
        code = start_app.main([command, "--no-install"])
        time.sleep(0.5)
        assert process.poll() is None
        assert code == 1

    run_production.assert_not_called()
    browser.assert_not_called()
    assert "outro programa" in capsys.readouterr().out


def test_menu_does_not_offer_to_restart_another_program():
    with _servidor_na_porta() as (process, run_production, _), patch.object(start_app, "_ask", return_value="1") as ask:
        assert start_app._start_menu() == 1
        assert process.poll() is None

    ask.assert_called_once()
    run_production.assert_not_called()


def test_restart_stops_only_our_own_server():
    with _servidor_na_porta("backend.main:app", "--app-dir", str(start_app.ROOT)) as (process, run_production, _):
        assert start_app.main(["restart", "--no-install", "--no-browser"]) == 0
        process.wait(timeout=5)

    run_production.assert_called_once_with(False)


def test_dev_frontend_calls_the_configured_port():
    with (
        patch.object(start_app, "PORT", 8100),
        patch.object(start_app, "has_npm", return_value=True),
        patch.object(start_app.subprocess, "Popen") as popen,
    ):
        assert start_app.run_dev(open_browser=False) == 0

    assert popen.call_args.kwargs["env"]["VITE_API_ORIGIN"] == "http://127.0.0.1:8100"


def test_run_web_does_not_open_another_program_in_the_browser(capsys):
    with (
        patch.object(start_app, "port_in_use", return_value=True),
        patch.object(run_web.threading, "Thread") as thread,
        patch("uvicorn.run") as serve,
    ):
        run_web.main()

    thread.assert_not_called()
    serve.assert_not_called()
    assert "outro programa" in capsys.readouterr().out
