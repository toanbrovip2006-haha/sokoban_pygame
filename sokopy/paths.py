"""Đường dẫn dùng chung (không phụ thuộc pygame)."""
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVEL_DIR = os.path.join(BASE, "levels")
CUSTOM_DIR = os.path.join(LEVEL_DIR, "custom")


def natural(path):
    """Khóa sắp xếp tự nhiên: 2.txt < 10.txt."""
    name = os.path.basename(path)
    m = re.findall(r"\d+", name)
    return (int(m[0]) if m else 10 ** 9, name)
