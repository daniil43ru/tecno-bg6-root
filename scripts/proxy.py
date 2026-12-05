#!/usr/bin/env python3
"""proxy.py — минимальный HTTP/HTTPS(CONNECT) прокси.

Полезно для reverse-tethering: если у телефона нет интернета, можно дать Termux сеть через хост:

    # на хосте (в сети):
    python3 proxy.py 8080
    # пробросить порт на телефон:
    adb reverse tcp:8080 tcp:8080
    # внутри Termux:
    export http_proxy=http://127.0.0.1:8080 https_proxy=http://127.0.0.1:8080
    pkg update
"""
import select
import socket
import sys
import threading
from urllib.parse import urlparse

LISTEN = ("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8080)


def pipe(a, b):
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], 120)
            if not r:
                break
            for s in r:
                d = s.recv(65536)
                if not d:
                    return
                (b if s is a else a).sendall(d)
    except Exception:
        pass
    finally:
        for s in (a, b):
            try:
                s.close()
            except Exception:
                pass


def handle(conn):
    remote = None
    try:
        conn.settimeout(30)
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(4096)
            if not chunk:
                return
            data += chunk
        header, _, rest = data.partition(b"\r\n\r\n")
        method, target, _ = header.split(b"\r\n", 1)[0].decode("latin1").split(" ", 2)

        if method.upper() == "CONNECT":
            host, _, port = target.partition(":")
            remote = socket.create_connection((host, int(port or 443)), timeout=20)
            conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            if rest:
                remote.sendall(rest)
        else:
            u = urlparse(target)
            path = (u.path or "/") + (("?" + u.query) if u.query else "")
            remote = socket.create_connection((u.hostname, u.port or 80), timeout=20)
            hdrs = [h for h in header.split(b"\r\n")[1:] if not h.lower().startswith(b"proxy-connection:")]
            remote.sendall(f"{method} {path} HTTP/1.1\r\n".encode("latin1") + b"\r\n".join(hdrs) + b"\r\n\r\n" + rest)

        conn.settimeout(None)
        remote.settimeout(None)
        pipe(conn, remote)
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        if remote:
            try:
                remote.close()
            except Exception:
                pass


def main():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(LISTEN)
    s.listen(100)
    print(f"proxy listening on {LISTEN}", flush=True)
    while True:
        c, _ = s.accept()
        threading.Thread(target=handle, args=(c,), daemon=True).start()


if __name__ == "__main__":
    main()
