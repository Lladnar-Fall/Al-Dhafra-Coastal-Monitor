# Al Dhafra Coastal Monitor

A satellite screening tool that shows plant operations teams where coastal water near the Mirfa and Shuweihat desalination plants looks unusual for the season, so they know where a closer look is worth it.

It is a screening aid. It is **not** a bloom detector, it does not confirm a cause, and it does not replace existing water-quality monitoring.

**Live demo:** https://al-dhafra-coastal-monitor-bdrigf.freebuff.site
The public copy is a snapshot of a published analysis. The "check for new observations" button only works when you run the app locally.

## The problem

Harmful algal blooms can foul desalination intakes. The Environment Agency Abu Dhabi has recorded 268 bloom incidents in the emirate since 2002 (EAD Annual Report 2022; EAD, *Harmful Algal Blooms in Abu Dhabi Emirate*, 2020). Early warning mostly depends on someone noticing and reporting discoloured water, and the plants at Mirfa and Shuweihat have about 1.15 million m³/day of desalination capacity behind them.

## What it does

- Pulls free Sentinel-2 imagery (Earth Search STAC API, no account or key) for Mirfa, Shuweihat and the Mussafah channel.
- Masks land, cloud and shadow, calculates a chlorophyll proxy (NDCI) for each clear pass, and compares it with that site's own seasonal baseline.
- Gives each site one of four statuses: **Normal**, **Needs Review**, **High Concern** or **Insufficient Data**, with the observation date, a short explanation and a recommended action.
- Never reports High Concern when a reliability check fails (very dark water, a haze-like wash over the basin, or no clear patch edge).
- Has a **Current** view and a **Historical demo** view. The historical view replays a real 2022 pass and is labelled as not current conditions.

## What we found

- **Mirfa and Shuweihat:** no credible bloom signal in July to September of 2022 or 2024. The best-looking pass (Shuweihat, 29 July 2024) turned out to be shallow water and a turbid plume, not algae.
- **Mussafah South Channel** (Abu Dhabi city, used as a calibration site): a persistent elevated signal. The tool still reads it as Needs Review, because it will not confirm a bloom from one scene.
- **Sentinel-2 passes about once a week** (13 to 14 clear passes in 92 days), so it cannot give daily coverage on its own.

## Limits

- The chlorophyll proxy has not been calibrated against measured chlorophyll.
- The status thresholds and reliability checks are heuristics set from two coastal areas, not from confirmed events.
- **Not validated against individual EAD incident records.** No detection rate or false-alarm rate has been measured. EAD's incident dataset needs an account, and the published reports give counts, not dates and places.
- The map boxes span the plants and reach offshore, but the intake positions have not been checked on the ground.

## Run it locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
.venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 8000
```

Then open http://localhost:8000. On Windows, use `.venv\Scripts\pip` and `.venv\Scripts\python`. The `data/` folder holds the reports the app reads.

## Testing

*Add after the Milestone 3 tests: who tried it, how they relate to the problem, and what they said.*
The test script is in [USER_TESTING.md](USER_TESTING.md).

## More detail

- [docs/methods.md](docs/methods.md): how the pipeline works, status rules, reliability checks, and the 2022 and 2024 results.
- [DEMO.md](DEMO.md): the demonstration runbook.

Data: Sentinel-2 L2A (Copernicus), served by Earth Search.
