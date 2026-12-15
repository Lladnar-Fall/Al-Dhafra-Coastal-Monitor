# Al Dhafra Coastal Monitor — satellite screening probe

A locally adapted satellite-based screening system for the Al Dhafra coast: it
flags unusual changes in coastal water conditions and helps an environmental
team decide where further investigation may be needed. It is not a bloom
detector and it does not confirm a cause.

One pipeline file, four commands (`probe`, `baseline`, `diagnose`, `report`). It
answers a narrower question: **where along this coast does the latest clear
Sentinel-2 image show water colour that is unusual for the season, and which
places deserve a closer look?** Sentinel-2 comes from the free Earth Search STAC
API. No account, no key, no cost.

## Install

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Windows use `.venv\Scripts\pip` and `.venv\Scripts\python`. The venv step is
not optional — current Python refuses global installs.

## Run

```bash
# one clear pass per AOI: true colour + NDCI
.venv/bin/python bloom_watch.py probe --start 2024-07-01 --end 2024-10-01

# seasonal median baseline per AOI, and the noise floor
.venv/bin/python bloom_watch.py baseline --start 2024-07-01 --end 2024-10-01 \
    --max-scenes 15 > b2024.json
```

```bash
# is a high-NDCI pixel algae, or just bright turbid water?
.venv/bin/python bloom_watch.py diagnose --start 2022-07-15 --end 2022-07-15
```

Outputs `probe_<aoi>.png`, `baseline_<aoi>.png` and `diagnose_<aoi>.png`, plus a
JSON summary on stdout. Redirect the baseline JSON to a file — it holds the
per-pass means behind every σ figure, and without it those figures cannot be
recomputed without fetching the imagery again.

Pick your own area with `--aoi "name:W,S,E,N"` (repeatable). Defaults:

| AOI | bbox |
|---|---|
| `mirfa` | 53.390, 24.090, 53.575, 24.210 |
| `shuweihat` | 52.505, 24.095, 52.640, 24.215 |

Mirfa IWPP sits at 24.121, 53.447 (a second recorded point: 24.145, 53.526);
Shuweihat S1/S2 at 24.165, 52.568 and 24.157, 52.569. The boxes span those points
and reach offshore to the intakes.

For the calibration site, pass the channel box explicitly:

```bash
.venv/bin/python bloom_watch.py baseline \
    --aoi "mussafah:54.450,24.300,54.516,24.320" \
    --start 2022-07-01 --end 2022-10-01 --max-scenes 15 > msc2022.json
```

Mussafah is not in `DEFAULT_AOIS` on purpose: that box is a hand-drawn AOI over
the dredged channel in the Mussafah industrial area, not an official EAD
boundary. It was placed from sub-metre imagery of the water body itself — the
arm that leaves the main Mussafah Channel, runs east into ICAD past the dry
docks and oil storage, and ends closed at about 54.512 E. Published description
of the channel: nearly 6 km long, ~0.5 km wide, one end open to the main channel
and one end closed, ~400,000 m³/day of treated sewage through five outfalls
(Rajan et al. 2020, *Aquat. Ecosyst. Health Manage.* 23:175–186). EAD's
Mussafah South Channel station is Stn-2, with the outfall point source Stn-104
(EAD Marine Water Quality Annual Report 2022, Fig. 2). If you get an official
polygon, swap it in — nothing else in the pipeline changes.

## Run the app

```bash
# export the standalone 3D page (index.html with the data embedded)
.venv/bin/python export_site.py --start 2024-07-01 --end 2024-10-01
```

This writes `bloom_data.json` and `index.html` at the repository root, built
from `site_template.html`. The embedded data is a snapshot; re-run the command
when you want newer passes. Open `index.html` directly in a browser, or serve
the folder with any static file server.

Then open `http://localhost:8000`. The server computes nothing: it hands over
what `report` wrote and can re-run the current report from the "Check for new
satellite observations" button (`POST /api/refresh`, about 20–60 seconds).
That button exists **only in this local application**: the published copy is a
static snapshot that cannot run the pipeline (see *Publish a public copy*).
The Milestone 3 two-person test script is in [USER_TESTING.md](USER_TESTING.md),
and the demonstration runbook is in [DEMO.md](DEMO.md). The old React front
end still works as a local dashboard from `v1-dashboard/` (`npm install`,
`npm run build`, then `uvicorn server:app`), but the deployed page is now the
standalone 3D page built by `export_site.py`.

