"""
run_scenario.py - Menjalankan seluruh skenario uji secara otomatis di laptop CLIENT,
dengan workload yang sama persis untuk TCP dan UDP.

Pastikan tcp_server.py dan udp_server.py sudah berjalan di laptop SERVER.

Contoh:
  python run_scenario.py --server 192.168.1.10 --repeat 5

Setiap file uji dikirim --repeat kali via TCP lalu via UDP, ditambah uji ping.
Semua hasil masuk ke results.csv.
"""

import argparse
import subprocess
import sys
import time

FILES = ["file_10KB.bin", "file_100KB.bin", "file_1MB.bin", "file_5MB.bin"]


def run(cmd):
    print(">>", " ".join(cmd))
    subprocess.run(cmd, check=False)
    time.sleep(0.5)  # jeda kecil agar capture Wireshark mudah dipisah


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True)
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--ping-count", type=int, default=100)
    ap.add_argument("--only", choices=["tcp", "udp"], help="jalankan satu protokol saja")
    ap.add_argument("--log", default="results.csv")
    args = ap.parse_args()

    py = sys.executable
    protos = [args.only] if args.only else ["tcp", "udp"]
    for proto in protos:
        client = f"{proto}_client.py"
        base = [py, client, "--server", args.server, "--log", args.log]
        run(base + ["ping", "--count", str(args.ping_count)])
        for fname in FILES:
            for _ in range(args.repeat):
                run(base + ["send", f"testfiles/{fname}"])
    print(f"\nSelesai. Hasil di {args.log}")


if __name__ == "__main__":
    main()
