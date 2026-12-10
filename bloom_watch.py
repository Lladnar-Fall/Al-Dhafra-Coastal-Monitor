#!/usr/bin/env python3
"""bloom_watch.py -- one file, four commands. Sentinel-2 coastal water-condition
screening for Al Dhafra.

  python bloom_watch.py probe    --start 2024-07-01 --end 2024-10-01
  python bloom_watch.py baseline --start 2024-07-01 --end 2024-10-01 --max-scenes 15
  python bloom_watch.py report   --start 2022-07-01 --end 2022-10-01 \
      --baseline msc2022.json --baseline b2022.json --mode historical

`probe`    renders one clear pass per AOI: true colour + NDCI.
`baseline` stacks every clear pass in the window and takes the per-pixel median,
           reporting the noise floor (std of per-pass means). A bloom has to beat
           that number to be believable.
`report`   writes data/sites.json plus one card image per site for the web app.
           The status is decided here, once, by `classify`, so the app never
           re-derives a threshold.

Defaults to the Mirfa and Shuweihat desalination intakes. Override with
--aoi "name:W,S,E,N" (repeatable).

Data: Sentinel-2 L2A from the free Earth Search STAC API. No account, no key.
Requires: pystac-client rasterio numpy matplotlib
"""

import argparse
import json
import sys
import warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window, from_bounds

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
DEFAULT_RES = 20
MAX_CLOUD = 25.0
GRID_CRS = "EPSG:32639"   # UTM 39N holds both plants (52.5 E and 53.4 E)

# Mirfa IWPP 24.121, 53.447 (GEM); a second recorded point 24.145, 53.526.
# Shuweihat S1 24.165, 52.568 and S2 24.157, 52.569. Boxes span the plants and
# reach offshore to the intakes.
DEFAULT_AOIS = {
    "mirfa": (53.390, 24.090, 53.575, 24.210),
    "shuweihat": (52.505, 24.095, 52.640, 24.215),
}

KEYS = {
    "blue": ("blue", "B02"),
    "green": ("green", "B03"),
    "red": ("red", "B04"),
    "rededge1": ("rededge1", "B05"),
    "nir": ("nir", "B08"),
    "scl": ("scl", "SCL"),
}
SCL_BAD = {0, 1, 3, 8, 9, 10, 11}   # nodata, saturated, shadow, cloud, snow

# The sites the web app monitors. Al Dhafra's two plants are the deployment
# target; Mussafah is a separate water body used only to demonstrate the alert
# path, because the plants have produced no credible bloom signal in either
# season probed. Role keeps that distinction in the data, not just in prose.
SITES = {
    "mirfa": {
        "name": "Mirfa Coast",
        "role": "monitored",
        "lat": 24.142,
        "lon": 53.480,
        "bbox": DEFAULT_AOIS["mirfa"],
    },
    "shuweihat": {
        "name": "Shuweihat Coast",
        "role": "monitored",
        "lat": 24.161,
        "lon": 52.569,
        "bbox": DEFAULT_AOIS["shuweihat"],
    },
    "mussafah": {
        "name": "Mussafah South Channel",
        "role": "validation",
        "lat": 24.310,
        "lon": 54.483,
        "bbox": (54.450, 24.300, 54.516, 24.320),
        "note": ("Demonstration AOI over the dredged channel, not an official "
                 "EAD boundary. EAD's nearest station is Stn-2."),
    },
}

MIN_WATER_PX = 5000     # below this there is not enough water to assess
MAX_AGE_DAYS = 21       # newer clear pass required for a "current" assessment
MIN_BASELINE_PASSES = 8 # fewer clear passes than this is not a seasonal baseline


# ---------------------------------------------------------------- helpers

def parse_aoi(spec):
    name, _, coords = spec.partition(":")
    vals = tuple(float(v) for v in coords.split(","))
    if len(vals) != 4:
        raise ValueError(f"bad AOI {spec!r}; want name:W,S,E,N")
    return name, vals


def resolve_aois(specs):
    return dict(parse_aoi(s) for s in specs) if specs else dict(DEFAULT_AOIS)


def open_env():
    return rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIPLEX="YES",
        VSI_CACHE="TRUE",
        AWS_NO_SIGN_REQUEST="YES",
    )


