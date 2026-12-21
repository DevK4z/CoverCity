"""Chạy lại từng mutant bị mutmut ghi "timeout" với giới hạn 120 giây và ít tiến trình song song.

Khi máy tải nặng, mutant SỐNG SÓT phải chạy hết bộ test nên dễ vượt giới hạn của mutmut và
bị ghi "timeout"; tính chúng là "phát hiện" sẽ thổi phồng tỷ lệ. Script này phân biệt phát hiện
thật (test đỏ), treo thật và sống sót. Chạy trong core/ sau ``mutmut run``.
"""
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

names = [line.split(":")[0].strip() for line in
         subprocess.run(["mutmut", "results"], capture_output=True, text=True).stdout.splitlines()
         if line.rstrip().endswith("timeout")]


def check(name: str) -> tuple[str, str]:
    env = {**os.environ, "MUTANT_UNDER_TEST": name, "PYTHONPATH": "src"}
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
                            "tests/test_coverage.py", "tests/test_coverage_internals.py",
                            "tests/test_properties.py"], cwd="mutants", env=env, capture_output=True, timeout=120)
        return name, {0: "survived", 1: "killed"}.get(r.returncode, f"exit {r.returncode}")
    except subprocess.TimeoutExpired:
        return name, "hang"


with ThreadPoolExecutor(6) as ex:
    out = dict(ex.map(check, names))
print(Counter(out.values()))
print("\n".join(f"{k}: {v}" for k, v in out.items() if v != "killed"))
Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