| report file | shown as |
|---|---|
| `data/sites.json` | **Current** |
| `data/historical/sites.json` | **Historical demo** |

Build both before a demonstration, so the toggle has something to show:

```bash
.venv/bin/python bloom_watch.py report --start 2026-10-09 --end 2026-12-08 \
    --baseline data/baselines/mirfa.json \
    --baseline data/baselines/shuweihat.json \
    --baseline data/baselines/mussafah.json --out-dir data

.venv/bin/python bloom_watch.py report --start 2022-07-01 --end 2022-10-01 \
    --baseline b2022.json --baseline msc2022.json --mode historical \
    --as-of 2022-09-18 --out-dir data/historical
```

A seasonal baseline per site lives in `data/baselines/`. Rebuild it when the
season turns, or every current assessment will read Insufficient Data rather
than compare the pass with the wrong months.

## `report`: the file the app reads

`report` runs the pipeline for the monitored sites, writes `data/sites.json` plus
one card image per site, and decides the status there. The v1 dashboard in
`v1-dashboard/` renders the result and re-derives no thresholds.

```bash
# current conditions: newest clear pass, assessed only if it is recent
.venv/bin/python bloom_watch.py report --start 2026-10-15 --end 2026-12-05 \
    --baseline data/baselines/mirfa.json \
    --baseline data/baselines/shuweihat.json \
    --baseline data/baselines/mussafah.json

# historical replay: a real 2022 pass, labelled as a demonstration
.venv/bin/python bloom_watch.py report --start 2022-07-01 --end 2022-10-01 \
    --baseline b2022.json --baseline msc2022.json --mode historical \
    --as-of 2022-09-18
```

Every observation carries `data_mode`:

| `data_mode` | meaning |
|---|---|
| `current` | newer than `--max-age-days` (21). Safe to read as now. |
| `historical` | older than that, or forced with `--mode historical`. The app must show the observation date and the "not current conditions" note. |
| `unavailable` | no clear pass in the window, so there is no observation |

Status is decided once, by `classify`, in this order:

1. fewer than 5,000 water pixels -> `insufficient`
2. a `current` report whose newest clear pass is over 21 days old -> `insufficient`
3. no baseline covering the pass's month -> `insufficient`
4. elevated (>= 1σ) but any reliability flag fired -> `review`
5. >= 2σ and reliable -> `high`
6. >= 1σ -> `review`
7. otherwise -> `normal`

Rules 3 and 4 are the guardrails. A pass is never scored against a baseline from
another season, and a signal the flags question never becomes **High Concern**.
The consequence to know before a demo: at Mussafah the enclosed-water flags fire
on every strong pass, so its 2.1σ event reads **Needs Review**, not **High
Concern** — the tool refusing to confirm a bloom from one scene, which is the
claim it exists to avoid.

Main screens show location, status, observation date, one short explanation and
one recommended action. NDCI, σ, the flags and the pass list stay in
`diagnostics`, which no main screen displays.

## How it works

1. Search Sentinel-2 L2A over the box, cloud < 25% for `probe` and < 20% for
   `baseline` and `diagnose` (`--max-cloud`), clearest first.
2. Group results by acquisition date — one date can be several tile items.
3. Reproject every tile touching the box onto one fixed UTM 39N grid at
   `--res` metres (default 20), so no clear pass is lost to a tile boundary.
   (Mussafah sits just outside zone 39; the resulting scale error there is
   ~0.2%, far below a pixel.)
4. `NDCI = (B05 - B04) / (B05 + B04)` — chlorophyll-a proxy for coastal water.
   Water mask from `NDWI = (B03 - B08) / (B03 + B08) > 0`; clouds and shadows
   from the scene classification layer (SCL).

`baseline` stacks every pass and takes the per-pixel median. It reports
`noise_floor_std`, the spread of per-pass mean NDCI, plus each pass's distance
from the season's mean in those units (`passes[].sigma`) — the numbers in the
tables below. **That spread is your detection threshold** — a bloom has to beat
it.