def asset(item, name):
    for key in KEYS[name]:
        if key in item.assets:
            return item.assets[key].href
    raise KeyError(f"no asset for {name!r}")


def search(start, end, bbox, max_cloud):
    from pystac_client import Client

    return Client.open(STAC_URL).search(
        collections=[COLLECTION],
        bbox=bbox,
        datetime=f"{start}/{end}",
        query={"eo:cloud_cover": {"lt": max_cloud}},
        sortby=[{"field": "properties.eo:cloud_cover", "direction": "asc"}],
        max_items=200,
    ).item_collection()


def group_by_date(items):
    """One date can arrive as several tile items; group them so the pass survives."""
    by_date = {}
    for it in items:
        by_date.setdefault(it.datetime.date(), []).append(it)
    return dict(sorted(by_date.items()))


def grid(bbox, res):
    left, bottom, right, top = transform_bounds("EPSG:4326", GRID_CRS, *bbox)
    left = np.floor(left / res) * res
    bottom = np.floor(bottom / res) * res
    right = np.ceil(right / res) * res
    top = np.ceil(top / res) * res
    return (from_origin(left, top, res, res),
            int(round((right - left) / res)),
            int(round((top - bottom) / res)))


def source_window(src, bbox):
    tb = transform_bounds("EPSG:4326", src.crs, *bbox)
    want = from_bounds(*tb, transform=src.transform)
    col0 = max(0, int(np.floor(want.col_off)))
    row0 = max(0, int(np.floor(want.row_off)))
    col1 = min(src.width, int(np.ceil(want.col_off + want.width)))
    row1 = min(src.height, int(np.ceil(want.row_off + want.height)))
    if col1 <= col0 or row1 <= row0:
        return None
    return Window(col0, row0, col1 - col0, row1 - row0)


def mosaic_band(items, bbox, key, res):
    """Reproject every tile touching bbox onto one grid; first write wins."""
    dst_t, w, h = grid(bbox, res)
    dst = np.full((h, w), np.nan, dtype="float32")
    for it in items:
        try:
            href = asset(it, key)
            with open_env(), rasterio.open(href) as src:
                win = source_window(src, bbox)
                if win is None:
                    continue
                arr = src.read(1, window=win).astype("float32")
                tmp = np.full((h, w), np.nan, dtype="float32")
                reproject(
                    source=arr,
                    destination=tmp,
                    src_transform=src.window_transform(win),
                    src_crs=src.crs,
                    dst_transform=dst_t,
                    dst_crs=GRID_CRS,
                    resampling=(Resampling.nearest if key == "scl"
                                else Resampling.bilinear),
                    dst_nodata=np.nan,
                    init_dest_nodata=True,
                )
        except Exception:  # noqa: BLE001 -- one bad tile must not kill the pass
            continue
        dst = np.where(np.isnan(dst), tmp, dst)
    return dst


def band_stack(items, bbox, res):
    """Reflectance bands (0-1) plus SCL, mosaicked onto one grid."""
    bands = {}
    for name in ("blue", "green", "red", "rededge1", "nir"):
        bands[name] = np.clip(mosaic_band(items, bbox, name, res) / 10000.0, 0, 1)
    bands["scl"] = mosaic_band(items, bbox, "scl", res)
    return bands


