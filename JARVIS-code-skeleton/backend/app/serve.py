"""Start the backend: `python -m app.serve` (add --reload while developing).

Compared with calling uvicorn directly this launcher
- uses JARVIS_HOST / JARVIS_PORT from the settings (they were informational before),
- refuses any host that is not loopback (the backend must never listen on the network),
- refuses to start when something already answers on the port (an old server would otherwise
  keep serving stale settings), and
- with --reload also restarts when `.env` changes.
"""

import argparse
import socket
import sys

import uvicorn

from app.config import BACKEND_DIR, ENV_FILE, Settings, get_settings, is_loopback_host
from app.logging_setup import configure_logging


def port_in_use(host: str, port: int) -> bool:
    """True if something is already accepting connections on host:port."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def preflight(settings: Settings) -> str | None:
    """Return a human-readable reason not to start, or None when everything is fine."""
    if not is_loopback_host(settings.host):
        return (
            f"JARVIS_HOST={settings.host!r} is not a loopback address. The backend only listens "
            "on this computer (127.0.0.1 or localhost)."
        )
    if port_in_use(settings.host, settings.port):
        return (
            f"Port {settings.port} is already in use, probably by an older J.A.R.V.I.S. server "
            "that would keep serving its old settings.\n"
            f"  Find it:  netstat -ano | grep :{settings.port}   (last column is the PID)\n"
            "  Stop it:  taskkill //PID <number from the last column> //F //T   (Git Bash)"
        )
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start the J.A.R.V.I.S. backend.")
    parser.add_argument("--reload", action="store_true", help="restart on code or .env changes")
    args = parser.parse_args(argv)

    configure_logging()
    settings = get_settings()
    problem = preflight(settings)
    if problem:
        print(f"Cannot start: {problem}", file=sys.stderr)
        return 1
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=args.reload,
        reload_dirs=[str(BACKEND_DIR / "app"), str(ENV_FILE.parent)],
        reload_includes=["*.py", ".env"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
