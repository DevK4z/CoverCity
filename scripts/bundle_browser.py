"""Đóng gói lõi, dịch vụ và dữ liệu cho bản chạy trong trình duyệt (GitHub Pages)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "public" / "covercity.zip"
OUT.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for base, folder in (("core/src", "covercity_core"), ("api/src", "covercity_api"), (".", "data/caugiay")):
        for f in sorted((ROOT / base / folder).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.name != "main.py":
                z.write(f, f.relative_to(ROOT / base))
print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size / 1e6:.1f} MB")