def indices_from(bands):
    """(rgb, ndci, water_mask) from a band stack."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ndci = (bands["rededge1"] - bands["red"]) / (bands["rededge1"] + bands["red"])
        ndwi = (bands["green"] - bands["nir"]) / (bands["green"] + bands["nir"])

    water = ((ndwi > 0.0) & ~np.isin(bands["scl"], list(SCL_BAD))
             & np.isfinite(ndci))
    rgb = np.dstack([bands["red"], bands["green"], bands["blue"]])
    return rgb, np.where(water, ndci, np.nan), water


def indices(items, bbox, res):
    """(rgb, ndci, water_mask) mosaicked across every tile in `items`."""
    return indices_from(band_stack(items, bbox, res))


def summarise(ndci):
    v = ndci[np.isfinite(ndci)]
    if v.size == 0:
        return {"water_px": 0}
    return {
        "water_px": int(v.size),
        "ndci_mean": round(float(v.mean()), 4),
        "ndci_p95": round(float(np.percentile(v, 95)), 4),
        "frac_above_0.10": round(float((v > 0.10).mean()), 4),
    }


# ---------------------------------------------------------------- commands

def _ndci_cmap():
    """magma with a neutral grey for no-data, so gaps read as gaps and not as a
    hot edge in the NDCI panel."""
    cmap = plt.get_cmap("magma").copy()
    cmap.set_bad("#d9d9d9")
    return cmap


def cmd_probe(a):
    report = {}
    for name, bbox in resolve_aois(a.aoi).items():
        by_date = group_by_date(search(a.start, a.end, bbox, a.max_cloud))
        if not by_date:
            report[name] = {"error": "no scenes matched"}
            continue
        # clearest date wins
        d = min(by_date, key=lambda k: min(
            (it.properties.get("eo:cloud_cover") or 100) for it in by_date[k]))
        items = by_date[d]
        rgb, ndci, _ = indices(items, bbox, a.res)

        out = f"{a.out}_{name}.png"
        fig, ax = plt.subplots(1, 2, figsize=(13, 6))
        lo, hi = np.nanpercentile(rgb, (2, 98))
        ax[0].imshow(np.clip((rgb - lo) / max(hi - lo, 1e-6), 0, 1))
        ax[0].set_title(f"{name}: true colour  {d.isoformat()}")
        im = ax[1].imshow(np.ma.masked_invalid(ndci), cmap=_ndci_cmap(),
                          vmin=-0.15, vmax=0.35)
        ax[1].set_title("NDCI (chlorophyll proxy), water only")
        plt.colorbar(im, ax=ax[1], fraction=0.046)
        for a_ in ax:
            a_.set_xticks([]); a_.set_yticks([])
        fig.tight_layout()
        fig.savefig(out, dpi=130, bbox_inches="tight", pad_inches=0.12)
        plt.close(fig)

        report[name] = {
            "date": d.isoformat(),
            "tiles": sorted(it.id.split("_")[1] for it in items),
            "clear_dates_available": len(by_date),
            **summarise(ndci),
            "png": out,
        }
        print(f"wrote {out}", file=sys.stderr)
    print(json.dumps(report, indent=2))


def cmd_baseline(a):
    report = {}
    for name, bbox in resolve_aois(a.aoi).items():
        by_date = group_by_date(search(a.start, a.end, bbox, a.max_cloud))
        ordered = sorted(by_date.items(), key=lambda kv: min(
            (it.properties.get("eo:cloud_cover") or 100) for it in kv[1]))[: a.max_scenes]
        if not ordered:
            report[name] = {"error": "no scenes matched"}
            continue

        stack, used, means = [], [], []
        for d, items in ordered:
            try:
                _, ndci, _ = indices(items, bbox, a.res)
            except Exception as exc:  # noqa: BLE001
                print(f"[{name}] skip {d}: {exc}", file=sys.stderr)
                continue
            stack.append(ndci)
            v = ndci[np.isfinite(ndci)]
            m = float(v.mean()) if v.size else None
            used.append({"date": d.isoformat(),
                         "mean": round(m, 4) if m is not None else None,
                         "tiles": sorted(it.id.split("_")[1] for it in items)})
            if m is not None:
                means.append(m)

        if not stack:
            report[name] = {"error": "every pass failed"}
            continue

        cube = np.dstack(stack)
        obs = np.isfinite(cube).sum(axis=2)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            median = np.nanmedian(cube, axis=2)
        median = np.where(obs >= a.min_obs, median, np.nan)

        # Every sigma multiple quoted elsewhere is this arithmetic: a pass measured
        # in units of the season's own spread. Emit it so no caller re-derives it
        # (and re-derives it slightly differently). Undefined for a single pass.
        seasonal_mean = float(np.mean(means)) if means else None
        noise_floor = float(np.std(means)) if means else None
        for entry in used:
            entry["sigma"] = (
                round((entry["mean"] - seasonal_mean) / noise_floor, 2)
                if entry["mean"] is not None and noise_floor else None
            )

        report[name] = {
            "passes_used": len(used),
            "passes": used,
            "scene_mean_min": round(min(means), 4) if means else None,
            "scene_mean_max": round(max(means), 4) if means else None,
            "seasonal_mean": round(seasonal_mean, 4) if seasonal_mean is not None else None,
            "noise_floor_std": round(noise_floor, 4) if noise_floor is not None else None,
            "composite": summarise(median),
            "png": f"{a.out}_{name}.png",
        }

        # A wide, shallow AOI (Mussafah is ~3:1) leaves a 13x6 canvas mostly
        # empty and stretches the colourbars past the image, so size the canvas
        # to the data instead of forcing every AOI into one shape.
        n_rows, n_cols = median.shape
        panel = 6.0
        fig, ax = plt.subplots(
            1, 2,
            figsize=(2 * panel + 1.4, panel * n_rows / n_cols + 1.6),
            constrained_layout=True,
        )
        im = ax[0].imshow(np.ma.masked_invalid(median), cmap=_ndci_cmap(),
                          vmin=-0.15, vmax=0.35)
        ax[0].set_title(f"{name}: median NDCI  {a.start} to {a.end}  (n={len(used)} passes)")
        fig.colorbar(im, ax=ax[0], fraction=0.046)
        im2 = ax[1].imshow(obs, cmap="viridis")
        ax[1].set_title("Passes observing each pixel")
        fig.colorbar(im2, ax=ax[1], fraction=0.046)
        for a_ in ax:
            a_.set_xticks([]); a_.set_yticks([])
        fig.savefig(report[name]["png"], dpi=130, bbox_inches="tight",
                    pad_inches=0.12)
        plt.close(fig)
        print(f"wrote {report[name]['png']}", file=sys.stderr)
    print(json.dumps(report, indent=2))


def assess_pass(bands, ndci, water, ndci_min=0.10, ndti_min=0.10,
                dark_red=0.03, broad_share=0.25, grad_ratio_min=1.2):
    """One pass's elevated pixels, split by turbidity, plus the reliability flags.

    Returns JSON-ready statistics and the two masks the classification panel
    needs (`hot`, `turbid_map`). Shared by `diagnose` and `report` so the two
    cannot drift apart on thresholds.
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        # NDTI: red above green means bright, sediment-laden water
        ndti = (bands["red"] - bands["green"]) / (bands["red"] + bands["green"])
        ndvi = (bands["nir"] - bands["red"]) / (bands["nir"] + bands["red"])

    hot = water & np.isfinite(ndci) & (ndci >= ndci_min)
    turbid_map = np.zeros_like(ndci, dtype=bool)
    if not hot.any():
        # No elevated pixel is a clean screening result, not a failed
        # assessment. Return the same reliability shape as the hot-pixel path
        # so callers (and the report) never have to special-case it: with no
        # elevated signal there is nothing for the quality flags to question.
        return {
            "hot_pixels": 0,
            "reliability": {
                "dark_water": False,
                "broad_field": False,
                "smooth_field": False,
                "reliable": True,
                "reasons": [],
            },
            "hot": hot,
            "turbid_map": turbid_map,
        }

    t = ndti[hot]
    turbid = np.nan_to_num(t, nan=0.0) >= ndti_min
    turbid_map[hot] = turbid

    # Signal quality. A ratio of two tiny reflectances, or one broad smooth
    # wash across the basin, is not a detection however high NDCI reads.
    med_red = float(np.nanmedian(bands["red"][hot]))
    share = float(hot.sum() / max(water.sum(), 1))
    filled = np.where(np.isfinite(ndci), ndci, np.nanmedian(ndci))
    gy, gx = np.gradient(filled)
    grad = np.hypot(gx, gy)
    g_hot = float(np.nanmedian(grad[hot]))
    g_water = float(np.nanmedian(grad[np.isfinite(ndci)]))
    grad_ratio = g_hot / g_water if g_water > 0 else float("nan")

    flags = {
        "dark_water": bool(med_red < dark_red),
        "broad_field": bool(share > broad_share),
        "smooth_field": bool(grad_ratio <= grad_ratio_min),
    }
    reasons = [k for k, v in flags.items() if v]

    return {
        "hot_pixels": int(hot.sum()),
        "hot_share_of_water": round(share, 4),
        "ndci_mean_hot": round(float(np.nanmean(ndci[hot])), 4),
        "ndti_median_hot": round(float(np.nanmedian(t)), 4),
        "red_reflectance_median_hot": round(med_red, 4),
        "ndvi_median_hot": round(float(np.nanmedian(ndvi[hot])), 4),
        "share_low_turbidity": round(float((~turbid).mean()), 4),
        "share_high_turbidity": round(float(turbid.mean()), 4),
        "gradient_ratio_vs_water": round(grad_ratio, 3),
        "reliability": {**flags, "reliable": not reasons, "reasons": reasons},
        "hot": hot,
        "turbid_map": turbid_map,
    }


