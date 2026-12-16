"""Launcher local do Sistema de Gestão de Cursos.

Uso:
    SistemaCursos.exe                 inicia o servidor e abre o navegador
    SistemaCursos.exe --no-browser    inicia o servidor sem abrir o navegador
    SistemaCursos.exe --check         verifica se está ativo
    SistemaCursos.exe --urls          mostra o endereço local
    SistemaCursos.exe --open          abre o sistema no navegador
    SistemaCursos.exe --version       mostra a versão
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

LOCAL_HOST = "127.0.0.1"
APP_TITLE = "Sistema de Gestão de Cursos"
logger = logging.getLogger("launcher")
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def acquire_instance_lock(path):
    """Impede duas instâncias do servidor usando o mesmo banco.

    O bloqueio é mantido pelo sistema operacional enquanto o processo existir.
    Um arquivo de PID isolado não é suficiente, pois pode ficar obsoleto.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            if not handle.read(1):
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()).encode("ascii"))
        handle.flush()
        return handle
    except OSError:
        handle.close()
        return None


def _settings():
    from app.core.config import get_settings

    return get_settings()


def configure_launcher_logging(settings) -> None:
    """Configura o log antes de carregar a aplicação, para registrar falhas iniciais."""
    try:
        from app.core.logging_config import configure_logging

        configure_logging(settings)
    except Exception:
        logging.basicConfig(level=logging.INFO)
        raise


def local_url(port: int) -> str:
    return f"http://{LOCAL_HOST}:{port}"