Pixels seen in fewer than `--min-obs` passes (default 2) are dropped from the
median before it is summarised, so a thin composite can rest on two scenes.
It masks the composite only: per-pass means, `seasonal_mean` and
`noise_floor_std` are computed over the full water mask and do not move with it.
Raise it and check what moves: at Mussafah, `--min-obs 8` keeps 94% of the water
mask and shifts the composite median from 0.0598 to 0.0596. If a composite is
sensitive to that flag, it is being carried by its best-observed edges.

`p95` in the tables below is the 95th percentile of NDCI across the water mask —
the value only the brightest 5% of water pixels exceed, so it tracks the patch
rather than the basin average, which a median flattens.

Every σ figure below is an anomaly against that site's own seasonal mean,
`(pass mean - seasonal mean) / noise_floor_std`. A pass scoring 1σ is one noise
floor above the season's typical state, not one σ above zero. The naive version
`pass mean / std` treats zero as the baseline, which inflates a figure only where
the seasonal mean sits high relative to the noise floor: at Mussafah it turns
2.1σ into 3.8σ, while at the plants it barely moves (1.5σ reads 1.7σ at Mirfa).
Know which convention a figure came from before putting it on a slide.

## `diagnose`: what the labels mean

`diagnose` adds NDTI ((red - green) / (red + green)) and NDVI, and splits the
high-NDCI pixels into two neutral classes by turbidity:

| class | meaning |
|---|---|
| `0` | water below the elevated-NDCI threshold |
| `1 low-turbidity` | elevated NDCI, water **not** bright — consistent with pigment, but only that |
| `2 high-turbidity` | elevated NDCI because the water is bright (suspended sediment, shallow bottom, plume) |

Neither class is called algae. NDCI cannot tell a bloom from a bright plume on
its own; class 1 is a candidate, not a detection.

Three reliability flags sit on top, because a large NDCI is easy to manufacture:

| flag | condition | what it means |
|---|---|---|
| `dark_water` | median red reflectance of hot pixels < `--dark-red 0.03` | the index is a ratio of two tiny numbers; noise dominates |
| `broad_field` | hot pixels > `--broad-share 0.25` of water | one smooth wash over the basin — often atmosphere or a plume |
| `smooth_field` | hot-pixel gradient / water gradient ≤ `--grad-ratio-min 1.2` | no edge to the patch: indistinguishable from a haze artefact |

In the JSON these sit under `reliability`, with `reliability.reliable: false` and
`reliability.reasons` listing whichever fired. A pass that fires any flag should
not be presented as a bloom. Tune the thresholds with the flags
above if you disagree with the defaults.

**A caveat that matters for enclosed water:** these flags were tuned on open
coastal water, where a real bloom is a patch with an edge. A confined, heavily
enriched channel is the opposite: a persistent bloom there is basin-wide and
smooth, so `broad_field` and `smooth_field` will fire on a genuine event. At
Mussafah they fire on every strong pass. Treat the flags as "do not call this
from a single scene", not "this is not a bloom" — the confirmation has to come
from persistence across passes (that is what `baseline` measures) plus EAD's
in-situ records.

## Backtest at the plants, Jul–Sep 2024

| metric | Mirfa | Shuweihat |
|---|---|---|
| clear passes | 13 | 14 |
| composite median NDCI | -0.002 | 0.010 |
| p95 | 0.063 | 0.067 |
| **noise floor (std)** | **0.035** | **0.048** |
| seasonal mean (per-pass) | -0.007 | +0.005 |
| best single pass | 2024-08-08, +0.039 (**1.3σ**) | 2024-07-29, +0.095 (**1.9σ**) |

- 13–14 passes in 92 days is one per 6.5–7 days. **Sentinel-2 cannot be daily.**
  Sentinel-3 OLCI (daily, ~300 m) has to carry monitoring, S2 confirms.
- Shuweihat is the noisier site; set any shared threshold from 0.048.
- Composite medians near zero mean there is no chronic bloom signal — detection
  is about a pass that jumps clear of the floor.
- The strongest pass of the season (2024-07-29, Shuweihat, mean +0.095, 1.9σ)
  turned out to be **shallow water and a turbid coastal plume**, not an offshore
  bloom.
  Mask depth or turbidity before any NDCI alert, or your best-looking hit is a
  false positive a judge can spot by eye.