def classify(sigma, reliability, water_px, age_days, require_recent=False,
             min_water=MIN_WATER_PX, max_age_days=MAX_AGE_DAYS,
             baseline_reason=None):
    """Status for one observation: (status, reason_code).

    The order is part of the contract:

    * no water, no baseline, or (for a current report) no pass inside
      `max_age_days` -> insufficient, never normal;
    * an elevated signal the flags question -> review, never high;
    * high needs sigma >= 2.0 *and* a pass the reliability checks pass.
    """
    if not water_px or water_px < min_water:
        return "insufficient", "too_little_water"
    if require_recent and (age_days is None or age_days > max_age_days):
        return "insufficient", "no_recent_clear_pass"
    if sigma is None:
        return "insufficient", baseline_reason or "no_seasonal_baseline"
    if sigma >= 1.0 and not reliability.get("reliable", True):
        return "review", "elevated_but_unreliable"
    if sigma >= 2.0:
        return "high", "strong_signal"
    if sigma >= 1.0:
        return "review", "elevated_signal"
    return "normal", "within_normal_range"


HEADLINES = {
    "normal": "No unusual signal",
    "review": "Needs a closer look",
    "high": "Strong signal - investigate",
    "insufficient": "Not enough clear imagery",
}

# Plain language only. No index names, no sigma, no jargon: an officer reading
# the app has no way to interpret "NDCI 0.148" and should not have to.
EXPLANATIONS = {
    "within_normal_range": (
        "Water colour in the latest clear image is within the range this coast "
        "normally shows at this time of year."),
    "elevated_signal": (
        "Water colour is higher than usual for this coast. That may be algae, or "
        "suspended sediment and shallow water - one image cannot tell them "
        "apart, so the area needs a closer look."),
    "elevated_but_unreliable": (
        "The image shows an unusual colour pattern, but it is broad, smooth or "
        "faint, which is also what haze, shallow water and sediment look like. "
        "That is not reliable enough to treat as an unusual water condition."),
    "strong_signal": (
        "A strong colour signal, well above this coast's normal seasonal range, "
        "is present in the latest clear image. It is consistent with a potential "
        "bloom-like signal, which satellite imagery alone cannot confirm."),
    "too_little_water": (
        "Not enough open water was visible in the latest clear image to assess "
        "this area."),
    "no_recent_clear_pass": (
        "There is no recent clear satellite image of this area, so no "
        "assessment is possible. This is not the same as normal."),
    "no_seasonal_baseline": (
        "There is no baseline covering this time of year yet, so the image "
        "cannot be compared with this coast's normal conditions."),
    "baseline_out_of_season": (
        "The baseline for this area does not cover this time of year, so the "
        "image cannot be compared with this coast's normal conditions."),
    "baseline_too_thin": (
        "Too few clear images have been collected for this season to know what "
        "normal looks like here, so no assessment is possible yet."),
    "no_clear_pass_in_window": (
        "No clear satellite image of this area was found in the period "
        "requested, so no assessment is possible."),
    "no_pass_near_requested_date": (
        "No clear satellite image was found near the date requested, so no "
        "assessment is possible."),
}

