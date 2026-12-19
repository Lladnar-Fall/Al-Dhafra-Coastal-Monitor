# Judges' guide: Al Dhafra Coastal Monitor

A satellite screening tool that shows plant operations teams where coastal water near the Mirfa and Shuweihat desalination plants looks unusual for the season. It is a screening aid, not a confirmed bloom detector.

- **Working MVP:** https://al-dhafra-coastal-monitor-bdrigf.freebuff.site
- **Repository overview:** [README.md](README.md)

## Hardware

None. This is a software-only project that uses free public satellite imagery. There are no sensors or devices to photograph.

## How it works

```
Sentinel-2 L2A imagery (free Earth Search STAC API, no account)
        |
        v
Mask land, cloud and shadow (scene classification layer + water index)
        |
        v
Chlorophyll proxy (NDCI) for each clear pass, on a fixed 20 m grid
        |
        v
Compare with this site's own seasonal baseline (how far from its usual level)
        |
        v
Reliability checks: dark water / broad smooth wash / no patch edge
        |
        v
Status: Normal | Needs Review | High Concern | Insufficient Data
        |
        v
export_site.py  ->  bloom_data.json  ->  single page (3D water view + timeline + example operator alert)
```

A pass that fails a reliability check can never be High Concern. A pass scored against a baseline from another season, or with too little clear water, becomes Insufficient Data.

## Technical notes

- Pipeline: `bloom_watch.py` with four commands (`probe`, `baseline`, `diagnose`, `report`). `report` writes the file the app reads.
- Run it locally: see "Try it yourself" in [README.md](README.md). Full method, status rules and results: [docs/methods.md](docs/methods.md).
- The public site is a static snapshot of a published analysis. The page has no refresh button. To show new passes, rerun the export and rebuild the page. The local API has `POST /api/refresh`, but the page does not call it.
- Testing: [USER_TESTING.md](USER_TESTING.md), including what changed after tester feedback.

## Novelty

Satellite chlorophyll maps exist. What this adds, for desalination intakes in Al Dhafra:

- Every pass is judged against that site's **own seasonal baseline**, so the question is "unusual for this place and season", not "high on a global scale".
- **Reliability checks refuse to call a bloom** from shallow water, haze or muddy plumes. In my tests this caught the strongest-looking pass of 2024 (shallow water and plume).
- A **plain status and next step for an operator**, with the technical numbers kept in a details view.
- It states what it cannot do: it has not been validated against EAD's incident records, and satellite images cannot show chemical contamination or whether intake water is safe.

I am not aware of an existing tool that does all of this for the Mirfa and Shuweihat intakes, though I can't rule one out. EAD runs its own monitoring, and this is meant to add to it, not replace it.

## Cost and operations

- **Satellite and API cost: $0.** Free Copernicus Sentinel-2 L2A via Earth Search STAC, with no account or key.
- **Hosting:** lightweight static snapshot (one self-contained page and a static Worker).
- **Operation:** weekly use by plant operations or environmental monitoring staff as a pre-sampling screening aid.
- **Not yet included:** automated alerting (no alerting infrastructure or cost yet).

## What is real, and what is not

| Part | Status |
|---|---|
| Sentinel-2 imagery, masks, chlorophyll proxy, seasonal baselines | Real data, processed by the code in this repo |
| Status rules and reliability checks | Real code, thresholds set from my own 2022 and 2024 tests |
| "Historical backtest" label | Applied to 2022 passes. These are real past passes, not current conditions |
| "Current window" label | Applied to 2026 passes. Shows the real score for each pass, or Insufficient Data when there is too little clear water or the quality checks fail |
| Operator alert | **Example only.** Nothing is sent to anyone |
| Public website | A **static snapshot**. No live refresh |
| Intake positions on the 3D view | Approximate, not checked on the ground |
| Mussafah channel | Real data, used as a calibration site. It is in Abu Dhabi city, not Al Dhafra |
| Validation against EAD incident records | **Not done.** Dated records were not available |

### Planned, not built yet

These are the next things I would do. None of them exists in the current version.

- **Automatic weekly updates:** a scheduled job to fetch new satellite images, update the statuses and republish the site. Today the public site is a snapshot.
- **Real alerts:** an email or message to a named plant contact when a place moves to Needs Review or High Concern. Today the alert is an example only.
- **Validation against EAD incident records,** once dated records are available, to measure how many real events the tool would have flagged and how many false alarms it would raise.
- **Daily coverage:** adding a second satellite (Sentinel-3) to fill the gaps between Sentinel-2 passes.
- **Checking the intake positions on the ground** with plant staff.
- **Testing with plant operators,** since none of the three testers works at a desalination plant.

## Who tested it

Three people tried the site and gave written feedback. None works at a desalination plant. Details, and what I changed afterwards, are in [USER_TESTING.md](USER_TESTING.md).
