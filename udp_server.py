"""
udp_server.py - Versi B (UDP, SOCK_DGRAM) server File Transfer + Ping.

UDP tidak punya koneksi, urutan, maupun retransmisi. Server ini HANYA mencatat
potongan (chunk) yang benar-benar tiba berdasarkan nomor urut (seq), lalu
melaporkan berapa yang hilang dan apakah hash file cocok. Tidak ada
retransmisi data, sehingga dampak packet loss terlihat langsung di level
aplikasi (ini yang dibandingkan dengan TCP).

Jalankan:  python udp_server.py [--host 0.0.0.0] [--port 5002] [--drop 0.0]
  --drop 0.05  -> simulasi: buang 5% datagram DATA yang masuk (untuk uji loss)
"""

import argparse
import hashlib
import json
import os
import random
import socket

import common as c

MAX_DGRAM = 65535


class Session:
    def __init__(self, meta):
        self.meta = meta
        self.chunks = {}          # seq -> bytes (dict: tahan duplikat & urutan acak)
        self.dropped_sim = 0
        self.result = None        # disimpan agar END yang diulang dapat jawaban sama


def finish(sess: Session) -> dict:
    os.makedirs(c.RECV_DIR, exist_ok=True)
    path = os.path.join(c.RECV_DIR, "udp_" + os.path.basename(sess.meta["name"]))
    h = hashlib.sha256()
    received_bytes = 0
    with open(path, "wb") as out:
        for seq in sorted(sess.chunks):
            data = sess.chunks[seq]
            out.write(data)
            h.update(data)
            received_bytes += len(data)
    total = sess.meta["chunks"]
    missing = [s for s in range(total) if s not in sess.chunks]
    digest = h.hexdigest()
    return {
        "received_bytes": received_bytes,
        "chunks_received": len(sess.chunks),
        "missing_count": len(missing),
        "missing_sample": missing[:30],
        "dropped_simulated": sess.dropped_sim,
        "sha256": digest,
        "integrity_ok": digest == sess.meta["sha256"],
    }


def main():
    ap = argparse.ArgumentParser(description="UDP File Transfer Server")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=c.UDP_PORT)
    ap.add_argument("--drop", type=float, default=0.0,
                    help="probabilitas membuang datagram DATA (simulasi loss)")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    sock.bind((args.host, args.port))
    sock.settimeout(0.5)  # agar Ctrl+C tetap responsif di Windows
    print(f"[UDP] server siap di {args.host}:{args.port}  "
          f"(drop simulasi {args.drop * 100:.1f}%)  Ctrl+C untuk berhenti")

    sessions = {}  # alamat client -> Session

    try:
        while True:
            try:
                packet, addr = sock.recvfrom(MAX_DGRAM)
            except socket.timeout:
                continue
            if len(packet) < c.APP_HDR_SIZE:
                continue
            msg_type, seq, payload = c.unpack(packet)

            if msg_type == c.MSG_PING:
                sock.sendto(c.pack(c.MSG_PONG, seq, payload), addr)

            elif msg_type == c.MSG_START:
                meta = json.loads(payload.decode())
                sess = sessions.get(addr)
                if sess is None or sess.meta.get("session") != meta.get("session"):
                    sessions[addr] = Session(meta)
                    print(f"[UDP] menerima '{meta['name']}' ({c.fmt_bytes(meta['size'])}) "
                          f"dari {addr[0]}:{addr[1]}")
                sock.sendto(c.pack(c.MSG_START_ACK, 0), addr)

            elif msg_type == c.MSG_DATA:
                sess = sessions.get(addr)
                if sess is None or sess.result is not None:
                    continue
                if args.drop and random.random() < args.drop:
                    sess.dropped_sim += 1
                    continue
                sess.chunks[seq] = payload

            elif msg_type == c.MSG_END:
                sess = sessions.get(addr)
                if sess is None:
                    continue
                if sess.result is None:
                    sess.result = finish(sess)
                    r = sess.result
                    print(f"[UDP] selesai: {r['chunks_received']}/{sess.meta['chunks']} chunk, "
                          f"hilang {r['missing_count']}, integritas "
                          f"{'OK' if r['integrity_ok'] else 'GAGAL'}")
                sock.sendto(c.pack(c.MSG_RESULT, 0, json.dumps(sess.result).encode()), addr)
    except KeyboardInterrupt:
        print("\n[UDP] server berhenti")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