ACTIONS = {
    "normal": ("No action needed. The area is screened again as new clear "
               "imagery becomes available."),
    "review": ("Review the image against local conditions, and arrange a water "
               "sample if the area is accessible."),
    "high": "Arrange a field check and a water sample as a priority.",
    "insufficient": ("No action. Nothing has been found - there is simply not "
                     "enough suitable imagery to assess the area."),
}

HISTORICAL_NOTE = ("Historical demonstration: a real observation from {date}, "
                   "reprocessed to show how the screening works. Not current "
                   "conditions.")
CURRENT_NOTE = "Current observation."


def cmd_diagnose(a):
    """Is a high NDCI pixel algae, or just bright turbid water?"""
    report = {}
    for name, bbox in resolve_aois(a.aoi).items():
        by_date = group_by_date(search(a.start, a.end, bbox, a.max_cloud))
        if not by_date:
            report[name] = {"error": "no scenes matched"}
            continue
        d = min(by_date, key=lambda k: min(
            (it.properties.get("eo:cloud_cover") or 100) for it in by_date[k]))
        bands = band_stack(by_date[d], bbox, a.res)
        rgb, ndci, water = indices_from(bands)
        stats = assess_pass(bands, ndci, water, a.ndci_min, a.ndti_min,
                            a.dark_red, a.broad_share, a.grad_ratio_min)
        if not stats["hot_pixels"]:
            report[name] = {"date": d.isoformat(), "hot_pixels": 0}
            continue

        hot = stats.pop("hot")
        turbid_map = stats.pop("turbid_map")
        reasons = stats["reliability"]["reasons"]

        report[name] = {"date": d.isoformat(), **stats,
                        "png": f"{a.out}_{name}.png"}

        cls = np.full(ndci.shape, np.nan)
        cls[water] = 0
        cls[hot & ~turbid_map] = 1   # elevated, low turbidity
        cls[hot & turbid_map] = 2    # elevated, high turbidity

        fig, ax = plt.subplots(1, 3, figsize=(17, 6))
        lo, hi = np.nanpercentile(rgb, (2, 98))
        ax[0].imshow(np.clip((rgb - lo) / max(hi - lo, 1e-6), 0, 1))
        ax[0].set_title(f"{name}: true colour  {d.isoformat()}")
        im = ax[1].imshow(np.ma.masked_invalid(ndci), cmap=_ndci_cmap(),
                          vmin=-0.15, vmax=0.35)
        ax[1].set_title("NDCI (chlorophyll proxy)")
        plt.colorbar(im, ax=ax[1], fraction=0.046)
        ax[2].imshow(cls, cmap="viridis", vmin=0, vmax=2)
        verdict = ("RELIABLE" if not reasons
                   else "UNRELIABLE: " + ", ".join(reasons))
        ax[2].set_title(f"0 water / 1 low-turbidity / 2 high-turbidity\n{verdict}",
                        fontsize=10)
        for a_ in ax:
            a_.set_xticks([]); a_.set_yticks([])
        fig.tight_layout()
        fig.savefig(report[name]["png"], dpi=130, bbox_inches="tight",
                    pad_inches=0.12)
        plt.close(fig)
        print(f"wrote {report[name]['png']}", file=sys.stderr)
    print(json.dumps(report, indent=2))


