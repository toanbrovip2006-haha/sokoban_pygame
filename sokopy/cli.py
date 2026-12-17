"""Chạy bộ giải trên terminal (không cần pygame):

    python -m sokopy.cli                 # giải mọi màn trong levels/ bằng A*
    python -m sokopy.cli levels/3.txt   # một màn
    python -m sokopy.cli -s levels/3.txt   # in kèm chuỗi lời giải
"""
import argparse
import glob
import os
import sys

from .paths import LEVEL_DIR, natural as _natural
from .core import Level, verify_solution
from .solver import solve


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("-t", "--time", type=float, default=30.0, help="giới hạn thời gian mỗi lần giải (giây)")
    ap.add_argument("-s", "--show", action="store_true", help="in chuỗi lời giải")
    a = ap.parse_args(argv)
    files = a.files or sorted(glob.glob(os.path.join(LEVEL_DIR, "*.txt")), key=_natural)
    print(f"{'màn':<14}{'kết quả':<9}{'đẩy':>5}{'bước':>6}{'mở rộng':>10}{'thời gian':>11}  xác minh")
    bad = 0
    for f in files:
        lv = Level.from_file(f)
        r = solve(lv, max_time=a.time)
        ok = verify_solution(lv, r.solution) if r.ok else None
        bad += (ok is False)
        print(f"{os.path.basename(f):<14}{r.status:<9}{r.pushes:>5}{r.moves:>6}"
              f"{r.expanded:>10,}{r.elapsed:>10.3f}s  {'OK' if ok else ('SAI' if ok is False else '-')}")
        if a.show and r.ok:
            print("   ", r.solution)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
