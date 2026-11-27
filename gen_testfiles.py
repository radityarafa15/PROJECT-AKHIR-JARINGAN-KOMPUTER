"""
gen_testfiles.py - Membuat file uji yang IDENTIK (seed tetap) untuk TCP dan UDP.

Jalankan sekali di laptop CLIENT:  python gen_testfiles.py
Hasil: folder testfiles/ berisi file_10KB.bin, file_100KB.bin, file_1MB.bin, file_5MB.bin
"""

import os
import random

SIZES = {"10KB": 10 * 1024, "100KB": 100 * 1024, "1MB": 1024 * 1024, "5MB": 5 * 1024 * 1024}


def main():
    os.makedirs("testfiles", exist_ok=True)
    rng = random.Random(2026)
    for label, size in SIZES.items():
        path = os.path.join("testfiles", f"file_{label}.bin")
        with open(path, "wb") as f:
            f.write(rng.randbytes(size))
        print(f"dibuat {path} ({size} byte)")


if __name__ == "__main__":
    main()
