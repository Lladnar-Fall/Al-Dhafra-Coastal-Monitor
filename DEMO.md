# Al Dhafra Coastal Monitor — demonstration runbook

Two different things can be shown, and they must not be confused:

| | Local application | Published snapshot |
|---|---|---|
| What it is | FastAPI server + built screens on this machine | Static Worker at `al-dhafra-coastal-monitor-bdrigf.freebuff.site` |
| Refresh button | Works (`POST /api/refresh`) | Not shown; a "Snapshot · published analysis of <date, time>" line instead |
| Data | `data/sites.json` and `data/historical/sites.json` on disk | The same reports, embedded at build time |
| When to use it | Live demo, judges asking to "check now" | Sending a link, or showing the UI without a laptop |

Never describe the published snapshot as live, and never say the button on it
will update anything.

## Start the local application

```bash
# dependencies (skip if .venv and web/node_modules already exist)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd web && npm ci && npm run build && cd ..

# run
.venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 3000
```

Open `http://localhost:3000`. The server computes nothing: it serves the report
JSON, the card images and the built screens, and can re-run `report` on request.

## Morning-of checklist (about 15 minutes)

1. **Confirm the reports exist and are dated today or yesterday.**
   ```bash
   curl -s http://127.0.0.1:3000/api/health
   ```
   Expect `"status":"ok"` and two reports with a `generated_at` timestamp.
2. **Confirm the observation date is recent.** In the app's status bar, the
   current mode must say "Latest clear satellite image <date> (today/n days ago)".
   If it says 21+ days, every area will correctly read Insufficient Data — decide
   now whether to demo in Historical mode instead.
3. **Press "Check for new satellite observations" once, before anyone watches.**
   It takes 20–60 seconds and rewrites `data/sites.json` and the card images.
   A success notice means the whole path works; a failure notice is better found now.
4. **Back up the working data** (see below).
5. **Open all three pages in both modes** yourself: Overview, Map, Alerts, then
   Historical demo. Confirm the map shows three pins and the list below it.
6. **Have the historical replay ready** in a second tab, so a failed refresh is a
   two-second switch, not a repair.

## API checks

```bash
# health: reports present, timestamp, whether a check is running
curl -s http://127.0.0.1:3000/api/health

# the data the screens read
curl -s "http://127.0.0.1:3000/api/sites?mode=current" | head -c 400
curl -s "http://127.0.0.1:3000/api/sites?mode=historical" | head -c 400

# run the analysis now (same as the button); expected 200 in 20-60 s
curl -s -X POST http://127.0.0.1:3000/api/refresh
```

Expected refresh response: `{"status":"ok","generated_at":"…","summary":{…}}`.
A 409 means a check is already running (wait, do not retry); a 502 means the
analysis failed and **the previous report is still on screen**; a 504 means it
exceeded the 420 s limit and nothing changed.

## Preserve a copy of the data directory

The reports are expensive to rebuild (imagery download), so copy them before a
demo and before any refresh:

```bash
cp -a data "data_backup_$(date +%Y%m%d_%H%M)"
```

That keeps `sites.json`, the historical report, the card images and the seasonal
baselines together. To restore, stop the server, replace `data` with the backup
and start it again. Never edit a report by hand: the status is decided once, by
`classify`, and a hand-edited JSON breaks that contract.

## Fallback procedure if current retrieval fails

Failure looks like one of: the refresh notice says "Check failed", the app shows
"Report unavailable", or the observation date is older than 21 days.

1. **Do not relabel old data as current, and do not hand-edit JSON.**
2. Switch to **Historical demo**. It is a real 2022 observation, pre-generated,
   labelled "Historical demonstration" and "not current conditions". Say exactly
   that: *"This is a replay of a real 2022 scene to show how the screening works;
   it is not today's conditions."*
3. If asked why current data is missing, use the app's own explanation: there is
   no recent clear Sentinel-2 pass, and Insufficient Data is not the same as normal.
4. Optional, if there is time and connectivity: retry `POST /api/refresh` once.
   A second attempt after a 502 is reasonable; a retry loop is not.
5. If the server itself is down, restart it with the command above; the files on
   disk are unchanged, so the screens come back with the last report.

## What not to do

- Do not present the published snapshot as live, or promise it updates.
- Do not describe a status as a confirmed bloom, toxicity, or a safety result.
- Do not quote accuracy, sensitivity or false-alarm figures — none have been
  measured against EAD incident records.
- Do not deploy anything during the demo.
