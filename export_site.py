#!/usr/bin/env python3
"""export_site.py -- turn Sentinel-2 passes into the interactive 3D page.

  python export_site.py --aoi "mirfa:53.390,24.090,53.575,24.210" \
      --start 2024-07-01 --end 2024-10-01

Run once per site and season; --merge bloom_data.json (the default) adds to what
is already there. Writes bloom_data.json and index.html (built from
site_template.html). Reuses the imagery, water mask, NDCI and quality flags from
bloom_watch.py, so the numbers match the README.
"""
import argparse
import base64
import io
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import bloom_watch as bw

NODATA = -32768
HERE = Path(__file__).parent


def b64(arr, dtype):
    return base64.b64encode(np.ascontiguousarray(arr, dtype=dtype).tobytes()).decode()


def shrink(a, f):
    """Block mean by integer factor f, ignoring NaN."""
    h, w = (a.shape[0] // f) * f, (a.shape[1] // f) * f
    blocks = a[:h, :w].reshape(h // f, f, w // f, f)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(blocks, axis=(1, 3))


def png_uri(rgb, f):
    small = np.dstack([np.nan_to_num(shrink(rgb[..., i], f)) for i in range(3)])
    lo, hi = np.nanpercentile(small, (2, 98))
    buf = io.BytesIO()
    plt.imsave(buf, np.clip((small - lo) / max(hi - lo, 1e-6), 0, 1), format="png")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def process_pass(date, items, bbox, a, f):
    bands = bw.band_stack(items, bbox, a.res)
    rgb, ndci, water = bw.indices_from(bands)
    with np.errstate(divide="ignore", invalid="ignore"):
        ndti = (bands["red"] - bands["green"]) / (bands["red"] + bands["green"])
    hot = water & (ndci >= a.ndci_min)
    turbid = hot & (np.nan_to_num(ndti, nan=0.0) >= a.ndti_min)
    share = float(hot.sum() / max(water.sum(), 1))

    # same three reliability tests as `diagnose`
    flags = {"dark_water": False, "broad_field": False, "smooth_field": False}
    if hot.any():
        filled = np.where(np.isfinite(ndci), ndci, np.nanmedian(ndci))
        gy, gx = np.gradient(filled)
        grad = np.hypot(gx, gy)
        g_water = float(np.nanmedian(grad[np.isfinite(ndci)]))
        ratio = float(np.nanmedian(grad[hot])) / g_water if g_water > 0 else float("nan")
        flags = {"dark_water": bool(np.nanmedian(bands["red"][hot]) < a.dark_red),
                 "broad_field": bool(share > a.broad_share),
                 "smooth_field": bool(ratio <= a.grad_ratio_min)}

    # 0 no water, 1 water, 2 elevated low-turbidity, 3 elevated high-turbidity
    cls = np.zeros(ndci.shape, dtype="uint8")
    cls[water] = 1
    cls[hot] = 2
    cls[turbid] = 3
    h, w = (ndci.shape[0] // f) * f, (ndci.shape[1] // f) * f
    o = f // 2
    small = shrink(ndci, f)
    v = ndci[np.isfinite(ndci)]
    clouds = [c for c in (it.properties.get("eo:cloud_cover") for it in items) if c is not None]
    return {
        "date": date.isoformat(),
        "cloud": round(float(np.mean(clouds)), 1) if clouds else None,
        "mean": round(float(v.mean()), 4) if v.size else None,
        "water_px": int(v.size),
        "hot_share": round(share, 4),
        "flags": flags,
        "reasons": [k for k, x in flags.items() if x],
        "ndci": b64(np.where(np.isfinite(small), np.round(small * 1000), NODATA), "<i2"),
        "cls": b64(cls[o:h:f, o:w:f], "u1"),
        "rgb": png_uri(rgb, f),
    }, small


def build_site(name, bbox, a):
    by_date = bw.group_by_date(bw.search(a.start, a.end, bbox, a.max_cloud))
    ordered = sorted(by_date.items(), key=lambda kv: min(
        (it.properties.get("eo:cloud_cover") or 100) for it in kv[1]))[: a.max_scenes]
    if not ordered:
        print(f"[{name}] no scenes matched", file=sys.stderr)
        return None
    _, w0, _ = bw.grid(bbox, a.res)
    f = max(1, round(w0 / a.grid_width))
    passes, smalls = [], []
    for d, items in sorted(ordered, key=lambda kv: kv[0]):
        try:
            p, s = process_pass(d, items, bbox, a, f)
        except Exception as exc:  # noqa: BLE001 -- one bad pass must not kill the run
            print(f"[{name}] skip {d}: {exc}", file=sys.stderr)
            continue
        passes.append(p)
        smalls.append(s)
        print(f"[{name}] {d} done", file=sys.stderr)
    means = [p["mean"] for p in passes if p["mean"] is not None]
    if not means:
        return None
    seasonal, floor = float(np.mean(means)), float(np.std(means))
    for p in passes:
        p["sigma"] = (round((p["mean"] - seasonal) / floor, 2)
                      if p["mean"] is not None and floor else None)
    cube = np.dstack(smalls)
    obs = np.isfinite(cube).sum(axis=2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(cube, axis=2)
    med = np.where(obs >= a.min_obs, med, np.nan)
    return {
        "id": f"{name}-{a.start[:7]}", "name": name, "start": a.start, "end": a.end,
        "bbox": list(bbox), "h": int(med.shape[0]), "w": int(med.shape[1]),
        "seasonal_mean": round(seasonal, 4), "noise_floor": round(floor, 4),
        "ndci_min": a.ndci_min,
        "median": b64(np.where(np.isfinite(med), np.round(med * 1000), NODATA), "<i2"),
        "passes": passes,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--aoi", action="append", metavar="NAME:W,S,E,N")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--res", type=float, default=bw.DEFAULT_RES)
    p.add_argument("--max-cloud", type=float, default=20.0)
    p.add_argument("--max-scenes", type=int, default=15)
    p.add_argument("--min-obs", type=int, default=2)
    p.add_argument("--grid-width", type=int, default=220, help="columns in the 3D grid")
    p.add_argument("--ndci-min", type=float, default=0.10)
    p.add_argument("--ndti-min", type=float, default=0.10)
    p.add_argument("--dark-red", type=float, default=0.03)
    p.add_argument("--broad-share", type=float, default=0.25)
    p.add_argument("--grad-ratio-min", type=float, default=1.2)
    p.add_argument("--data", default="bloom_data.json")
    p.add_argument("--out", default="index.html")
    p.add_argument("--fresh", action="store_true", help="ignore existing data file")
    a = p.parse_args()

    data = {"source": "Sentinel-2 L2A via Earth Search", "sites": []}
    if Path(a.data).exists() and not a.fresh:
        data = json.loads(Path(a.data).read_text(encoding="utf-8"))
    for name, bbox in bw.resolve_aois(a.aoi).items():
        site = build_site(name, bbox, a)
        if site:
            data["sites"] = [s for s in data["sites"] if s["id"] != site["id"]] + [site]

    Path(a.data).write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    tpl = (HERE / "site_template.html").read_text(encoding="utf-8")
    # build_page.py keeps the embedded grids inside the page size budget and
    # writes the first-view numbers, cards and table into the HTML at build time.
    from build_page import build_html
    out_html, _info = build_html(tpl, data)
    Path(a.out).write_text(out_html, encoding="utf-8")
    print(f"wrote {a.data} and {a.out} ({len(data['sites'])} site-seasons)", file=sys.stderr)


if __name__ == "__main__":
    main()