def load_baselines(paths):
    """Merge baseline JSON files into {site: entry}; entry keeps its file name."""
    merged = {}
    for p in paths or []:
        try:
            data = json.loads(Path(p).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            print(f"skip baseline {p}: {exc}", file=sys.stderr)
            continue
        for site, entry in data.items():
            if isinstance(entry, dict) and entry.get("seasonal_mean") is not None:
                merged[site] = {**entry, "baseline_file": str(p)}
    return merged


def pick_date(by_date, as_of, slack=10):
    """Newest clear pass, or the one nearest `as_of` within `slack` days."""
    if not by_date:
        return None
    if not as_of:
        return max(by_date)
    target = date.fromisoformat(as_of)
    near = [d for d in by_date if abs((d - target).days) <= slack]
    return min(near, key=lambda d: (abs((d - target).days), d)) if near else None


def baseline_problem(entry, d):
    """Why this baseline cannot score a pass, or None when it can.

    A baseline built from three passes, or from June when the pass is in
    December, is not a comparison. Both cases must fail closed.
    """
    if not entry or entry.get("seasonal_mean") is None or not entry.get("noise_floor_std"):
        return "no_seasonal_baseline"
    if int(entry.get("passes_used") or 0) < MIN_BASELINE_PASSES:
        return "baseline_too_thin"
    months = set()
    for p in entry.get("passes", []):
        try:
            months.add(date.fromisoformat(p["date"]).month)
        except (KeyError, TypeError, ValueError):
            continue
    # One month of tolerance at each edge: a 1 December pass is the same season
    # as a September-November baseline, a June pass is not.
    gap = min(min(abs(d.month - m), 12 - abs(d.month - m)) for m in months) if months else 0
    if gap > 1:
        return "baseline_out_of_season"
    return None


def sigma_for(entry, d, mean):
    """A pass's anomaly in noise-floor units, taken from the baseline if listed.

    Whether the baseline is usable at all (season, size) is `baseline_problem`'s
    job; callers must run that first.
    """
    if not entry:
        return None
    for p in entry.get("passes", []):
        if p.get("date") == d.isoformat() and p.get("sigma") is not None:
            return float(p["sigma"])

    sm, nf = entry.get("seasonal_mean"), entry.get("noise_floor_std")
    if mean is None or sm is None or not nf:
        return None
    return round((mean - sm) / nf, 2)


def _card_png(rgb, ndci, d, name, path):
    """The image the app shows: what the eye sees, and where the colour is high."""
    fig, ax = plt.subplots(1, 2, figsize=(10, 5), constrained_layout=True)
    lo, hi = np.nanpercentile(rgb, (2, 98))
    ax[0].imshow(np.clip((rgb - lo) / max(hi - lo, 1e-6), 0, 1))
    ax[0].set_title(f"{name} - {d.isoformat()}")
    im = ax[1].imshow(np.ma.masked_invalid(ndci), cmap=_ndci_cmap(),
                      vmin=-0.15, vmax=0.35)
    ax[1].set_title("Same image, water colour emphasised")
    fig.colorbar(im, ax=ax[1], fraction=0.046)
    for x in ax:
        x.set_xticks([])
        x.set_yticks([])
    fig.savefig(path, dpi=100, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)


def cmd_report(a):
    """One JSON contract + one card image per site, for the web app to render.

    Everything a screen needs is decided here: status, headline, explanation,
    action, and whether the observation is current or a historical replay.
    """
    baselines = load_baselines(a.baseline)
    if a.site:
        unknown = set(a.site) - set(SITES)
        if unknown:
            raise SystemExit(f"unknown site(s): {', '.join(sorted(unknown))}")
    sites = {k: v for k, v in SITES.items() if not a.site or k in a.site}

    out_dir = Path(a.out_dir)
    (out_dir / "img").mkdir(parents=True, exist_ok=True)
    today = date.fromisoformat(a.today) if a.today else date.today()

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window": {"start": a.start, "end": a.end},
        "mode_requested": a.mode,
        "sites": {},
    }

    for key, spec in sites.items():
        by_date = group_by_date(search(a.start, a.end, spec["bbox"], a.max_cloud))
        d = pick_date(by_date, a.as_of)
        base = {
            "id": key,
            "name": spec["name"],
            "role": spec["role"],
            "lat": spec["lat"],
            "lon": spec["lon"],
            "note": spec.get("note"),
            "clear_dates_in_window": len(by_date),
        }

        if d is None:
            reason = ("no_clear_pass_in_window" if not by_date
                      else "no_pass_near_requested_date")
            out["sites"][key] = {
                **base,
                "data_mode": "unavailable",
                "data_mode_note": None,
                "observed_at": None,
                "age_days": None,
                "status": "insufficient",
                "status_reason": reason,
                "headline": HEADLINES["insufficient"],
                "explanation": EXPLANATIONS[reason],
                "action": ACTIONS["insufficient"],
                "image": None,
                "diagnostics": {},
            }
            print(f"{key}: insufficient ({reason})", file=sys.stderr)
            continue

        items = by_date[d]
        bands = band_stack(items, spec["bbox"], a.res)
        rgb, ndci, water = indices_from(bands)
        stats = summarise(ndci)
        assessed = assess_pass(bands, ndci, water)
        assessed.pop("hot")
        assessed.pop("turbid_map")

        entry = baselines.get(key) or {}
        problem = baseline_problem(entry, d)
        sigma = None if problem else sigma_for(entry, d, stats.get("ndci_mean"))
        age = (today - d).days
        mode = (a.mode if a.mode != "auto"
                else ("historical" if age > a.max_age_days else "current"))
        status, reason = classify(
            sigma, assessed["reliability"], stats.get("water_px"), age,
            require_recent=(mode == "current"), baseline_reason=problem)

        img_name = f"{key}_{d.isoformat()}.png"
        _card_png(rgb, ndci, d, spec["name"], out_dir / "img" / img_name)

        out["sites"][key] = {
            **base,
            "data_mode": mode,
            "data_mode_note": (HISTORICAL_NOTE.format(date=d.strftime("%d %b %Y"))
                               if mode == "historical" else CURRENT_NOTE),
            "observed_at": d.isoformat(),
            "age_days": age,
            "status": status,
            "status_reason": reason,
            "headline": HEADLINES[status],
            "explanation": EXPLANATIONS[reason],
            "action": ACTIONS[status],
            "image": f"img/{img_name}",
            "diagnostics": {
                "sigma": sigma,
                "ndci_mean": stats.get("ndci_mean"),
                "ndci_p95": stats.get("ndci_p95"),
                "frac_above_0.10": stats.get("frac_above_0.10"),
                "water_px": stats.get("water_px"),
                "reliability": assessed["reliability"],
                "hot_pixels": assessed["hot_pixels"],
                "seasonal_mean": entry.get("seasonal_mean"),
                "noise_floor_std": entry.get("noise_floor_std"),
                "baseline_file": entry.get("baseline_file"),
                "tiles": sorted({it.id.split("_")[1] for it in items
                                 if "_" in it.id}),
                "items": [it.id for it in items],
            },
        }
        print(f"{key}: {status} ({reason}) {d.isoformat()}", file=sys.stderr)

    # Counts for the home screen, so the browser does not invent its own
    # definition of "overall status".
    all_sites = list(out["sites"].values())
    monitored = [s for s in all_sites if s["role"] == "monitored"]
    out["summary"] = {
        "monitored_total": len(monitored),
        "monitored_status": {
            st: sum(1 for s in monitored if s["status"] == st)
            for st in ("normal", "review", "high", "insufficient")
        },
        "attention": [s["id"] for s in all_sites
                      if s["status"] in ("review", "high")],
        "historical": [s["id"] for s in all_sites
                       if s["data_mode"] == "historical"],
        "unavailable": [s["id"] for s in all_sites
                        if s["data_mode"] == "unavailable"],
        "latest_observation": max(
            (s["observed_at"] for s in all_sites if s["observed_at"]), default=None),
    }

    path = out_dir / "sites.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {path}", file=sys.stderr)
    print(json.dumps({k: v["status"] for k, v in out["sites"].items()}, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("probe", "baseline", "diagnose"):
        s = sub.add_parser(name)
        s.add_argument("--aoi", action="append", metavar="NAME:W,S,E,N")
        s.add_argument("--start", required=True)
        s.add_argument("--end", required=True)
        s.add_argument("--out", default=name, help="filename prefix")
        s.add_argument("--res", type=float, default=DEFAULT_RES)
        s.add_argument("--max-cloud", type=float,
                       default=MAX_CLOUD if name == "probe" else 20.0)
        if name == "baseline":
            s.add_argument("--max-scenes", type=int, default=15)
            s.add_argument("--min-obs", type=int, default=2)
        if name == "diagnose":
            s.add_argument("--ndci-min", type=float, default=0.10,
                           help="what counts as an elevated-chlorophyll pixel")
            s.add_argument("--ndti-min", type=float, default=0.10,
                           help="NDTI above this is treated as turbid/bright water")
            s.add_argument("--dark-red", type=float, default=0.03,
                           help="median red reflectance below this = ratio of tiny numbers")
            s.add_argument("--broad-share", type=float, default=0.25,
                           help="flagged share of water above this = broad field")
            s.add_argument("--grad-ratio-min", type=float, default=1.2,
                           help="flagged gradient / water gradient below this = too smooth")

    r = sub.add_parser("report", help="write sites.json + card images for the app")
    r.add_argument("--start", required=True)
    r.add_argument("--end", required=True)
    r.add_argument("--site", action="append", metavar="NAME",
                   help="limit to one of: " + ", ".join(SITES))
    r.add_argument("--baseline", action="append", metavar="JSON",
                   help="baseline JSON to take seasonal mean/std from (repeatable)")
    r.add_argument("--as-of", help="pick the clear pass nearest this date")
    r.add_argument("--mode", choices=("auto", "current", "historical"),
                   default="auto",
                   help="auto labels anything older than --max-age-days as historical")
    r.add_argument("--max-age-days", type=int, default=MAX_AGE_DAYS)
    r.add_argument("--max-cloud", type=float, default=20.0)
    r.add_argument("--res", type=float, default=DEFAULT_RES)
    r.add_argument("--out-dir", default="data")
    r.add_argument("--today", help="treat this date as today (for testing)")

    a = p.parse_args()
    {"probe": cmd_probe, "baseline": cmd_baseline, "diagnose": cmd_diagnose,
     "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
