#!/usr/bin/env python3
"""Quantify the 1-pixel high-NDCI rim on the Mussafah water mask.

The rim pixels are mixed water/land: the NDWI mask admits them, but their
reflectance is part land. They sit at the top of the NDCI distribution, so they
inflate the composite mean and the share above 0.10. This prints how much of the
composite they account for, so the erosion decision can be made on numbers.
"""

import json

import numpy as np

import bloom_watch as bw

BBOX = (54.450, 24.300, 54.516, 24.320)
START, END, RES, MAX_SCENES, MIN_OBS = "2022-07-01", "2022-10-01", 20.0, 15, 2


def erode(mask):
    e = mask.copy()
    e[1:, :] &= mask[:-1, :]
    e[:-1, :] &= mask[1:, :]
    e[:, 1:] &= mask[:, :-1]
    e[:, :-1] &= mask[:, 1:]
    return e


by_date = bw.group_by_date(bw.search(START, END, BBOX, RES))
ordered = sorted(
    by_date.items(),
    key=lambda kv: min((it.properties.get("eo:cloud_cover") or 100) for it in kv[1]),
)[:MAX_SCENES]

stack = []
for d, items in ordered:
    _, ndci, _ = bw.indices(items, BBOX, RES)
    stack.append(ndci)

cube = np.dstack(stack)
obs = np.isfinite(cube).sum(axis=2)
with np.errstate(all="ignore"):
    median = np.nanmedian(cube, axis=2)
median = np.where(obs >= MIN_OBS, median, np.nan)

water = np.isfinite(median)
inner = erode(water)
rim = water & ~inner


def stats(mask):
    v = median[mask]
    v = v[np.isfinite(v)]
    return dict(n=int(v.size), mean=round(float(v.mean()), 4),
                p95=round(float(np.percentile(v, 95)), 4),
                frac_above_010=round(float((v > 0.10).mean()), 4))


out = {
    "water_px": int(water.sum()),
    "rim_px": int(rim.sum()),
    "rim_share_pct": round(100 * rim.sum() / water.sum(), 1),
    "rim_median_obs": float(np.median(obs[rim])),
    "inner_median_obs": float(np.median(obs[inner])),
    "rim": stats(rim),
    "inner": stats(inner),
    "with_rim": stats(water),
    "without_rim": stats(inner),
}
print(json.dumps(out, indent=2))
