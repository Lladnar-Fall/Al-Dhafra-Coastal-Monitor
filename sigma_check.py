#!/usr/bin/env python3
"""Do the 3.8sigma / 3.6sigma passes survive when per-pass means are computed
only over pixels observed in >=8 of 15 passes?

bloom_watch's `--min-obs` masks the *composite median*; it never touches the
per-pass means or the noise floor. So sigma multiples must be recomputed on a
stable-pixel mask directly. Same AOI, same window, same 15 passes.
"""

import json

import numpy as np

import bloom_watch as bw

BBOX = (54.450, 24.300, 54.516, 24.320)
START, END = "2022-07-01", "2022-10-01"
RES, MAX_SCENES, MIN_OBS = 20.0, 15, 8

by_date = bw.group_by_date(bw.search(START, END, BBOX, 20.0))
ordered = sorted(
    by_date.items(),
    key=lambda kv: min((it.properties.get("eo:cloud_cover") or 100) for it in kv[1]),
)[:MAX_SCENES]

stack, dates = [], []
for d, items in ordered:
    _, ndci, _ = bw.indices(items, BBOX, RES)
    stack.append(ndci)
    dates.append(d.isoformat())

cube = np.dstack(stack)
obs = np.isfinite(cube).sum(axis=2)
stable = obs >= MIN_OBS


def series(mask):
    return [float(np.nanmean(cube[:, :, k][mask])) for k in range(cube.shape[2])]


all_water = np.isfinite(cube).any(axis=2)
a, b = series(all_water), series(stable)

out = {"dates": dates}
for label, s in (("all_water", a), ("stable_px_ge8", b)):
    mean_s, std_s = float(np.mean(s)), float(np.std(s))
    z = [(d, round(m, 4), round((m - mean_s) / std_s, 2))
         for d, m in zip(dates, s)]
    out[label] = {
        "n_pixels": int((all_water if label == "all_water" else stable).sum()),
        "noise_floor_std": round(std_s, 4),
        "mean": round(mean_s, 4),
        "top5_by_mean": sorted(z, key=lambda t: -t[1])[:5],
    }

out["pixel_retained_pct"] = round(100 * stable.sum() / all_water.sum(), 1)
print(json.dumps(out, indent=2))
