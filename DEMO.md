# Al Dhafra Coastal Monitor — demonstration runbook

The public site and a local copy show the same thing: one self-contained page,
`index.html`, with its data embedded. The page makes no API calls and has no
refresh button. New satellite passes only appear after a rerun of the export and
a rebuild of the page.

| | Local copy | Published snapshot |
|---|---|---|
| What it is | Root `index.html` served on this machine | Static Worker at `al-dhafra-coastal-monitor-bdrigf.freebuff.site` |
| Refresh button | None. The page does not call an API. | None. |
| Data | Embedded in `index.html`, built from `bloom_data.json` | The same embedded data |
| When to use it | Showing the page offline | Sending a link |

Never describe the snapshot as live, and never say a button on it will update
anything.

## Run the page locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m http.server 8000
```

Open `http://localhost:8000`. There is no `web/` folder and no npm build. The old
React front end is archived in `v1-dashboard/` and is not used. Do not run
`cd web && npm run build`; that folder does not exist.

To show new passes, run `bloom_watch.py report` or `export_site.py`, then rebuild
the page with `python3 build_page.py`. For a public copy, run
`node deploy/build.mjs`.

## Run the report API only

```bash
.venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000/api/health`. The API answers `/api/health`,
`/api/sites`, `/api/sites/{id}` and `POST /api/refresh`. It does not serve a
page, because there is no `web/` folder.

## Morning-of checklist (about 5 minutes)

1. Open the live site (or `http://localhost:8000`) and confirm the single page loads.
2. Check the pass labels: 2022 passes say "Historical backtest"; 2026 passes say
   "Current window".
3. Look at the example operator alert. Say clearly that it is an example and
   nothing is sent.
4. If asked about newer images: the page is a snapshot and has no refresh button.
   New passes need a rerun of `report` or `export_site.py`, then
   `python3 build_page.py` and a redeploy.
5. For a historical replay, select a 2022 pass on the timeline and say it is a
   real past pass, not current conditions.

## API checks

```bash
# health: reports present, timestamp, whether a check is running
curl -s http://127.0.0.1:8000/api/health

# the data the API returns
curl -s "http://127.0.0.1:8000/api/sites?mode=current" | head -c 400
curl -s "http://127.0.0.1:8000/api/sites?mode=historical" | head -c 400

# run the analysis now (API only; the page has no button for this)
curl -s -X POST http://127.0.0.1:8000/api/refresh
```

Expected refresh response: `{"status":"ok","generated_at":"…","summary":{…}}`.
A 409 means a check is already running (wait, do not retry) or no seasonal
baselines exist; a 502 means the analysis failed and the previous report is
still on disk; a 504 means it exceeded the 420 s limit and nothing changed. A
refresh changes the report files, not the page: rerun `export_site.py` and
`python3 build_page.py` to show the new data.

## Preserve a copy of the data directory

The reports are expensive to rebuild (imagery download), so copy them before a
demo and before any rerun or rebuild:

```bash
cp -a data "data_backup_$(date +%Y%m%d_%H%M)"
```

That keeps `sites.json`, the historical report, the card images and the seasonal
baselines together. To restore, stop any server, replace `data` with the backup
and rebuild the page. Never edit a report by hand: the status is decided once,
by `classify`, and a hand-edited JSON breaks that contract.

## Fallback procedure if current data looks wrong

Signs: the current window shows Insufficient Data, or the newest pass date is
older than 21 days.

1. **Do not relabel old data as current, and do not hand-edit JSON.**
2. Select a 2022 pass on the timeline. It is labelled "Historical backtest". Say
   exactly that: *"This is a replay of a real 2022 scene to show how the
   screening works; it is not today's conditions."*
3. If asked why current data is missing, use the page's own explanation: there is
   no recent clear Sentinel-2 pass, and Insufficient Data is not the same as normal.
4. Optional, if there is time and connectivity: rerun the analysis with
   `curl -s -X POST http://127.0.0.1:8000/api/refresh`, then
   `python3 build_page.py`. The page does not update by itself. A retry loop is
   not useful.
5. If the local page server is down, start it again with the command above; the
   files on disk are unchanged.

## What not to do

- Do not present the published snapshot as live, or promise it updates.
- Do not describe a status as a confirmed bloom, toxicity, or a safety result.
- Do not quote accuracy, sensitivity or false-alarm figures — none have been
  measured against EAD incident records.
- Do not deploy anything during the demo.
