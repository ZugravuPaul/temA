import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

TARGETS = dict(s.split("=", 1) for s in os.getenv("TARGETS", "vulnerable=http://localhost:8000").split(","))
MAX_EXAMPLES = os.getenv("MAX_EXAMPLES", "25")
CHECKS = os.getenv("CHECKS", "not_a_server_error,status_code_conformance,content_type_conformance,ignored_auth")
OUT = Path(os.getenv("REPORT_DIR", "/reports" if Path("/reports").exists() else "reports"))


def token_for(url: str) -> str:
    for _ in range(60):
        try:
            if requests.get(url + "/health", timeout=2).ok:
                break
        except requests.RequestException:
            time.sleep(1)
    r = requests.post(url + "/api/v2/auth/login", json={"username": "alice", "password": "Alice!2026"}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


def fuzz(name: str, url: str) -> dict:
    print(f"\n========== Schemathesis -> {name} ({url}) ==========", flush=True)
    cmd = [
        "st", "run", f"{url}/openapi.json",
        "--experimental", "openapi-3.1",      # FastAPI generează OpenAPI 3.1
        "--checks", CHECKS,
        "-H", f"Authorization: Bearer {token_for(url)}",
        "--hypothesis-max-examples", MAX_EXAMPLES,
        "--hypothesis-seed", "1337",          # reproductibil
        "--hypothesis-derandomize",
        "--junit-xml", str(OUT / f"fuzz-{name}.xml"),
        "--request-timeout", "10000",
        "--no-color",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    output = proc.stdout + proc.stderr
    (OUT / f"fuzz-{name}.txt").write_text(output, encoding="utf-8")
    print(output[-6000:])
    summary = re.findall(r"(\d+) (passed|failed|errored|skipped)", output.split("SUMMARY")[-1])
    return {"exit_code": proc.returncode, "summary": {k: int(v) for v, k in summary}}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    results = {name: fuzz(name, url) for name, url in TARGETS.items()}
    print("\n========== Sumar fuzzing ==========")
    for name, r in results.items():
        print(f" {name:<12} exit={r['exit_code']}  {r['summary']}  (detalii: reports/fuzz-{name}.txt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