## Backtest at the plants, Jul–Sep 2022

| metric | Mirfa | Shuweihat |
|---|---|---|
| clear passes | 13 | 12 |
| composite median NDCI | 0.007 | -0.011 |
| p95 | 0.075 | 0.065 |
| **noise floor (std)** | **0.029** | **0.040** |
| seasonal mean (per-pass) | +0.006 | -0.015 |
| best single pass | 2022-07-15, +0.049 (**1.5σ**) | 2022-08-19, +0.058 (**1.8σ**) |

Best passes are 1.5σ (Mirfa) and 1.8σ (Shuweihat) anomalies — not a convincing
detection. Diagnosing both:
NDTI is strongly negative (not sediment by the turbidity test), but the hot
pixels form a smooth basin-wide veil over dark water and pile up along the edges
of hazy areas and shallow banks. That is atmospheric residual and shallow bottom,
not algae. **There is no credible satellite bloom event at either plant in this
window.** EAD agrees on the mechanism: HABs concentrate in confined,
nutrient-enriched channels rather than open coastal intakes.

## Backtest at Mussafah, Jul–Sep 2022

Same code, same window, same thresholds — only the box changes.

| metric | Mussafah South Channel |
|---|---|
| clear passes | 15 |
| composite median NDCI | **0.060** |
| p95 | **0.127** |
| share of water above 0.10 | **11.6%** |
| **noise floor (std)** | **0.039** |
| seasonal mean (per-pass) | +0.065 |
| composite mean above plant composites | +0.05 to +0.07 |
| best passes | 2022-09-18 +0.148 (**2.1σ**), 2022-08-21 +0.141 (**2.0σ**) |

Per-pass means run 0.015 to 0.148; the season never goes negative. For
comparison the plants sat at 0.007 / -0.011 in 2022 with their best pass at a
1.5–1.8σ anomaly.

- **The channel carries a signal the open intakes do not.** Two passes clear
  2σ and sit about 1σ above every other pass in the season, and the median
  composite is positive everywhere, not a single hot date.
  That is the property a calibration site needs: a target that is present, not
  one you have to wait for.
- Roughly 12,700 water pixels per pass, four tiles per date (39QZG, 39RZH,
  40QBM, 40RBN) — the one place so far where the multi-tile mosaic actually
  earns its keep.
- `diagnose` on the two strongest passes: hot share 36–56% of water, NDTI
  −0.15 to −0.20 (water is *not* bright), 99.97–100% of hot pixels in the
  low-turbidity class, so this is not a sediment plume. But `dark_water` and
  `broad_field` fire on both, so the tool refuses to call it from one scene —
  see the enclosed-water caveat above. Read it as: persistent pigment signal,
  needs in-situ confirmation, which is exactly what EAD's Stn-2 has.
- Caveat: the box is an AOI around the channel, not a channel polygon, so it
  includes land and the quay edges. Numbers are water-masked but the box is
  wider than the water.

## Positioning

Two different jobs, two different sites:

- **Al Dhafra (Mirfa + Shuweihat) is the deployment target.** ~1.15 M m³/day of
  desalination capacity behind it, and almost no satellite-detectable bloom.
  Rare, high consequence, invisible to this sensor at 20 m.
- **Mussafah South Channel is the calibration site.** The events are there:
  EAD investigated 14 HAB incidents in 2022, 12 of them in this channel, and
  the agency has recorded 268 incidents across Abu Dhabi since monitoring
  began in 2002 (EAD Annual Report 2022, Marine Water Quality p. 64; EAD
  *Harmful Algal Blooms in Abu Dhabi Emirate*, 2020).

Do not claim a 2022 bloom detection at Al Dhafra. Do claim: the same pipeline
that finds nothing at the intakes finds a persistent, low-turbidity signal in
the channel EAD says blooms year-round — so the method is sensitive where
truth exists, and quiet where truth is absent. That is a calibration argument,
and it is the one the numbers support.

## Claims the app makes, and what still needs validation

### Implemented and exercised

- Sentinel-2 L2A retrieval, SCL and NDWI masking, multi-tile mosaicking on a
  20 m UTM grid, NDCI, and a per-pass anomaly against a local seasonal mean and
  noise floor.
