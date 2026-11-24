"""Optional warm Unix-domain-socket daemon for near-instant ``svxiv`` launches."""

from __future__ import annotations

import json
import os
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .models import ViewerConfig


def default_socket_path() -> Path:
    """Return the per-user warm daemon socket path (``/run/user/$UID/svxiv.sock``)."""
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_dir:
        return Path(runtime_dir) / "svxiv.sock"
    uid = os.getuid() if hasattr(os, "getuid") else 0
    run_user = Path(f"/run/user/{uid}")
    if run_user.is_dir():
        return run_user / "svxiv.sock"
    return Path("/tmp") / f"svxiv-{uid}.sock"


def encode_message(payload: dict[str, Any]) -> bytes:
    """Encode a JSON-RPC message as a single UTF-8 newline-delimited frame."""
    return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")


def decode_message(line: bytes | str) -> dict[str, Any]:
    """Decode a single newline-delimited JSON-RPC frame into a dictionary.

    Args:
        line: Raw bytes or string payload.

    Returns:
        Parsed JSON object dictionary.

    Raises:
        ValueError: If the payload is empty, invalid JSON, or not a JSON object.
    """
    text = line.decode("utf-8", errors="replace") if isinstance(line, bytes) else line
    stripped = text.strip()
    if not stripped:
        raise ValueError("Empty daemon protocol message")
    obj = json.loads(stripped)
    if not isinstance(obj, dict):
        raise TypeError("Daemon protocol payload must be a JSON object")
    return obj


def build_open_request(
    item_paths: list[str],
    config: ViewerConfig,
    *,
    cwd: Path | None = None,
) -> dict[str, Any]:
    """Construct a JSON-RPC ``open`` request payload for the warm daemon."""
    return {
        "cmd": "open",
        "cwd": str((cwd or Path.cwd()).resolve()),
        "items": item_paths,
        "config": config.to_dict(),
    }


def _read_line(sock: socket.socket) -> bytes:
    """Read a single newline-terminated frame from a connected stream socket."""
    chunks: list[bytes] = []
    while True:
        chunk = sock.recv(65536)
        if not chunk:
            break
        nl = chunk.find(b"\n")
        if nl != -1:
            chunks.append(chunk[: nl + 1])
            break
        chunks.append(chunk)
    return b"".join(chunks)


def is_daemon_running(socket_path: Path | None = None, *, timeout: float = 0.5) -> bool:
    """Return True if a live ``svxiv`` daemon responds to ``ping`` on ``socket_path``."""
    target = socket_path or default_socket_path()
    if not target.exists():
        return False
    try:
        resp = send_daemon_request({"cmd": "ping"}, socket_path=target, timeout=timeout)
    except (OSError, ValueError, TypeError):
        return False
    return bool(resp.get("ok"))


def send_daemon_request(
    payload: dict[str, Any],
    *,
    socket_path: Path | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """Send one JSON-RPC request to the warm daemon and await its JSON response.

    Args:
        payload: Request dictionary (e.g. from :func:`build_open_request`).
        socket_path: Unix domain socket path override.
        timeout: Optional socket timeout in seconds (``None`` waits until window close).

    Returns:
        Decoded response dictionary from the daemon.
    """
    target = socket_path or default_socket_path()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        if timeout is not None:
            client.settimeout(timeout)
        client.connect(str(target))
        client.sendall(encode_message(payload))
        raw_reply = _read_line(client)
    return decode_message(raw_reply)


class DaemonSocketListener:
    """Non-blocking AF_UNIX server managing warm ``svxiv`` daemon client requests.

    Designed to plug directly into GLib's main loop via ``GLib.io_add_watch``
    (using :meth:`fileno` and :meth:`accept_once`) or to be driven directly in
    isolated unit tests without GTK.
    """

    def __init__(
        self,
        on_open: Callable[[dict[str, Any], Callable[[dict[str, Any]], None]], None],
        *,
        on_shutdown: Callable[[], None] | None = None,
        socket_path: Path | None = None,
    ) -> None:
        """Bind and listen on the Unix domain socket.

        Args:
            on_open: Callback ``(request, respond)`` invoked for ``cmd == "open"``.
                Calling ``respond(dict)`` writes the JSON reply and closes the client socket.
            on_shutdown: Optional callback invoked when ``cmd == "quit"`` is received.
            socket_path: Socket path override (defaults to :func:`default_socket_path`).
        """
        self.socket_path = socket_path or default_socket_path()
        self._on_open = on_open
        self._on_shutdown = on_shutdown
        self._sock: socket.socket | None = None

    def start(self) -> Path:
        """Bind the Unix domain socket, removing any stale unattached socket file."""
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        if self.socket_path.exists():
            if is_daemon_running(self.socket_path, timeout=0.25):
                raise RuntimeError(f"svxiv daemon is already running at {self.socket_path}")
            self.socket_path.unlink(missing_ok=True)

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.socket_path))
        os.chmod(self.socket_path, 0o600)
        sock.listen(16)
        sock.setblocking(False)
        self._sock = sock
        return self.socket_path

    def fileno(self) -> int:
        """Return the listening socket file descriptor for ``GLib.io_add_watch``."""
        if self._sock is None:
            raise RuntimeError("DaemonSocketListener has not been started")
        return self._sock.fileno()

    def accept_once(self) -> bool:
        """Accept and dispatch one pending client connection.

        Returns:
            True to keep the IO watch alive, False if listener is closed.
        """
        if self._sock is None:
            return False
        try:
            conn, _ = self._sock.accept()
        except BlockingIOError:
            return True
        except OSError:
            return False

        conn.settimeout(5.0)
        try:
            raw = _read_line(conn)
            request = decode_message(raw)
        except (OSError, ValueError, TypeError) as exc:
            self._send_and_close(conn, {"ok": False, "error": str(exc)})
            return True

        cmd = request.get("cmd")
        if cmd == "ping":
            self._send_and_close(conn, {"ok": True, "pid": os.getpid()})
            return True

        if cmd == "quit":
            self._send_and_close(conn, {"ok": True, "shutdown": True})
            if self._on_shutdown is not None:
                self._on_shutdown()
            return False

        if cmd == "open":
            replied = False

            def _respond(reply: dict[str, Any]) -> None:
                nonlocal replied
                if replied:
                    return
                replied = True
                self._send_and_close(conn, reply)

            try:
                self._on_open(request, _respond)
            except Exception as exc:  # noqa: BLE001
                _respond({"ok": False, "error": str(exc), "exit_code": 1})
            return True

        self._send_and_close(conn, {"ok": False, "error": f"Unknown command: {cmd!r}"})
        return True

    @staticmethod
    def _send_and_close(conn: socket.socket, reply: dict[str, Any]) -> None:
        """Write a JSON reply frame and close the client socket cleanly."""
        try:
            conn.sendall(encode_message(reply))
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def close(self) -> None:
        """Close the listening socket and remove the socket file from disk."""
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass


__all__ = [
    "DaemonSocketListener",
    "build_open_request",
    "decode_message",
    "default_socket_path",
    "encode_message",
    "is_daemon_running",
    "send_daemon_request",
]
