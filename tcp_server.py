"""
tcp_server.py - Versi A (TCP, SOCK_STREAM) server File Transfer + Ping.

Jalankan:  python tcp_server.py [--host 0.0.0.0] [--port 5001]
"""

import argparse
import hashlib
import json
import os
import socket

import common as c


def recv_exact(conn: socket.socket, n: int) -> bytes:
    """TCP adalah byte stream: baca tepat n byte (bisa butuh beberapa recv)."""
    buf = bytearray()
    while len(buf) < n:
        part = conn.recv(n - len(buf))
        if not part:
            raise ConnectionError("koneksi ditutup oleh client")
        buf.extend(part)
    return bytes(buf)


def recv_msg(conn: socket.socket):
    """Baca satu pesan aplikasi: header 7 byte lalu payload sepanjang 'length'."""
    hdr = recv_exact(conn, c.APP_HDR_SIZE)
    msg_type, seq, length = c.APP_HDR.unpack(hdr)
    payload = recv_exact(conn, length) if length else b""
    return msg_type, seq, payload


def handle_client(conn: socket.socket, addr) -> None:
    print(f"[TCP] koneksi dari {addr[0]}:{addr[1]}")
    out = None
    h = None
    meta = {}
    received_bytes = 0
    chunks = 0
    try:
        while True:
            msg_type, seq, payload = recv_msg(conn)

            if msg_type == c.MSG_PING:
                conn.sendall(c.pack(c.MSG_PONG, seq, payload))

            elif msg_type == c.MSG_START:
                meta = json.loads(payload.decode())
                os.makedirs(c.RECV_DIR, exist_ok=True)
                path = os.path.join(c.RECV_DIR, "tcp_" + os.path.basename(meta["name"]))
                out = open(path, "wb")
                h = hashlib.sha256()
                received_bytes = chunks = 0
                print(f"[TCP] menerima '{meta['name']}' ({c.fmt_bytes(meta['size'])})")
                conn.sendall(c.pack(c.MSG_START_ACK, 0))

            elif msg_type == c.MSG_DATA:
                out.write(payload)
                h.update(payload)
                received_bytes += len(payload)
                chunks += 1

            elif msg_type == c.MSG_END:
                out.close()
                digest = h.hexdigest()
                ok = digest == meta.get("sha256")
                result = {
                    "received_bytes": received_bytes,
                    "chunks_received": chunks,
                    "sha256": digest,
                    "integrity_ok": ok,
                }
                conn.sendall(c.pack(c.MSG_RESULT, 0, json.dumps(result).encode()))
                print(f"[TCP] selesai: {chunks} chunk, {c.fmt_bytes(received_bytes)}, "
                      f"integritas {'OK' if ok else 'GAGAL'}")
    except ConnectionError:
        pass
    finally:
        if out and not out.closed:
            out.close()
        conn.close()
        print(f"[TCP] koneksi {addr[0]}:{addr[1]} ditutup")


def main():
    ap = argparse.ArgumentParser(description="TCP File Transfer Server")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=c.TCP_PORT)
    args = ap.parse_args()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((args.host, args.port))
    srv.listen(5)
    srv.settimeout(0.5)    # agar Ctrl+C tetap responsif di Windows
    print(f"[TCP] server listen di {args.host}:{args.port}  (Ctrl+C untuk berhenti)")

    try:
        while True:
            try:
                conn, addr = srv.accept()      # di sini 3-way handshake sudah selesai
            except socket.timeout:
                continue
            conn.settimeout(None)              # koneksi data tetap blocking
            handle_client(conn, addr)
    except KeyboardInterrupt:
        print("\n[TCP] server berhenti")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
