# Methods and results

Technical detail behind Al Dhafra Coastal Monitor. For an overview, see the [README](../README.md).

## Pipeline

One file, `bloom_watch.py`, with four commands: `probe`, `baseline`, `diagnose` and `report`. Imagery is Sentinel-2 L2A from the free Earth Search STAC API (no account or key).

1. Search Sentinel-2 L2A over each area. Cloud cover is limited to 25% for `probe` and 20% for `baseline` and `diagnose` (`--max-cloud`), clearest first.
2. Group results by acquisition date, since one date can be several tile items.
3. Reproject every tile touching the area onto one fixed UTM 39N grid at `--res` metres (default 20), so no clear pass is lost to a tile boundary. Mussafah sits just outside zone 39, and the resulting scale error there is about 0.2%, far below one pixel.
4. Calculate `NDCI = (B05 - B04) / (B05 + B04)`, a chlorophyll-a proxy for coastal water. The water mask is `NDWI = (B03 - B08) / (B03 + B08) > 0`. Clouds and shadows come from the scene classification layer (SCL).

`baseline` stacks every pass and takes the per-pixel median. It reports `noise_floor_std`, the spread of per-pass mean NDCI, and each pass's distance from the season's mean in those units (`passes[].sigma`). That spread is the threshold a pass has to clear to count as unusual.

Pixels seen in fewer than `--min-obs` passes (default 2) are dropped from the median. This only masks the composite. Per-pass means, `seasonal_mean` and `noise_floor_std` are computed over the full water mask and do not change with it. At Mussafah, `--min-obs 8` keeps 94% of the water mask and moves the composite median from 0.0598 to 0.0596.

**σ convention.** Every σ figure is an anomaly against that site's own seasonal mean: `(pass mean - seasonal mean) / noise_floor_std`. The alternative, `pass mean / std`, treats zero as the baseline. It makes little difference at the plants (1.5σ reads 1.7σ at Mirfa) but a large one at Mussafah (2.1σ reads 3.8σ). All figures here use the first convention. `p95` is the 95th percentile of NDCI across the water mask.

## Running the pipeline

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# one clear pass per area: true colour + NDCI
.venv/bin/python bloom_watch.py probe --start 2024-07-01 --end 2024-10-01

# seasonal baseline and noise floor (keep the JSON: it holds the per-pass means)
.venv/bin/python bloom_watch.py baseline --start 2024-07-01 --end 2024-10-01 \
    --max-scenes 15 > b2024.json

# separate elevated pixels into low and high turbidity
.venv/bin/python bloom_watch.py diagnose --start 2022-07-15 --end 2022-07-15
```

Choose your own area with `--aoi "name:W,S,E,N"` (repeatable). Defaults:

| Area | Bounding box (W, S, E, N) |
|---|---|
| `mirfa` | 53.390, 24.090, 53.575, 24.210 |
| `shuweihat` | 52.505, 24.095, 52.640, 24.215 |

Mirfa IWPP is at 24.121, 53.447 (a second recorded point: 24.145, 53.526). Shuweihat S1/S2 are at 24.165, 52.568 and 24.157, 52.569. The boxes span those points and reach offshore towards the intakes, but the intake positions have not been checked on the ground.

**Mussafah channel (calibration site).** It is not a default area. The box `54.450,24.300,54.516,24.320` is hand-drawn over the dredged channel in the Mussafah industrial area, placed from high-resolution imagery. It is not an official EAD boundary. Published description of the channel: nearly 6 km long, about 0.5 km wide, one end open and one closed, with about 400,000 m³/day of treated sewage through five outfalls (Rajan et al. 2020, *Aquat. Ecosyst. Health Manage.* 23:175–186). EAD's station there is Stn-2, with the outfall point source Stn-104 (EAD Marine Water Quality Annual Report 2022, Fig. 2). The box includes land and quay edges, so it is wider than the water.

```bash
.venv/bin/python bloom_watch.py baseline \
    --aoi "mussafah:54.450,24.300,54.516,24.320" \
    --start 2022-07-01 --end 2022-10-01 --max-scenes 15 > msc2022.json
