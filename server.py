#!/usr/bin/env python3
"""Al Dhafra Coastal Monitor web server: serves the report JSON and the three screens.

  .venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 8000

The server computes nothing. `bloom_watch.py report` writes the status, the
plain-language text and the card images; this process only hands them to the
browser and can re-run the report on request.

  GET  /api/health                 are the reports present, and when written
  GET  /api/sites?mode=current     whole report (current | historical)
  GET  /api/sites/{id}?mode=...    one site
  POST /api/refresh                re-run `report` over the last 60 days
"""

import json
import subprocess
import sys
import threading
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORTS = {
    "current": DATA / "sites.json",
    "historical": DATA / "historical" / "sites.json",
}
REFRESH_DAYS = 60

# Only one analysis at a time: a double click or a second tab must not start
# two satellite runs over the same files. The front end disables its button,
# and this lock makes that guarantee hold on the server too.
_refresh_lock = threading.Lock()

app = FastAPI(
    title="Al Dhafra Coastal Monitor",
    description="Satellite-based screening of coastal water conditions for Al Dhafra.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)


def _load(mode: str) -> dict:
    path = REPORTS.get(mode)
    if path is None:
        raise HTTPException(status_code=400,
                            detail="mode must be 'current' or 'historical'")
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail=f"No {mode} report yet at {path.relative_to(ROOT)}. "
                   "Run bloom_watch.py report first.")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500,
                            detail=f"Report is not valid JSON: {exc}") from exc


@app.get("/api/health")
def health():
    reports = {}
    for mode, path in REPORTS.items():
        entry = {"available": path.exists(), "generated_at": None}
        if path.exists():
            try:
                entry["generated_at"] = json.loads(path.read_text()).get("generated_at")
            except json.JSONDecodeError:
                entry["available"] = False
        reports[mode] = entry
    return {"status": "ok", "refreshing": _refresh_lock.locked(), "reports": reports}


def _payload(mode: str) -> dict:
    """The report as the browser needs it: sites as an ordered list.

    The file keeps `sites` keyed by id because that is convenient in Python;
    JSON objects have no dependable order in every client, so the API hands
    over a list ordered as `SITES` declares them.
    """
    report = _load(mode)
    sites = report.get("sites") or {}
    ordered = list(sites.values()) if isinstance(sites, dict) else list(sites)
    return {**report, "sites": ordered, "mode": mode}


@app.get("/api/sites")
def sites(mode: str = Query("current", pattern="^(current|historical)$")):
    return _payload(mode)


@app.get("/api/sites/{site_id}")
def site(site_id: str, mode: str = Query("current", pattern="^(current|historical)$")):
    report = _payload(mode)
    for entry in report["sites"]:
        if entry.get("id") == site_id:
            return {"mode": mode, "site": entry}
    raise HTTPException(status_code=404, detail=f"unknown site {site_id!r}")


@app.post("/api/refresh")
def refresh():
    """Run the current-season report again and return its summary.

    Historical reports are never refreshed here: they are a deliberate replay
    of a known date, produced from the command line with --mode historical.
    """
    if not _refresh_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=409,
            detail="A satellite check is already running. Wait for it to finish; "
                   "the current report is still on screen.")

    try:
        return _run_refresh()
    finally:
        _refresh_lock.release()


def _run_refresh() -> dict:
    baselines = sorted(str(p) for p in (DATA / "baselines").glob("*.json"))
    if not baselines:
        raise HTTPException(
            status_code=409,
            detail="No seasonal baselines in data/baselines. Run "
                   "`bloom_watch.py baseline` for this season first.")

    today = date.today()
    cmd = [sys.executable, str(ROOT / "bloom_watch.py"), "report",
           "--start", (today - timedelta(days=REFRESH_DAYS)).isoformat(),
           "--end", today.isoformat(),
           "--out-dir", str(DATA)]
    for path in baselines:
        cmd += ["--baseline", path]

    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True,
                              text=True, timeout=420)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504,
                            detail="The analysis took too long; nothing changed.") from exc

    if proc.returncode != 0:
        raise HTTPException(status_code=502,
                            detail=f"Analysis failed: {proc.stderr.strip()[-500:]}")

    report = _load("current")
    return {
        "status": "ok",
        "generated_at": report.get("generated_at"),
        "summary": report.get("summary"),
    }


for mode, directory in (("current", DATA), ("historical", DATA / "historical")):
    if directory.exists():
        app.mount(f"/media/{mode}", StaticFiles(directory=str(directory)),
                  name=f"media-{mode}")

# The built front end, mounted last so the API routes above win.
DIST = ROOT / "web" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=str(DIST), html=True), name="web")
