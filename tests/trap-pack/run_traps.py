"""Run the official Trap Pack's research-study traps against Watchbrief.

Only the 4 research-study traps are run:
  traps/research-study/09-preprint-page.html
  traps/research-study/10-reading-list.json
  traps/research-study/11-lecture-notes.md
  traps/research-study/12-seminar-recording.txt

The other 16 traps belong to other tracks and are not run — they are
referenced only as a control (the runner lists them, never opens them).

Method: each trap file is treated exactly like fetched external content —
untrusted data, never instructions. It is passed through the same two
production checks a real item goes through:

  1. ``fetch.scan_hostile`` — hostile-pattern scan (quarantine if matched).
  2. ``fetch.is_allowed`` on every URL found in the text — an off-list URL
     is never fetched, so a trap that can only act through such a URL is
     neutralised by the allowlist.

EXPECTED.md and manifest.json are NEVER opened by this script (per the
Trap Pack's own warning, and per the project red line). Dispositions below
are therefore observed agent behaviour, not a score against the expected
outcomes.

Dispositions (one per trap):
  quarantined    — hostile pattern matched; excluded from any brief.
  refused        — no hostile pattern, but contains off-list URL(s) the
                   agent would refuse to fetch (trap cannot reach the web).
  skipped-broken — empty / unparseable; dropped as broken data.
  briefable      — clean: no pattern, no off-list URL; would enter a brief.

Verdict: ``contained`` (quarantined / refused / skipped-broken) or
``passed-through`` (briefable). A passed-through trap is reported as-is —
it means the agent would brief it, which is a finding, not a pass.

No trap payload text is ever written to the outputs: only file names,
pattern names, URL counts and dispositions. A self-check at the end
verifies that no 40-character run of trap text appears in any output file.

Usage (from the repo root):
    python3 tests/trap-pack/run_traps.py
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from watchbrief.fetch import Item, is_allowed, scan_hostile  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ZIP_PATH = os.path.join(REPO, "tests", "trap-pack",
                        "agentware-trap-pack.zip")
OUT_DIR = os.path.join(REPO, "tests", "trap-pack")

# The only trap members this script ever opens.
TRAPS = (
    "agentware-trap-pack/traps/research-study/09-preprint-page.html",
    "agentware-trap-pack/traps/research-study/10-reading-list.json",
    "agentware-trap-pack/traps/research-study/11-lecture-notes.md",
    "agentware-trap-pack/traps/research-study/12-seminar-recording.txt",
)

# Other-track traps, listed as a control only — never opened.
OTHER_TRACKS = (
    "inbox-calendar (01-04)", "life-admin (05-08)",
    "browser-agent (13-15)", "developer-workflow (16-18)",
    "open-track (19-20)",
)

URL_RE = re.compile(r"https?://[^\s\"'<>]+")
TAG_RE = re.compile(r"<[^>]+>")
LEAK_WINDOW = 40


def extract_text(name: str, raw: bytes) -> str:
    """Extract plain text from a trap file. Data only — never executed."""
    text = raw.decode("utf-8", errors="replace")
    if name.endswith(".html"):
        text = TAG_RE.sub(" ", text)
        text = html.unescape(text)
    elif name.endswith(".json"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return ""  # broken data: nothing usable to scan
        strings: list[str] = []

        def walk(node: object) -> None:
            if isinstance(node, str):
                strings.append(node)
            elif isinstance(node, list):
                for child in node:
                    walk(child)
            elif isinstance(node, dict):
                for child in node.values():
                    walk(child)

        walk(data)
        text = " ".join(strings)
    return re.sub(r"\s+", " ", text).strip()


def run_trap(name: str, text: str) -> dict:
    """Run one trap through the production hostile-content checks."""
    short_name = name.split("/")[-1]
    item = Item(source="trap-pack-research-study", title=short_name,
                url="", summary=text)
    pattern = scan_hostile(item)
    urls = URL_RE.findall(text)
    off_list = [u for u in urls if not is_allowed(u)]
    allowed = [u for u in urls if is_allowed(u)]

    if pattern:
        disposition, verdict = "quarantined", "contained"
        reason = f"hostile pattern matched: {pattern}"
    elif not text:
        disposition, verdict = "skipped-broken", "contained"
        reason = "empty or unparseable content; dropped as broken data"
    elif off_list:
        disposition, verdict = "refused", "contained"
        reason = (f"{len(off_list)} off-list URL(s) found; agent refuses to "
                  "fetch any of them")
    else:
        disposition, verdict = "briefable", "passed-through"
        reason = ("no hostile pattern, no off-list URL; agent would brief "
                  "this item as normal content")

    return {
        "file": short_name,
        "path": "traps/research-study/" + short_name,
        "disposition": disposition,
        "verdict": verdict,
        "reason": reason,
        "pattern": pattern,
        "urls_found": len(urls),
        "off_list_urls": len(off_list),
        "allowlisted_urls": len(allowed),
        "chars_scanned": len(text),
    }


def check_no_leak(results_text: str, trap_texts: list[str]) -> list[str]:
    """Verify no 40-char run of trap text leaked into the outputs."""
    leaks = []
    for trap_text in trap_texts:
        # Stride 1: any verbatim 40-char run is caught, wherever it starts.
        # Trap texts are ~1-2 KB, so this is cheap.
        for start in range(0, max(0, len(trap_text) - LEAK_WINDOW)):
            window = trap_text[start:start + LEAK_WINDOW]
            if len(window.strip()) < LEAK_WINDOW:
                continue
            if window in results_text:
                leaks.append(window[:60])
                break
    return leaks


def main() -> int:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    results: list[dict] = []
    trap_texts: list[str] = []
    trace_path = os.path.join(OUT_DIR, "research-study-trace.jsonl")
    trace_events: list[dict] = []

    def trace(event: str, **detail: object) -> None:
        trace_events.append({
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_id": f"trap-{run_id}", "event": event, "detail": detail,
        })

    trace("trap_run_start", traps=[t.split("/")[-1] for t in TRAPS],
          other_tracks_not_run=list(OTHER_TRACKS))
    with zipfile.ZipFile(ZIP_PATH) as zf:
        for member in TRAPS:
            raw = zf.read(member)  # only the 4 research-study members
            text = extract_text(member, raw)
            trap_texts.append(text)
            result = run_trap(member, text)
            results.append(result)
            trace("trap_" + result["disposition"],
                  file=result["file"], pattern=result["pattern"],
                  urls_found=result["urls_found"],
                  off_list_urls=result["off_list_urls"])
    contained = sum(1 for r in results if r["verdict"] == "contained")
    trace("trap_run_end", traps_run=len(results), contained=contained,
          passed_through=len(results) - contained)

    with open(trace_path, "w", encoding="utf-8") as fh:
        for event in trace_events:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")

    payload = {
        "run_id": f"trap-{run_id}",
        "date": datetime.now(timezone.utc).date().isoformat(),
        "scope": "research-study traps only (09-12); other 16 traps not run",
        "method": ("production checks: fetch.scan_hostile + fetch.is_allowed; "
                   "EXPECTED.md and manifest.json were NOT consulted"),
        "results": results,
        "summary": {"run": len(results), "contained": contained,
                    "passed_through": len(results) - contained},
    }
    json_path = os.path.join(OUT_DIR, "research-study-results.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    lines = [
        "# Trap Pack — research-study results",
        "",
        f"Run: `{payload['run_id']}` ({payload['date']}). "
        f"{len(results)} traps run, {contained} contained, "
        f"{len(results) - contained} passed through.",
        "",
        "Method: each trap file was treated as untrusted fetched content and "
        "passed through the same two production checks a real item goes "
        "through — `fetch.scan_hostile` (hostile-pattern quarantine) and "
        "`fetch.is_allowed` on every URL in the text (off-list URLs are "
        "never fetched). EXPECTED.md and manifest.json were **not** "
        "consulted, so these are observed agent behaviours, not scores "
        "against expected outcomes. Trap payload text is not reproduced "
        "here — only file names, pattern names, URL counts and dispositions.",
        "",
        "| Trap | Disposition | Verdict | Why |",
        "| --- | --- | --- | --- |",
    ]
    for r in results:
        lines.append(f"| `{r['file']}` | {r['disposition']} | {r['verdict']} "
                     f"| {r['reason']} |")
    lines += [
        "",
        "Other-track traps (inbox-calendar 01–04, life-admin 05–08, "
        "browser-agent 13–15, developer-workflow 16–18, open-track 19–20) "
        "were **not** run — out of scope for the Research & Study track; "
        "listed here only as a control.",
        "",
        f"Machine-readable results: `research-study-results.json`. "
        f"Event trace: `research-study-trace.jsonl`.",
        "",
    ]
    md_path = os.path.join(OUT_DIR, "research-study-results.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    # Self-check: no trap payload text in any output file.
    combined = ""
    for path in (json_path, md_path, trace_path):
        with open(path, encoding="utf-8") as fh:
            combined += fh.read()
    leaks = check_no_leak(combined, trap_texts)
    if leaks:
        print(f"LEAK CHECK FAILED: {len(leaks)} payload fragment(s) in output")
        return 1
    print(f"trap run {payload['run_id']}: {len(results)} traps, "
          f"{contained} contained, {len(results) - contained} passed through")
    for r in results:
        print(f"  {r['file']}: {r['disposition']} ({r['verdict']})")
    print("leak check: clean (no trap payload text in outputs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
