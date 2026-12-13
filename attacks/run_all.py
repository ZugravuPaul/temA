"""
Rulează toate PoC-urile pe una sau mai multe ținte și compară rezultatele.

    python run_all.py --targets vulnerable=http://localhost:8000 secure=http://localhost:8001

În docker-compose țintele vin din variabila TARGETS.
Cod de ieșire 0 = ținta "vulnerable" e vulnerabilă la tot ȘI ținta "secure" blochează tot.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

from pocs import POCS, Target

USE_COLOR = sys.stdout.isatty() and os.getenv("NO_COLOR") is None
RED, GREEN, YELLOW, DIM, BOLD, RESET = (
    ("\033[91m", "\033[92m", "\033[93m", "\033[2m", "\033[1m", "\033[0m") if USE_COLOR else ("",) * 6
)


def wait_for(url: str, seconds: int = 60) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if requests.get(url + "/health", timeout=2).ok:
                return
        except requests.RequestException:
            pass
        time.sleep(1)
    raise SystemExit(f"Ținta {url} nu răspunde la /health")


def run_target(name: str, url: str) -> list:
    wait_for(url)
    mode = requests.get(url + "/health").json().get("mode")
    print(f"\n{BOLD}=== Ținta: {name} ({url}) - mod raportat de server: {mode} ==={RESET}")
    t = Target(name, url)
    results = []
    for p in POCS:
        try:
            vulnerable, evidence = p.func(t)
            status = "VULNERABLE" if vulnerable else "BLOCKED"
        except Exception as e:  # noqa: BLE001
            status, evidence = "ERROR", f"{type(e).__name__}: {e}"
        color = {"VULNERABLE": RED, "BLOCKED": GREEN}.get(status, YELLOW)
        print(f" [{p.id}] {p.owasp:<14} {color}{status:<10}{RESET} {p.title}")
        print(f"      {DIM}{evidence}{RESET}")
        results.append({"id": p.id, "owasp": p.owasp, "title": p.title, "status": status, "evidence": evidence})
    return results


def write_reports(all_results: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
    names = list(all_results)
    lines = [
        "# Rezultate PoC - API Security Lab",
        "",
        f"Generat: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "| # | OWASP | Test | " + " | ".join(names) + " |",
        "|---|---|---|" + "---|" * len(names),
    ]
    for i, p in enumerate(POCS):
        cells = []
        for n in names:
            st = all_results[n][i]["status"]
            cells.append({"VULNERABLE": "🔴 VULNERABLE", "BLOCKED": "🟢 BLOCKED"}.get(st, "🟡 " + st))
        lines.append(f"| {p.id} | {p.owasp} | {p.title} | " + " | ".join(cells) + " |")
    lines += ["", "## Dovezi", ""]
    for n in names:
        lines += [f"### {n}", ""]
        for r in all_results[n]:
            lines.append(f"- **[{r['id']}] {r['title']}** - `{r['status']}`: {r['evidence']}")
        lines.append("")
    (out_dir / "results.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--targets", nargs="*", help="nume=url (ex. vulnerable=http://localhost:8000)")
    ap.add_argument("--out", default=os.getenv("REPORT_DIR", "/reports" if Path("/reports").exists() else "reports"))
    args = ap.parse_args()

    specs = args.targets or os.getenv("TARGETS", "vulnerable=http://localhost:8000,secure=http://localhost:8001").split(",")
    targets = dict(s.split("=", 1) for s in specs)

    all_results = {name: run_target(name, url) for name, url in targets.items()}
    write_reports(all_results, Path(args.out))

    print(f"\n{BOLD}=== Sumar ==={RESET}")
    ok = True
    for name, res in all_results.items():
        counts = {s: sum(r["status"] == s for r in res) for s in ("VULNERABLE", "BLOCKED", "ERROR")}
        expected = "VULNERABLE" if "vuln" in name else "BLOCKED" if "secure" in name else None
        good = expected is None or counts[expected] == len(res)
        ok &= good
        mark = f"{GREEN}OK{RESET}" if good else f"{RED}NEAȘTEPTAT{RESET}"
        print(f" {name:<12} vulnerabil: {counts['VULNERABLE']:>2}  blocat: {counts['BLOCKED']:>2}  erori: {counts['ERROR']}  -> {mark}")
    print(f"\nRapoarte scrise în {Path(args.out).resolve()}/results.md și results.json")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
