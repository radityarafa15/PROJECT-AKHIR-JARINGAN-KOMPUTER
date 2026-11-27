"""
udp_client.py - Versi B (UDP, SOCK_DGRAM) client File Transfer + Ping.

Contoh:
  python udp_client.py --server 192.168.1.10 send testfiles/file_1MB.bin
  python udp_client.py --server 192.168.1.10 ping --count 100

Catatan desain:
  - Pesan kontrol (START dan END) diulang jika tidak dibalas (timeout), supaya
    sesi tidak macet. Ini satu-satunya "keandalan" yang ditambahkan.
  - Potongan DATA dikirim SEKALI saja tanpa retransmisi, persis sifat UDP.
    Jika ada yang hilang, server melaporkannya dan hash file tidak cocok.
"""

import argparse
import json
import os
import socket
import time
import uuid

import common as c

TIMEOUT = 1.0
RETRIES = 5


def request(sock, addr, packet, expect_type):
    """Kirim pesan kontrol dan tunggu balasan tertentu, ulang jika timeout."""
    for attempt in range(1, RETRIES + 1):
        sock.sendto(packet, addr)
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            sock.settimeout(max(0.01, deadline - time.time()))
            try:
                data, _ = sock.recvfrom(65535)
            except socket.timeout:
                break
            msg_type, seq, payload = c.unpack(data)
            if msg_type == expect_type:
                return seq, payload, attempt
        print(f"[UDP] timeout menunggu {c.MSG_NAMES[expect_type]}, ulang ({attempt}/{RETRIES})")
    raise TimeoutError(f"server tidak membalas {c.MSG_NAMES[expect_type]}")


def cmd_send(args):
    size = os.path.getsize(args.file)
    digest = c.sha256_file(args.file)
    total_chunks = (size + args.chunk - 1) // args.chunk
    addr = (args.server, args.port)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)

    meta = {"name": os.path.basename(args.file), "size": size, "sha256": digest,
            "chunks": total_chunks, "chunk_size": args.chunk,
            "session": uuid.uuid4().hex[:8]}

    t_start = c.now()
    _, _, start_tries = request(sock, addr, c.pack(c.MSG_START, 0, json.dumps(meta).encode()),
                                c.MSG_START_ACK)

    seq = 0
    with open(args.file, "rb") as f:
        while True:
            data = f.read(args.chunk)
            if not data:
                break
            sock.sendto(c.pack(c.MSG_DATA, seq, data), addr)
            seq += 1
            if args.gap_us:
                time.sleep(args.gap_us / 1e6)

    _, payload, end_tries = request(sock, addr, c.pack(c.MSG_END, seq), c.MSG_RESULT)
    t_end = c.now()
    sock.close()
    result = json.loads(payload.decode())

    duration = t_end - t_start
    throughput_kbps = (size * 8 / 1000) / duration if duration > 0 else 0
    goodput_kbps = (result["received_bytes"] * 8 / 1000) / duration if duration > 0 else 0
    loss = 100 * result["missing_count"] / total_chunks if total_chunks else 0

    print(f"[UDP] terkirim {seq} chunk, {c.fmt_bytes(size)} dalam {duration:.4f} s")
    print(f"[UDP] throughput {throughput_kbps:.2f} kbps (goodput {goodput_kbps:.2f} kbps) | "
          f"diterima {result['chunks_received']}/{total_chunks} chunk | hilang "
          f"{result['missing_count']} ({loss:.2f}%) | integritas "
          f"{'OK' if result['integrity_ok'] else 'GAGAL'}")
    if result["missing_count"]:
        print(f"[UDP] contoh seq yang hilang: {result['missing_sample']}")

    c.log_result({
        "protocol": "UDP", "mode": "send", "server": args.server,
        "file": meta["name"], "file_size": size, "chunk_size": args.chunk,
        "chunks_sent": seq, "chunks_received": result["chunks_received"],
        "loss_pct": round(loss, 3), "duration_s": round(duration, 6),
        "throughput_kbps": round(throughput_kbps, 2),
        "integrity_ok": result["integrity_ok"],
        "note": (f"goodput_kbps={goodput_kbps:.2f};start_tries={start_tries};"
                 f"end_tries={end_tries};gap_us={args.gap_us};"
                 f"drop_sim={result['dropped_simulated']}"),
    }, args.log)


def cmd_ping(args):
    addr = (args.server, args.port)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    payload = b"x" * args.size
    rtts = []
    for seq in range(args.count):
        t0 = c.now()
        sock.sendto(c.pack(c.MSG_PING, seq, payload), addr)
        deadline = time.time() + TIMEOUT
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                print(f"[UDP] ping seq={seq} timeout (hilang)")
                break
            sock.settimeout(remaining)
            try:
                data, _ = sock.recvfrom(65535)
            except socket.timeout:
                print(f"[UDP] ping seq={seq} timeout (hilang)")
                break
            msg_type, rseq, _ = c.unpack(data)
            if msg_type == c.MSG_PONG and rseq == seq:
                rtts.append((c.now() - t0) * 1000)
                break
    sock.close()

    st = c.rtt_stats(rtts)
    print(f"[UDP] ping {len(rtts)}/{args.count} balasan | RTT min/avg/max = "
          f"{st['rtt_min_ms']}/{st['rtt_avg_ms']}/{st['rtt_max_ms']} ms | "
          f"jitter {st['rtt_jitter_ms']} ms")
    c.log_result({
        "protocol": "UDP", "mode": "ping", "server": args.server,
        "file_size": args.size, "chunks_sent": args.count,
        "chunks_received": len(rtts),
        "loss_pct": round(100 * (1 - len(rtts) / args.count), 3),
        "integrity_ok": len(rtts) == args.count, **st,
    }, args.log)


def main():
    ap = argparse.ArgumentParser(description="UDP File Transfer Client")
    ap.add_argument("--server", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=c.UDP_PORT)
    ap.add_argument("--log", default="results.csv")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("send", help="kirim file ke server")
    s.add_argument("file")
    s.add_argument("--chunk", type=int, default=c.CHUNK_SIZE)
    s.add_argument("--gap-us", type=int, default=0,
                   help="jeda antar datagram (mikrodetik), 0 = secepatnya")
    s.set_defaults(func=cmd_send)

    p = sub.add_parser("ping", help="ukur RTT level aplikasi")
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--size", type=int, default=c.PING_SIZE)
    p.set_defaults(func=cmd_ping)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