```

## `report`: the file the app reads

`report` runs the pipeline for the monitored sites, writes `data/sites.json` and one card image per site, and decides each site's status. The single page only displays the result.

```bash
# current conditions: newest clear pass, assessed only if recent
.venv/bin/python bloom_watch.py report --start 2026-10-15 --end 2026-12-05 \
    --baseline data/baselines/mirfa.json \
    --baseline data/baselines/shuweihat.json \
    --baseline data/baselines/mussafah.json

# historical replay: a real 2022 pass, labelled as a demonstration
.venv/bin/python bloom_watch.py report --start 2022-07-01 --end 2022-10-01 \
    --baseline b2022.json --baseline msc2022.json --mode historical \
    --as-of 2022-09-18 --out-dir data/historical
```

Seasonal baselines live in `data/baselines/`. Rebuild them when the season changes, otherwise current passes read Insufficient Data rather than being compared with the wrong months.

| `data_mode` | Meaning |
|---|---|
| `current` | Newer than `--max-age-days` (21). Can be read as current conditions. |
| `historical` | Older than that, or forced with `--mode historical`. The app shows the observation date and a "not current conditions" note. |
| `unavailable` | No clear pass in the window, so there is no observation. |

**Status rules**, applied in this order by `classify`:

1. Fewer than 5,000 water pixels: **Insufficient Data**.
2. A current report whose newest clear pass is over 21 days old: **Insufficient Data**.
3. No baseline covering the pass's month: **Insufficient Data**.
4. At least 1σ, but any reliability flag fired: **Needs Review**.
5. At least 2σ and reliable: **High Concern**.
6. At least 1σ: **Needs Review**.
7. Otherwise: **Normal**.

Rules 3 and 4 are the guardrails. A pass is never scored against a baseline from another season, and a signal the reliability checks question never becomes High Concern. At Mussafah the enclosed-water flags fire on every strong pass, so its 2.1σ event reads Needs Review. The tool declines to confirm a bloom from one scene.

## Reliability checks (`diagnose`)

`diagnose` adds NDTI `(red - green) / (red + green)` and NDVI, and splits high-NDCI pixels by turbidity:

| Class | Meaning |
|---|---|
| 0 | Water below the elevated-NDCI threshold |
| 1, low turbidity | Elevated NDCI and the water is not bright. Consistent with pigment, but only that. |
| 2, high turbidity | Elevated NDCI because the water is bright (sediment, shallow bottom or plume) |

Neither class is called algae. NDCI cannot tell a bloom from a bright plume on its own, so class 1 is a candidate, not a detection.

Three reliability flags sit on top, because a large NDCI is easy to produce by accident:

| Flag | Condition | Meaning |
|---|---|---|
| `dark_water` | Median red reflectance of elevated pixels below 0.03 | The index divides two tiny numbers, so noise dominates. |
| `broad_field` | Elevated pixels above 25% of the water | One smooth wash over the basin, often haze or a plume. |
| `smooth_field` | Elevated-pixel gradient / water gradient at most 1.2 | No edge to the patch, so it cannot be told apart from a haze artefact. |

In the JSON these appear under `reliability`, with `reliable: false` and the reasons listed. A pass that fires any flag is not presented as a bloom. The thresholds can be changed with `--dark-red`, `--broad-share` and `--grad-ratio-min`.

**Caveat for enclosed water.** The flags were tuned on open coastal water, where a real bloom is a patch with an edge. In a confined, enriched channel a persistent bloom is basin-wide and smooth, so `broad_field` and `smooth_field` can fire on a genuine event. At Mussafah they fire on every strong pass. Read the flags as "do not call this from a single scene", not "this is not a bloom". Confirmation would need persistence across passes plus EAD's in-situ records.

## Results

### Mirfa and Shuweihat, July to September 2024

| Metric | Mirfa | Shuweihat |
|---|---|---|
| Clear passes | 13 | 14 |
| Composite median NDCI | -0.002 | 0.010 |
| p95 | 0.063 | 0.067 |
| Noise floor (std) | 0.035 | 0.048 |
| Seasonal mean (per pass) | -0.007 | +0.005 |
| Best single pass | 2024-08-08, +0.039 (1.3σ) | 2024-07-29, +0.095 (1.9σ) |

- 13 to 14 clear passes in 92 days is about one every 6.5 to 7 days. Sentinel-2 cannot give daily coverage. Sentinel-3 OLCI (daily, about 300 m) would be needed for monitoring, with Sentinel-2 to confirm.
- Shuweihat is the noisier site.
- Composite medians near zero mean there is no chronic bloom signal.
- The strongest pass of the season (Shuweihat, 2024-07-29) turned out to be shallow water and a turbid coastal plume, not an offshore bloom. This is why turbidity is a diagnostic before any alert.

### Mirfa and Shuweihat, July to September 2022

| Metric | Mirfa | Shuweihat |
|---|---|---|
| Clear passes | 13 | 12 |
| Composite median NDCI | 0.007 | -0.011 |
| p95 | 0.075 | 0.065 |
| Noise floor (std) | 0.029 | 0.040 |
| Seasonal mean (per pass) | +0.006 | -0.015 |
| Best single pass | 2022-07-15, +0.049 (1.5σ) | 2022-08-19, +0.058 (1.8σ) |

The best passes are 1.5σ and 1.8σ anomalies, which is not a convincing detection. `diagnose` shows strongly negative NDTI (so not sediment by the turbidity test), but the elevated pixels form a smooth basin-wide veil over dark water and gather along hazy areas and shallow banks. That is atmospheric residual and shallow bottom, not algae. **There is no credible satellite bloom event at either plant in this window.** EAD describes the same mechanism: blooms concentrate in confined, nutrient-enriched channels more than at open coastal intakes.

### Mussafah South Channel, July to September 2022

Same code, window and thresholds, with only the box changed.

| Metric | Mussafah |
|---|---|
| Clear passes | 15 |
| Composite median NDCI | 0.060 |
| p95 | 0.127 |
| Share of water above 0.10 | 11.6% |
| Noise floor (std) | 0.039 |
| Seasonal mean (per pass) | +0.065 |
| Best passes | 2022-09-18, +0.148 (2.1σ); 2022-08-21, +0.141 (2.0σ) |

- Per-pass means run from 0.015 to 0.148 and the season never goes negative. The plants sat at 0.007 and -0.011 in 2022.
- The composite is positive everywhere, so the channel carries a persistent signal, not a single hot date.
- On the two strongest passes, 36 to 56% of the water is elevated, NDTI is -0.15 to -0.20 (the water is not bright), and 99.97 to 100% of elevated pixels fall in the low-turbidity class. So this is not a sediment plume. `dark_water` and `broad_field` fire on both passes, so the tool does not call it from one scene.
- About 12,700 water pixels per pass, from four tiles per date (39QZG, 39RZH, 40QBM, 40RBN).
- With 15 passes, a maximum around 2σ is about what noise alone can produce. The meaningful difference is the level (composite about 0.06, against about 0 at the plants), not the individual anomalies.

### What this does and does not show

Mirfa and Shuweihat are the deployment target, with about 1.15 million m³/day of desalination capacity behind them (Mirfa 1 and Shuweihat S1 and S2 combined; EWEC statistical reports). Mussafah is a calibration site: EAD investigated 14 harmful algal bloom incidents in 2022, 12 of them in this channel, and investigated 268 harmful algal bloom incidents across Abu Dhabi from 2002 to 2018 (EAD Annual Report 2022, Marine Water Quality, p. 64; EAD, *Harmful Algal Blooms in Abu Dhabi Emirate*, 2020).

The pipeline finds nothing convincing at the open intakes and a persistent, low-turbidity signal in a channel where EAD reports frequent blooms. That is consistent with the pipeline responding to something real, but it is not a validation. The high index could also reflect other effects in a narrow, enclosed channel, and no in-situ chlorophyll was used.

## Claims and validation status

### Implemented and exercised

- Sentinel-2 L2A retrieval, SCL and NDWI masking, multi-tile mosaicking on a 20 m UTM grid, NDCI, and a per-pass anomaly against a local seasonal mean and noise floor.
- The four statuses from `classify`, current and historical labels, seasonal baselines, the local API with its refresh endpoint, and the static snapshot publish.
- The single page (site buttons, pass timeline, True Color and Unusual areas views), the pass date labels ("Current window" and "Historical backtest"), and the no-elevated-pixel path (covered by `tests/test_assess_pass.py`).

### Implemented but not validated

- NDCI as a chlorophyll-a proxy: no in-situ chlorophyll has been used to calibrate it.
- The 1σ and 2σ status thresholds and the three reliability flags: heuristics set from two coastal areas, not from confirmed events.
- NDTI as a diagnostic only. It is not part of the status rule.
- That the area boxes cover the actual intakes. The intake positions have not been checked on the ground.
- That the σ and p95 behaviour holds outside the seasons measured.

### Planned but not built

- Comparison against EAD's individual incident records.
- Per-pixel anomaly alerts, so a local patch is not diluted by the area mean.
- Tide, sun-glint and view-angle correction.
- Sentinel-3 OLCI for daily coverage between Sentinel-2 passes.
- An `--aoi` option on `report`.

### Not validated against EAD incident records

This system has **not** been validated against individual EAD incident records. No detection rate, false-alarm rate, precision or recall has been measured. The published EAD material gives annual incident counts (and, for 2022, how many were in Mussafah South Channel), not the date-and-location records that event matching needs. EAD's "Algal Bloom Incidents" feature service on `edp.ead.ae` requires an EAD account. Until those records are obtained and matched, the evidence is the seasonal backtests above, which compare the pipeline with imagery and with itself, not with confirmed blooms.

## Limits

NDCI is a spectral proxy with no in-situ chlorophyll to calibrate against. The land mask is a crude NDWI threshold. The flags are heuristics tuned on two open coastal areas. Up to three seasons are measured per site: July to September 2022 and 2024 at the plants, plus the partial September to December 2026 season at all three sites (2022 and 2026 only at the channel). The 2026 season is still growing, so none of the σ figures is a climatology.

EAD's reports give two different counts for 2022: 22 red tide incidents in the *Marine Water Quality Annual Summary Report 2022* and 14 harmful algal bloom incidents in the Annual Report. They come from different documents, so cite one at a time. The 12 Mussafah incidents belong to the 14, not the 22.

## Publishing a public copy

The server computes nothing, so a published copy is a snapshot: one self-contained `index.html` with its data embedded, served by a static Worker. The Worker also answers the `/api` snapshot endpoints from the two report JSONs embedded at build time. The page itself makes no API calls.

```bash
python3 build_page.py         # rebuild index.html (or export_site.py for new passes)
node deploy/build.mjs         # -> deploy/public/index.html and deploy/worker.js
```

No npm build is needed: the old React front end is archived in `v1-dashboard/` and is not used by the deployed page. There is no `web/` folder in this repo, so the old command `cd web && npm run build` cannot run. To view the page locally, serve the repo root with `.venv/bin/python -m http.server 8000` and open `index.html`. The local report API is separate (`.venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port 8000`) and serves no page without `web/dist`.

`deploy/worker.js` answers `/api/health`, `/api/sites` and `/api/sites/{id}` from the reports embedded at build time. Its `/api/health` adds `"snapshot": true`, and `POST /api/refresh` returns 501 there. The page makes no API calls, so the published copy shows the embedded data only. The local API (`server.py`) also serves the image folders under `/media/<mode>/` when they exist; the page embeds its own images, so it does not use those folders.

Public copy: https://al-dhafra-coastal-monitor-bdrigf.freebuff.site
