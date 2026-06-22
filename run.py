import os
import socket

from backend import create_app

app = create_app()


def _is_port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _resolve_port() -> int:
    preferred = int(os.getenv("PORT", "5000"))
    fallback = int(os.getenv("FALLBACK_PORT", "5001"))
    if _is_port_available(preferred):
        return preferred
    return fallback


if __name__ == "__main__":
    port = _resolve_port()
    app.run(debug=True, use_reloader=False, host="127.0.0.1", port=port)
