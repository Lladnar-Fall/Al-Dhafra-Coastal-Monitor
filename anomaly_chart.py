#!/usr/bin/env python3
"""One slide panel: the strongest pass at each site-season, plotted as an
anomaly against that site-season's own mean, in units of its noise floor.

Reads the JSONs already on disk; no network. The 2-sigma line is drawn so the
plants/channel separation is visible rather than asserted.
"""

import json
import statistics as st

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

PLANT = "#64748b"
CHANNEL = "#d9480f"


def sigma(pass_, season, fallback_means):
    """Prefer bloom_watch's own `passes[].sigma`; recompute only for JSONs
    written before baseline emitted it."""
    if pass_.get("sigma") is not None:
        return pass_["sigma"]
    mu = season.get("seasonal_mean")
    if mu is None:
        mu = st.mean(fallback_means)
    return (pass_["mean"] - mu) / season["noise_floor_std"]


def summarise(path, season):
    data = json.load(open(path))
    rows = []
    for site, d in data.items():
        passes = [p for p in d["passes"] if p["mean"] is not None]
        best = max(passes, key=lambda p: p["mean"])
        rows.append(
            dict(label=f"{site.capitalize()}\n{season}",
                 z=sigma(best, d, [p["mean"] for p in passes]),
                 mean=best["mean"], group="plant")
        )
    return rows


rows = summarise("b2024.json", "2024") + summarise("b2022.json", "2022")

msc = json.load(open("msc2022.json"))["mussafah"]
means = [p["mean"] for p in msc["passes"] if p["mean"] is not None]
for p in sorted(msc["passes"], key=lambda p: -p["mean"])[:2]:
    rows.append(dict(label=f"Mussafah\n2022 {p['date'][5:]}",
                     z=sigma(p, msc, means), mean=p["mean"], group="channel"))

labels = [r["label"] for r in rows]
values = [r["z"] for r in rows]
colors = [CHANNEL if r["group"] == "channel" else PLANT for r in rows]

fig, ax = plt.subplots(figsize=(10, 5.2))
bars = ax.bar(range(len(rows)), values, color=colors, width=0.62,
              edgecolor="none", zorder=3)

ax.axhline(2.0, color="#b91c1c", lw=1.4, ls=(0, (5, 4)), zorder=4)
ax.text(len(rows) - 0.42, 2.06, "2σ", color="#b91c1c", fontsize=13,
        fontweight="bold", ha="right", va="bottom")

for b, r in zip(bars, rows):
    ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.05,
            f"{b.get_height():.1f}σ", ha="center", va="bottom",
            fontsize=12.5, fontweight="bold")

ax.set_xticks(range(len(rows)))
ax.set_xticklabels(labels, fontsize=11.5)
ax.set_ylabel("Strongest pass, σ above that season's mean", fontsize=12.5)
ax.set_ylim(0, 2.65)
ax.set_xlim(-0.6, len(rows) - 0.4)
ax.grid(axis="y", color="#e5e7eb", lw=0.9, zorder=0)
ax.set_axisbelow(True)
for side in ("top", "right"):
    ax.spines[side].set_visible(False)

ax.set_title("Two passes in the channel clear 2σ; no plant season does",
             fontsize=14.5, fontweight="bold", pad=14, loc="left")

fig.text(0.006, -0.02,
         "Sentinel-2 L2A NDCI, Jul–Sep windows. Anomaly = (pass mean − seasonal mean) / noise floor "
         "(std of per-pass means).\nGrey: open-coast plants (controls). Orange: Mussafah South Channel "
         "(calibration site).",
         fontsize=9.5, color="#4b5563", ha="left", va="top")

fig.tight_layout()
fig.savefig("anomaly_by_site.png", dpi=200, bbox_inches="tight", pad_inches=0.2)
print("wrote anomaly_by_site.png")
