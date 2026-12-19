#!/usr/bin/env python3
"""build_page.py -- build index.html from site_template.html and bloom_data.json.

  python3 build_page.py

Does three things at build time:

1. Keeps the embedded data small: when the JSON would push the page over the
   size budget, the per-pass grids (NDCI, class mask, seasonal median and the
   true-colour image) are reduced by a block size of 2. Pass numbers (means,
   sigma, hot share, cloud cover, flags, dates) are not changed.
2. Writes the first-view numbers, cards, checks, alert and evidence table into
   the HTML itself, so they are visible before any script runs and without it.
3. Leaves the `null /*__BLOOM_DATA__*/` placeholder in the template as the one
   injection point for the embedded JSON.

bloom_data.json is only read, never written.
"""
import argparse
import base64
import html
import io
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).parent
NODATA = -32768
DATA_BUDGET = 4_600_000  # characters of embedded JSON (page total stays under ~5 MB)

CHK = {
    "dark_water": ("Water brightness",
                   "The water is too dark to read a reliable signal."),
    "broad_field": ("Patch size",
                    "Too much of the water is elevated at once, which often means haze or a plume."),
    "smooth_field": ("Patch edge",
                     "The elevated area has no clear edge, so it may be a haze artefact."),
}
VIEWS = [("sat", "True Color"), ("chg", "Unusual areas")]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


# ---------------------------------------------------------------- formatting

def to_fixed(x, n):
    """Match JS Number.toFixed for the numbers shown on the page."""
    x = float(x)
    quant = Decimal(1).scaleb(-n)
    d = Decimal(repr(abs(x))).quantize(quant, rounding=ROUND_HALF_UP)
    if d == 0:
        return "0" if n == 0 else "0." + "0" * n
    s = format(d, "f")
    return ("-" if x < 0 else "") + s