- The four statuses from `classify`, the current/historical labelling, the
  seasonal baselines, the refresh endpoint, and the static snapshot publish.
- The v1 dashboard in `v1-dashboard/`, both data modes, the map's tile-failure fallback, and the
  no-hot-pixel path covered by `tests/test_assess_pass.py`.

### Implemented but not validated

- NDCI as a chlorophyll-a proxy: no in-situ chlorophyll has been used to
  calibrate it.
- The 1σ / 2σ status thresholds and the reliability flags (dark water, broad
  field, smooth field): heuristics set from two coastal boxes, not from
  confirmed events.
- Turbidity (NDTI) as a **diagnostic only**. It splits elevated pixels into
  low/high turbidity for `diagnose` and appears in `diagnostics`; it is not part
  of the status rule and is not a validated detection capability.
- That the AOI boxes cover the actual Mirfa/Shuweihat desalination plant
  intakes. The boxes span the recorded plant points and reach offshore; the
  intake positions have not been ground-truthed.
- That the σ/p95 behaviour holds outside the seasons probed.

### Planned but not built

- Comparison against EAD's individual incident records (see below).
- Per-pixel anomaly alerts, so a localised patch is not diluted by the AOI mean.
- Tide, sun-glint and view-angle (BRDF) correction.
- Sentinel-3 OLCI fusion for daily coverage between Sentinel-2 passes.
- An `--aoi` option on `report`, so incident-specific boxes can produce the
  app's JSON rather than needing `probe`.

### Not validated against individual EAD incident records

This system has **not** been validated against individual EAD incident records.
No detection rate, false-alarm rate, precision or recall against recorded blooms
has been measured. The published EAD material used here gives annual incident
counts — and, for 2022, how many were in Mussafah South Channel — not the
date-and-location records that event matching needs; the public "Algal Bloom
Incidents" feature service on `edp.ead.ae` requires an EAD account. Until those
records are obtained and matched, the evidence is the seasonal backtests above,
which compare the pipeline with imagery and with itself, not with confirmed
blooms.

## Limits

NDCI is a spectral proxy with no in-situ chlorophyll to calibrate against; the
land mask is a crude NDWI threshold; the flags are heuristics tuned on two open
coastal boxes. Up to three seasons are measured per site — Jul–Sep 2022 and
Jul–Sep 2024 at the plants, plus the partial Sep–Dec 2026 season for all three
sites (2022 and 2026 only at the channel) — and the 2026 one is the current,
still-growing season, so none of the σ figures is a climatology. Real dates and
positions for
the backtest live in EAD's public "Algal Bloom Incidents" dataset on
`edp.ead.ae` (Map → Catalogue → MWQ) — use that, not this README, for ground
truth. That feature service answers `Token Required` without an EAD account,
so quote counts from EAD's published reports instead: the Marine Water Quality
chapter of the 2022 Annual Report (p. 64) carries both the HAB incident chart
and the channel breakdown. Note that EAD's *Marine Water Quality Annual Summary
Report 2022* separately records 22 red tide incidents for the year, against the
14 HAB incidents in the Annual Report — cite one source at a time and do not
present 12 as "12 of 22". Verify flagship numbers before putting them on a
slide.

## Publish a public copy

The published copy is the standalone 3D page. `export_site.py` builds
`index.html` at the repository root with the satellite data embedded, and
`node deploy/build.mjs` copies that one file into `deploy/public/index.html`.
No npm build is needed.

```bash
.venv/bin/python export_site.py --start 2024-07-01 --end 2024-10-01
node deploy/build.mjs        # -> deploy/public/index.html and deploy/worker.js
```

`deploy/worker.js` serves the static page from the assets directory and still
answers `/api/health`, `/api/sites` and `/api/sites/{id}` from the reports
embedded at build time, as a snapshot endpoint for anything that still calls
them. The standalone page itself makes no API calls and needs no images.
Its `/api/health` adds `"snapshot": true`, so any caller that shows a refresh
button replaces it with a "Snapshot · published analysis of <date, time>" line.
`POST /api/refresh` still returns 501 as a fallback if it is called directly.

Public copy: <https://al-dhafra-coastal-monitor-bdrigf.freebuff.site>
(refreshed only by regenerating the reports and deploying again).
