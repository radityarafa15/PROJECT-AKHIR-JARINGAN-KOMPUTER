"""
common.py - Konstanta dan fungsi bantu yang dipakai bersama oleh versi TCP dan UDP.

Layanan: Simple File Transfer Protocol (custom) + mode PING (request-response)
untuk mengukur RTT di level aplikasi.

Agar perbandingan TCP vs UDP apple-to-apple:
  - Ukuran potongan data (CHUNK_SIZE) sama di kedua versi.
  - File uji yang dikirim sama persis (dibuat oleh gen_testfiles.py).
  - Integritas dicek dengan SHA-256 yang sama di kedua versi.
"""

import csv
import hashlib
import os
import struct
import time
from datetime import datetime

TCP_PORT = 5001
UDP_PORT = 5002
CHUNK_SIZE = 1024
PING_SIZE = 64
RECV_DIR = "received"

# Header aplikasi 7 byte (big-endian): type (1 B), seq (4 B), length (2 B)
APP_HDR = struct.Struct("!BIH")
APP_HDR_SIZE = APP_HDR.size

MSG_START = 1       # client -> server : metadata file (JSON)
MSG_START_ACK = 2   # server -> client : siap menerima
MSG_DATA = 3        # client -> server : potongan file
MSG_END = 4         # client -> server : selesai kirim
MSG_RESULT = 5      # server -> client : hasil (JSON: hash, byte diterima, dll.)
MSG_PING = 6        # client -> server : request ping
MSG_PONG = 7        # server -> client : balasan ping

MSG_NAMES = {
    MSG_START: "START", MSG_START_ACK: "START_ACK", MSG_DATA: "DATA",
    MSG_END: "END", MSG_RESULT: "RESULT", MSG_PING: "PING", MSG_PONG: "PONG",
}


def pack(msg_type: int, seq: int, payload: bytes = b"") -> bytes:
    """Bungkus payload dengan header aplikasi 7 byte."""
    return APP_HDR.pack(msg_type, seq, len(payload)) + payload


def unpack(packet: bytes):
    """Pisahkan header aplikasi dan payload. Return (type, seq, payload)."""
    msg_type, seq, length = APP_HDR.unpack_from(packet)
    payload = packet[APP_HDR_SIZE:APP_HDR_SIZE + length]
    return msg_type, seq, payload


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def now() -> float:
    return time.perf_counter()


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.2f} {unit}"
        n /= 1024
    return f"{n:.2f} TB"


RESULT_FIELDS = [
    "timestamp", "protocol", "mode", "server", "file", "file_size",
    "chunk_size", "chunks_sent", "chunks_received", "loss_pct",
    "duration_s", "throughput_kbps", "rtt_min_ms", "rtt_avg_ms",
    "rtt_max_ms", "rtt_jitter_ms", "integrity_ok", "note",
]


def log_result(row: dict, path: str = "results.csv") -> None:
    exists = os.path.exists(path)
    row = {k: row.get(k, "") for k in RESULT_FIELDS}
    row["timestamp"] = datetime.now().isoformat(timespec="seconds")
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RESULT_FIELDS)
        if not exists:
            w.writeheader()
        w.writerow(row)
    print(f"[log] hasil dicatat ke {path}")


def rtt_stats(rtts_ms):
    """Hitung min/avg/max/jitter (rata-rata selisih RTT berurutan)."""
    if not rtts_ms:
        return {"rtt_min_ms": "", "rtt_avg_ms": "", "rtt_max_ms": "", "rtt_jitter_ms": ""}
    jitter = 0.0
    if len(rtts_ms) > 1:
        diffs = [abs(rtts_ms[i] - rtts_ms[i - 1]) for i in range(1, len(rtts_ms))]
        jitter = sum(diffs) / len(diffs)
    return {
        "rtt_min_ms": round(min(rtts_ms), 3),
        "rtt_avg_ms": round(sum(rtts_ms) / len(rtts_ms), 3),
        "rtt_max_ms": round(max(rtts_ms), 3),
        "rtt_jitter_ms": round(jitter, 3),
    }