def js_num(x):
    """Short JS-like number string for CSS values (e.g. 16.84)."""
    s = ("%.4f" % float(x)).rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def fmt_date(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def esc(s, quote=False):
    return html.escape(str(s), quote=quote)


# ---------------------------------------------------------------- page logic (same rules as the script in the template)

def site_key(s):
    ident = s.get("id") or ""
    name = s.get("name") or ""
    for key in ("mirfa", "shuweihat", "mussafah"):
        if key in ident.lower() or key in name.lower():
            return key
    return None


def site_role(s):
    k = site_key(s)
    if k == "mussafah":
        return "Calibration site"
    if k:
        return "Al Dhafra intake"
    return ""


def assess(p):
    s = p.get("sigma")
    r = p.get("reasons") or []
    if p.get("mean") is None or (p.get("water_px") or 0) < 1500:
        return ("Insufficient Data", "Too little clear water in this pass to read.", "warn",
                "Wait for the next clear pass.")
    if r:
        return ("Insufficient Data",
                "Quality checks failed (" + ", ".join(CHK[k][0].lower() for k in r) +
                "). Do not judge from this scene alone.", "warn",
                "Look at the next clear pass and any on-site record. Do not act on this scene alone.")
    if s is not None and s >= 2:
        return ("High Concern", "Well above this site’s normal season. Quality checks passed.", "hi",
                "Take a water sample near the intake and ask EAD’s marine water quality team if an incident is open.")
    if s is not None and s >= 1:
        return ("Needs Review", "Above the season’s usual level, but within normal pass-to-pass change.", "mid",
                "Compare with the next clear pass and the intake’s own water readings.")
    return ("Normal", "In line with this site’s normal season.", "lo", "No action needed.")


def fmt_mean(p):
    return "n/a" if p.get("mean") is None else to_fixed(p["mean"], 3)


def fmt_swing(p):
    s = p.get("sigma")
    if s is None:
        return "n/a"
    return ("+" if s >= 0 else "") + to_fixed(s, 1)


def swing_words(p):
    s = p.get("sigma")
    if s is None:
        return "n/a"
    if abs(s) < 0.05:
        return "level with normal"
    return f"{to_fixed(abs(s), 1)} swings {'above' if s > 0 else 'below'} normal"


def fmt_hot(p):
    h = p.get("hot_share")
    return "n/a" if h is None else to_fixed(h * 100, 0) + "%"


def checks_text(p):
    r = p.get("reasons") or []
    return "Failed: " + ", ".join(CHK[k][0] if k in CHK else k for k in r) if r else "Passed"


def hist_label(p):
    if not p or not p.get("date"):
        return ""
    return "Historical backtest" if p["date"] < "2026-01-01" else "Current window"


def signal_type(p, cls_bytes):
    n2 = n3 = 0
    for v in cls_bytes:
        if v == 2:
            n2 += 1
        elif v == 3:
            n3 += 1
    if not n2 and not n3:
        return "No elevated patch"
    return "High-turbidity (sediment/sand)" if n3 > n2 else "Low-turbidity (pigment-like)"


def pick_selection(data):
    sites = data["sites"]
    for s in sites:
        passes = s.get("passes") or []
        if passes and passes[-1]["date"] >= "2026-01-01":
            return s, passes[-1]
    s = sites[0]
    return s, s["passes"][-1]


# ---------------------------------------------------------------- grid reduction

def _shrink_i16(b64, w, h, f):
    a = np.frombuffer(base64.b64decode(b64), dtype="<i2").reshape(h, w)
    nh, nw = h // f, w // f
    a = a[:nh * f, :nw * f].reshape(nh, f, nw, f)
    valid = a != NODATA
    cnt = valid.sum(axis=(1, 3))
    total = np.where(valid, a.astype(np.float32), 0).sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(cnt > 0, total / np.maximum(cnt, 1), NODATA)
    out = np.where(cnt > 0, np.round(mean), NODATA).astype("<i2")
    return base64.b64encode(out.tobytes()).decode(), nw, nh


def _shrink_cls(b64, w, h, f):
    c = np.frombuffer(base64.b64decode(b64), dtype=np.uint8).reshape(h, w)
    nh, nw = h // f, w // f
    c = c[:nh * f, :nw * f].reshape(nh, f, nw, f)
    counts = np.stack([(c == k).sum(axis=(1, 3)) for k in range(4)], axis=0)
    out = (3 - np.argmax(counts[::-1], axis=0)).astype(np.uint8)  # majority, ties favour the higher class
    return base64.b64encode(out.tobytes()).decode(), nw, nh


def _shrink_rgb(uri, w, h, f):
    raw = base64.b64decode(uri.split(",", 1)[1])
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    nw, nh = max(1, w // f), max(1, h // f)
    im = im.resize((nw, nh), Image.BOX)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def downsample_site(site, f):
    s = json.loads(json.dumps(site))
    w, h = s["w"], s["h"]
    s["median"], nw, nh = _shrink_i16(s["median"], w, h, f)
    s["w"], s["h"] = nw, nh
    for p in s["passes"]:
        f_p = min(f, w, h)
        p["ndci"], _, _ = _shrink_i16(p["ndci"], w, h, f_p)
        p["cls"], _, _ = _shrink_cls(p["cls"], w, h, f_p)
        p["rgb"] = _shrink_rgb(p["rgb"], w, h, f_p)
    return s


def slim_data(data, budget=DATA_BUDGET):
    work = json.loads(json.dumps(data))
    factor = 1
    while len(json.dumps(work, separators=(",", ":"))) > budget and factor < 16:
        factor *= 2
        work["sites"] = [downsample_site(s, 2) if s["w"] >= 4 and s["h"] >= 4 else s
                         for s in work["sites"]]
    return work, factor


# ---------------------------------------------------------------- build-time HTML fragments

def _stats_html(site, p, cls_bytes):
    sg = fmt_swing(p)
    st = signal_type(p, cls_bytes)
    cloud = "n/a" if p.get("cloud") is None else js_num(p["cloud"]) + "%"
    return (
        f"<dt>Average signal</dt><dd>{fmt_mean(p)}</dd>"
        f"<dt>Vs normal season</dt><dd>{'n/a' if sg == 'n/a' else sg + ' swings'}</dd>"
        f"<dt>Elevated water</dt><dd>{fmt_hot(p)}</dd>"
        f"<dt>Signal type</dt><dd class=\"signal-type\">{st}</dd>"
        f"<dt>Cloud cover</dt><dd>{cloud}</dd>"
        f"<dt>Normal swing</dt><dd>{to_fixed(site['noise_floor'], 3)}</dd>"
    )


def _checks_html(p):
    flags = p.get("flags") or {}
    out = []
    for k, (label, why) in CHK.items():
        failed = bool(flags.get(k))
        out.append(
            f"<li class=\"{'fail' if failed else 'ok'}\"><b>{'Failed' if failed else 'Passed'}</b>"
            f"<span>{esc(label)}{': ' + esc(why) if failed else ''}</span></li>"
        )
    return "".join(out)


def _alert_text(site, p, label, why, act):
    return (
        "To: duty engineer (example)\n"
        f"Subject: {label}, {site['name']}, {p['date']}\n\n"
        f"{fmt_hot(p)} of clear water is above the threshold. {why}\n\n"
        f"Action: {act}\n\n"
        "Mock briefing. Nothing is sent."
    )


def _sites_html(data, sel_site):
    return "".join(
        f"<button data-s=\"{esc(s['id'], True)}\" class=\"{'on' if s is sel_site else ''}\">{esc(s['name'])}"
        f"<small>{esc(site_role(s))}</small>"
        f"<small>{esc(s['start'][:7])} to {esc(s['end'][:7])}</small></button>"
        for s in data["sites"]
    )


def _timeline_html(site, sel_pass):
    out = []
    for i, p in enumerate(site["passes"]):
        sg = 0 if p.get("sigma") is None else p["sigma"]
        h = 8 + min(4, max(0, sg + 1.5)) * 13
        failed = bool(p.get("reasons"))
        out.append(
            f"<button data-i=\"{i}\" class=\"{'on' if p is sel_pass else ''} {'flag' if failed else ''}\" "
            f"aria-label=\"Pass {esc(p['date'], True)}{', quality checks failed' if failed else ''}\""
            f"{' title=\"Quality checks failed\"' if failed else ''}>"
            f"<i style=\"--h:{js_num(h)}px\"></i>{esc(p['date'][5:])}"
            f"{'<span class=\"tl-fail\" aria-hidden=\"true\">!</span>' if failed else ''}</button>"
        )
    return "".join(out)


def _views_html():
    return "".join(
        f"<button data-v=\"{k}\" class=\"{'on' if k == 'sat' else ''}\">{l}</button>" for k, l in VIEWS
    )


def _stat_cards_html(data):
    out = []
    for s in data["sites"]:
        lp = s["passes"][-1]
        a = assess(lp)
        out.append(
            f"<div class=\"stat\"><p class=\"stat-num\"><b>{fmt_hot(lp)}</b><span>elevated water</span></p>"
            f"<p class=\"stat-name\">{esc(s['name'])}</p>"
            f"<p class=\"stat-meta\">Pass {esc(lp['date'])}</p>"
            f"<p class=\"stat-meta\">{a[0]} · {swing_words(lp)}</p></div>"
        )
    return "".join(out)


def _plain_words_html(data):
    out = [
        '<div class="card"><strong>Calibration benchmark (external reference)</strong><p>In 2022–24, '
        'Mirfa and Shuweihat show no confirmed bloom events. Mussafah (12 of EAD’s 14 algal bloom incidents in 2022) '
        'shows a steady algae-like signal (+2.0 to +2.1 swings).</p></div>'
    ]
    for s in data["sites"]:
        cands = [p for p in s["passes"] if p.get("sigma") is not None]
        cand = sorted(cands, key=lambda p: p["sigma"], reverse=True)[0] if cands else (s["passes"][-1] if s["passes"] else None)
        if not cand:
            out.append(f'<div class="card"><strong>{esc(s["name"])}</strong><p>No readable pass.</p></div>')
            continue
        out.append(
            f'<div class="card"><strong>{esc(s["name"])}</strong><p>Strongest pass {esc(cand["date"])}: '
            f'{assess(cand)[0]}, {swing_words(cand)}.</p></div>'
        )
    return "".join(out)


def _evidence_html(data, sel_site, sel_pass):
    rows = []
    for s in data["sites"]:
        for pi, p in enumerate(s["passes"]):
            a = assess(p)
            sel = " sel" if (s is sel_site and p is sel_pass) else ""
            rows.append(
                f"<tr data-s=\"{esc(s['id'], True)}\" data-i=\"{pi}\" class=\"{sel}\"><td>{esc(p['date'])}</td>"
                f"<td>{esc(s['name'])}</td><td>{fmt_mean(p)}</td><td>{fmt_swing(p)}</td><td>{fmt_hot(p)}</td>"
                f"<td class=\"verdict-{a[2]}\">{a[0]}</td></tr>"
            )
    return "".join(rows)


def _problem_stats(data):
    return " · ".join(f"{s['name']} · {len(s['passes'])} passes" for s in data["sites"])


def build_html(template, data, budget=DATA_BUDGET):
    """Inject the slimmed data and build-time numbers into the template."""
    slim, factor = slim_data(data, budget)
    sel_site, sel_pass = pick_selection(slim)
    a = assess(sel_pass)
    cls_bytes = base64.b64decode(sel_pass["cls"])
    hist = hist_label(sel_pass)

    tokens = {
        "navDate": esc(sel_pass["date"]),
        "navVerdict": esc(a[0]),
        "liveWhen": esc(sel_pass["date"]),
        "liveSite": esc(sel_site["name"]),
        "liveVerdict": esc(a[0]),
        "liveHist": esc(hist),
        "liveSwing": esc(swing_words(sel_pass)),
        "liveChecks": esc(checks_text(sel_pass)),
        "when": f"{esc(sel_site['name'])}, {fmt_date(sel_pass['date'])}",
        "whenHist": esc(hist),
        "verdict": esc(a[0]),
        "why": esc(a[1]),
        "stats": _stats_html(sel_site, sel_pass, cls_bytes),
        "checks": _checks_html(sel_pass),
        "alert": esc(_alert_text(sel_site, sel_pass, a[0], a[1], a[3])),
        "problemStats": esc(_problem_stats(slim)),
        "statGrid": _stat_cards_html(slim),
        "plainWords": _plain_words_html(slim),
        "evidenceBody": _evidence_html(slim, sel_site, sel_pass),
        "sites": _sites_html(slim, sel_site),
        "tl": _timeline_html(sel_site, sel_pass),
        "views": _views_html(),
    }

    out = template
    for name, val in tokens.items():
        marker = f"<!--SSR:{name}-->"
        if out.count(marker) != 1:
            raise SystemExit(f"template: expected exactly one {marker}, found {out.count(marker)}")
        out = out.replace(marker, val)

    tag_repl = {
        '<p id="verdict">': f'<p id="verdict" class="{a[2]}">',
        '<span class="ns-badge" id="navVerdict">': f'<span class="ns-badge {a[2]}" id="navVerdict">',
        '<span class="lr-verdict" id="liveVerdict">': f'<span class="lr-verdict {a[2]}" id="liveVerdict">',
        '<span id="liveChecks" class="lr-checks">': '<span id="liveChecks" class="lr-checks ' + ('fail' if sel_pass.get("reasons") else 'ok') + '">',
        '<span id="liveHist" class="hist-badge" hidden>': '<span id="liveHist" class="hist-badge">',
        '<span id="whenHist" class="hist-badge" hidden>': '<span id="whenHist" class="hist-badge">',
        '<img id="passImg" alt=': f'<img id="passImg" src="{sel_pass["rgb"]}" alt=',
    }
    for old, new in tag_repl.items():
        if out.count(old) != 1:
            raise SystemExit(f"template: expected exactly one {old!r}, found {out.count(old)}")
        out = out.replace(old, new)

    placeholder = "null /*__BLOOM_DATA__*/"
    if out.count(placeholder) != 1:
        raise SystemExit(f"template: expected one data placeholder, found {out.count(placeholder)}")
    out = out.replace(placeholder, json.dumps(slim, separators=(",", ":")))
    return out, {"grid_factor": factor, "embedded_chars": len(json.dumps(slim, separators=(",", ":"))),
                 "html_chars": len(out), "sites": [(s["id"], s["w"], s["h"]) for s in slim["sites"]]}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default=str(HERE / "bloom_data.json"))
    p.add_argument("--tpl", default=str(HERE / "site_template.html"))
    p.add_argument("--out", default=str(HERE / "index.html"))
    p.add_argument("--budget", type=int, default=DATA_BUDGET)
    a = p.parse_args()
    data = json.loads(Path(a.data).read_text(encoding="utf-8"))
    tpl = Path(a.tpl).read_text(encoding="utf-8")
    before = len(json.dumps(data, separators=(",", ":")))
    out, info = build_html(tpl, data, a.budget)
    Path(a.out).write_text(out, encoding="utf-8")
    print(f"embedded data {before:,} -> {info['embedded_chars']:,} chars (grid /{info['grid_factor']}); "
          f"wrote {a.out} ({info['html_chars']:,} chars)")
    print("grids:", ", ".join(f"{i} {w}x{h}" for i, w, h in info["sites"]))


if __name__ == "__main__":
    main()
