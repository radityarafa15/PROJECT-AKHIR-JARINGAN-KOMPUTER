"""
tcp_client.py - Versi A (TCP, SOCK_STREAM) client File Transfer + Ping.

Contoh:
  python tcp_client.py --server 192.168.1.10 send testfiles/file_1MB.bin
  python tcp_client.py --server 192.168.1.10 ping --count 100
"""

import argparse
import json
import os
import socket

import common as c
from tcp_server import recv_msg


def connect(server: str, port: int, nodelay: bool = False):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if nodelay:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    t0 = c.now()
    sock.connect((server, port))               # memicu 3-way handshake SYN, SYN-ACK, ACK
    connect_ms = (c.now() - t0) * 1000
    print(f"[TCP] terhubung ke {server}:{port} (handshake {connect_ms:.3f} ms)")
    return sock, connect_ms


def cmd_send(args):
    size = os.path.getsize(args.file)
    digest = c.sha256_file(args.file)
    total_chunks = (size + args.chunk - 1) // args.chunk

    sock, connect_ms = connect(args.server, args.port, args.nodelay)
    meta = {"name": os.path.basename(args.file), "size": size,
            "sha256": digest, "chunks": total_chunks, "chunk_size": args.chunk}

    t_start = c.now()
    sock.sendall(c.pack(c.MSG_START, 0, json.dumps(meta).encode()))
    msg_type, _, _ = recv_msg(sock)
    assert msg_type == c.MSG_START_ACK, "server tidak membalas START_ACK"

    seq = 0
    with open(args.file, "rb") as f:
        while True:
            data = f.read(args.chunk)
            if not data:
                break
            sock.sendall(c.pack(c.MSG_DATA, seq, data))
            seq += 1

    sock.sendall(c.pack(c.MSG_END, seq))
    msg_type, _, payload = recv_msg(sock)
    t_end = c.now()
    result = json.loads(payload.decode())
    sock.close()                                 # memicu FIN / FIN-ACK (terminasi)

    duration = t_end - t_start
    throughput_kbps = (size * 8 / 1000) / duration if duration > 0 else 0
    loss = 100 * (1 - result["chunks_received"] / total_chunks) if total_chunks else 0

    print(f"[TCP] terkirim {seq} chunk, {c.fmt_bytes(size)} dalam {duration:.4f} s")
    print(f"[TCP] throughput {throughput_kbps:.2f} kbps | diterima "
          f"{result['chunks_received']}/{total_chunks} chunk | integritas "
          f"{'OK' if result['integrity_ok'] else 'GAGAL'}")

    c.log_result({
        "protocol": "TCP", "mode": "send", "server": args.server,
        "file": meta["name"], "file_size": size, "chunk_size": args.chunk,
        "chunks_sent": seq, "chunks_received": result["chunks_received"],
        "loss_pct": round(loss, 3), "duration_s": round(duration, 6),
        "throughput_kbps": round(throughput_kbps, 2),
        "integrity_ok": result["integrity_ok"],
        "note": f"connect_ms={connect_ms:.3f};nodelay={args.nodelay}",
    }, args.log)


def cmd_ping(args):
    sock, connect_ms = connect(args.server, args.port, args.nodelay)
    payload = b"x" * args.size
    rtts = []
    for seq in range(args.count):
        t0 = c.now()
        sock.sendall(c.pack(c.MSG_PING, seq, payload))
        msg_type, rseq, _ = recv_msg(sock)
        rtt = (c.now() - t0) * 1000
        if msg_type == c.MSG_PONG and rseq == seq:
            rtts.append(rtt)
    sock.close()

    st = c.rtt_stats(rtts)
    print(f"[TCP] ping {len(rtts)}/{args.count} balasan | RTT min/avg/max = "
          f"{st['rtt_min_ms']}/{st['rtt_avg_ms']}/{st['rtt_max_ms']} ms | "
          f"jitter {st['rtt_jitter_ms']} ms")
    c.log_result({
        "protocol": "TCP", "mode": "ping", "server": args.server,
        "file_size": args.size, "chunks_sent": args.count,
        "chunks_received": len(rtts),
        "loss_pct": round(100 * (1 - len(rtts) / args.count), 3),
        "integrity_ok": len(rtts) == args.count,
        "note": f"connect_ms={connect_ms:.3f}", **st,
    }, args.log)


def main():
    ap = argparse.ArgumentParser(description="TCP File Transfer Client")
    ap.add_argument("--server", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=c.TCP_PORT)
    ap.add_argument("--log", default="results.csv")
    ap.add_argument("--nodelay", action="store_true",
                    help="aktifkan TCP_NODELAY (matikan Nagle)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("send", help="kirim file ke server")
    s.add_argument("file")
    s.add_argument("--chunk", type=int, default=c.CHUNK_SIZE)
    s.set_defaults(func=cmd_send)

    p = sub.add_parser("ping", help="ukur RTT level aplikasi")
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--size", type=int, default=c.PING_SIZE)
    p.set_defaults(func=cmd_ping)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