def port_is_open(port: int, host: str = LOCAL_HOST, timeout: float = 0.8) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def fetch_health(port: int, timeout: float = 1.5) -> tuple[int | None, dict | None]:
    """Consulta /healthz e devolve (status_http, payload) ou (None, None)."""
    try:
        with _LOCAL_OPENER.open(
            f"{local_url(port)}/healthz", timeout=timeout
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return response.status, payload if isinstance(payload, dict) else None
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (ValueError, OSError):
            payload = None
        return exc.code, payload if isinstance(payload, dict) else None
    except (OSError, ValueError, urllib.error.URLError):
        return None, None


def is_sistema_payload(settings, payload) -> bool:
    """Confirma que a resposta de /healthz pertence ao próprio SistemaCursos."""
    if not isinstance(payload, dict):
        return False
    database = payload.get("database")
    return (
        payload.get("app") == settings.app_name
        and isinstance(database, dict)
        and "ok" in database
        and "schema_revision" in database
    )


def probe_health(settings) -> tuple[str, dict | None]:
    """Classifica a porta como stopped, foreign, unhealthy ou ready."""
    if not port_is_open(settings.port):
        return "stopped", None
    status_code, payload = fetch_health(settings.port)
    if status_code is None:
        return "foreign", None
    if not is_sistema_payload(settings, payload):
        return "foreign", None
    if status_code == 200 and payload.get("status") == "ok":
        return "ready", payload
    return "unhealthy", payload


def show_message(message: str, *, title: str = APP_TITLE, error: bool = True) -> bool:
    """Exibe uma mensagem amigável no Windows quando possível."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    try:
        import ctypes

        flags = 0x10 if error else 0x40
        ctypes.windll.user32.MessageBoxW(0, message, title, flags)
        return True
    except Exception:
        return False


def report_error(message: str, *, exc: Exception | None = None) -> None:
    """Registra detalhes técnicos no log e mostra mensagem amigável ao usuário."""
    if exc is not None:
        logger.error(
            "%s: %s",
            message,
            exc,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    else:
        logger.error(message)
    print(f"[ERRO] {message}", file=sys.stderr)
    show_message(message, error=True)


def print_urls(settings) -> None:
    print("Acesso local:")
    print(f"  {local_url(settings.port)}")


def open_system(settings) -> int:
    url = local_url(settings.port)
    opened = webbrowser.open(url)
    if not opened:
        logger.warning("O navegador padrão não abriu a URL %s", url)
        print(f"Abra manualmente no navegador: {url}")
        return 1
    return 0


def open_when_ready(
    settings,
    *,
    timeout: float = 45.0,
    poll_interval: float = 0.25,
    stop_event: threading.Event | None = None,
) -> bool:
    """Abre o navegador uma única vez, depois que /healthz confirmar prontidão."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if stop_event is not None and stop_event.is_set():
            return False
        status, _payload = probe_health(settings)
        if status == "ready":
            open_system(settings)
            return True
        time.sleep(max(0.001, poll_interval))
    return False


def notify_timeout(settings) -> None:
    message = (
        "O servidor foi iniciado, mas não ficou pronto a tempo. "
        f"Abra {local_url(settings.port)} manualmente e consulte o log."
    )
    logger.warning(message)
    print(message, file=sys.stderr)


def schedule_browser_open(
    settings,
    *,
    timeout: float = 45.0,
    poll_interval: float = 0.25,
    stop_event: threading.Event | None = None,
    on_timeout=None,
) -> threading.Thread:
    """Inicia a verificação de prontidão em segundo plano."""

    def runner() -> None:
        opened = open_when_ready(
            settings,
            timeout=timeout,
            poll_interval=poll_interval,
            stop_event=stop_event,
        )
        if not opened:
            if stop_event is not None and stop_event.is_set():
                return
            logger.warning("O servidor não ficou pronto em %.0f segundos.", timeout)
            if on_timeout is not None:
                on_timeout()

    thread = threading.Thread(
        target=runner,
        name="abrir-navegador",
        daemon=True,
    )
    thread.start()
    return thread


def load_server():
    import uvicorn

    from app.main import app

    return uvicorn, app


def check_server(settings) -> int:
    status, payload = probe_health(settings)
    if status == "stopped":
        print("O SistemaCursos está parado.")
        return 1
    if status == "foreign":
        print(
            f"A porta {settings.port} está ocupada por outro programa, "
            "não pelo Sistema de Gestão de Cursos."
        )
        return 2
    if status == "unhealthy":
        print(
            "O SistemaCursos está em execução, mas o banco de dados precisa de atenção."
        )
        print_urls(settings)
        return 1
    name = payload.get("app", APP_TITLE) if payload else APP_TITLE
    version = payload.get("version", "") if payload else ""
    print(f"Sistema ativo: {name} {version}".strip())
    print_urls(settings)
    return 0


def run_server(settings, open_browser: bool = True) -> int:
    try:
        configure_launcher_logging(settings)
    except Exception as exc:
        report_error(
            "Não foi possível preparar a pasta de dados ou os logs do SistemaCursos. "
            "Verifique as permissões e tente novamente.",
            exc=exc,
        )
        return 1

    try:
        lock = acquire_instance_lock(settings.data_dir / "server.lock")
    except OSError as exc:
        report_error(
            "Não foi possível gravar na pasta de dados do SistemaCursos. "
            "Verifique as permissões e tente novamente.",
            exc=exc,
        )
        return 1

    if lock is None:
        logger.info("Segunda instância detectada; instância existente preservada.")
        status, _payload = probe_health(settings)
        if status == "unhealthy":
            report_error(
                "O SistemaCursos já está em execução, mas o banco de dados precisa "
                "de atenção. Consulte o log e procure suporte."
            )
            return 1
        if status == "foreign":
            report_error(
                f"A porta {settings.port} está ocupada por outro programa e não foi "
                "possível abrir o SistemaCursos. Feche o programa conflitante ou "
                "procure suporte."
            )
            return 2
        if status == "ready":
            print("O SistemaCursos já está em execução.")
            print_urls(settings)
            if open_browser:
                open_system(settings)
            return 0
        if open_browser:
            print("O SistemaCursos já está em execução. Aguardando o servidor ficar pronto...")
            print_urls(settings)
            if open_when_ready(settings, timeout=10.0):
                return 0
            report_error(
                "O SistemaCursos já está em execução, mas não respondeu a tempo. "
                "Aguarde alguns instantes e tente novamente."
            )
            return 1
        print("O SistemaCursos já está em execução.")
        print_urls(settings)
        return 0

    try:
        status, _payload = probe_health(settings)
        if status == "foreign":
            report_error(
                f"Não foi possível iniciar o SistemaCursos porque a porta "
                f"{settings.port} está sendo usada por outro programa. Feche o "
                "outro programa e tente novamente. Se precisar, procure suporte."
            )
            return 2
        if status == "unhealthy":
            report_error(
                "O SistemaCursos está em execução, mas o banco de dados precisa de "
                "atenção. Consulte o log e procure suporte."
            )
            return 1
        if status == "ready":
            print("O SistemaCursos já está em execução.")
            print_urls(settings)
            if open_browser:
                open_system(settings)
            return 0

        try:
            uvicorn, app = load_server()
        except Exception as exc:
            report_error(
                "Não foi possível carregar o SistemaCursos. Consulte o log e "
                "procure suporte.",
                exc=exc,
            )
            return 1

        print("Sistema de Gestão de Cursos")
        print_urls(settings)
        print()
        print(
            "A janela de controle pode ser minimizada. "
            "Para encerrar com segurança, pressione Ctrl+C."
        )
        stop_event = threading.Event()
        if open_browser:
            schedule_browser_open(
                settings,
                stop_event=stop_event,
                on_timeout=lambda: notify_timeout(settings),
            )
        started = True
        try:
            uvicorn.run(
                app,
                host=settings.host,
                port=settings.port,
                log_level=settings.log_level.lower(),
                log_config=None,
                access_log=False,
                workers=1,
            )
        except KeyboardInterrupt:
            logger.info("Encerramento solicitado pelo usuário (Ctrl+C).")
            print("Encerrando o SistemaCursos...")
        except (OSError, SystemExit) as exc:
            report_error(
                "Não foi possível iniciar o servidor local do SistemaCursos. "
                "Verifique se a porta 8000 está livre e consulte o log.",
                exc=exc,
            )
            return 1
        except Exception as exc:
            report_error(
                "Ocorreu um erro inesperado no servidor local do SistemaCursos. "
                "Consulte o log e procure suporte.",
                exc=exc,
            )
            return 1
        finally:
            stop_event.set()
            if started:
                logger.info("Servidor encerrado.")
                print("Sistema encerrado.")
        return 0
    finally:
        lock.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Launcher local do Sistema de Gestão de Cursos"
    )
    parser.add_argument("--check", action="store_true", help="verifica se está ativo")
    parser.add_argument("--urls", action="store_true", help="mostra o endereço local")
    parser.add_argument("--open", action="store_true", help="abre o sistema no navegador")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="inicia o servidor sem abrir o navegador",
    )
    parser.add_argument("--version", action="store_true", help="mostra a versão")
    args = parser.parse_args(argv)
    settings = _settings()
    if args.version:
        print(f"{settings.app_name} {settings.version}")
        return 0
    if args.check:
        return check_server(settings)
    if args.urls:
        print_urls(settings)
        return 0
    if args.open:
        status, _payload = probe_health(settings)
        if status == "ready":
            return open_system(settings)
        if status == "unhealthy":
            print(
                "O SistemaCursos está em execução, mas o banco de dados precisa de atenção."
            )
            return 1
        if status == "foreign":
            print(
                f"A porta {settings.port} está ocupada por outro programa, "
                "não pelo Sistema de Gestão de Cursos."
            )
            return 2
        print("O SistemaCursos não está em execução. Use o atalho Abrir SistemaCursos.")
        return 1
    return run_server(settings, open_browser=not args.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
