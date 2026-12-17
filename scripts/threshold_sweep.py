"""Offensive-model threshold trade-off on DEV data only. PROPOSES thresholds; applies nothing.

Selection rule (fixed before looking at the sweep):
  maximise the share of dev comments auto-decided (pooled Tamil + English dev), subject to,
  separately for Tamil/Tanglish dev AND for English dev:
    - OFFENSIVE precision among auto-flagged comments (p >= high)  >= 0.80
    - wrongly cleared = genuinely offensive comments with p <= low,
      divided by ALL genuinely offensive comments in that language's dev set  <= 10%
  Ties: lower pooled wrongly-cleared share, then higher pooled precision.
  If no pair satisfies both limits for both languages, nothing is proposed and the current
  thresholds stay. Per-language optima are reported for information only: they cannot be
  deployed without a language router (DEBT #19).

The rule itself lives in tune_thresholds.py (select_offensive), which applies it.
Outputs (backend/ml/thresholds.json is NOT modified here):
  docs/img/threshold_tradeoff.png, ML_RESULTS.md §10, data/processed/threshold_sweep.json
Run from the repo root:  py -X utf8 scripts/threshold_sweep.py
"""
import json
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ml_data import PROCESSED, ROOT  # noqa: E402
from tune_thresholds import (GRID, LANGS, THRESHOLDS, TARGETS, offensive_all, offensive_dev,  # noqa: E402
                             offensive_ok, select_offensive)

PRECISION_MIN, MISSED_MAX = TARGETS["offensive"]["precision"], TARGETS["offensive"]["max_missed"]
# Reference palette slots 1-3 (validated all-pairs, light mode); text inks from the same palette.
COLORS = {"Overall": "#257de0", "Tamil/Tanglish": "#f47230", "English": "#00b894"}
TEXT, TEXT2, GRIDC = "#191919", "#666666", "#e6e6e6"
CHART = ROOT / "docs" / "img" / "threshold_tradeoff.png"
all_metrics, ok = offensive_all, offensive_ok


def best_pair(p, y, lang, must_pass: list[str], objective: str = "Overall"):
    return select_offensive(p, y, lang, must_pass, objective)


def plot(p, y, lang, low, high, current):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": TEXT,
                         "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2})
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), constrained_layout=True)
    highs = GRID[(GRID > low) & (GRID >= 0.5)]
    lows = GRID[GRID < high]
    panels = [
        (axes[0], highs, lambda t: (low, t), "precision", "OFFENSIVE precision (auto-flagged)",
         f"Vary high (low fixed at {low})", PRECISION_MIN, "≥ 0.80 required"),
        (axes[1], highs, lambda t: (low, t), "recall", "Share of offensive comments auto-flagged",
         f"Vary high (low fixed at {low})", None, None),
        (axes[2], lows, lambda t: (t, high), "missed", "Offensive comments wrongly cleared as safe",
         f"Vary low (high fixed at {high})", MISSED_MAX, "≤ 10% allowed"),
    ]
    for ax, ts, pair, key, ylabel, title, ref, ref_lbl in panels:
        for l in LANGS:
            pts = [all_metrics(p, y, lang, *pair(t), )[l] for t in ts]
            xs = [100 * m["auto"] for m in pts]
            ys = [m[key] * (100 if key == "missed" else 1) for m in pts]
            ax.plot(xs, ys, color=COLORS[l], lw=2, label=l, solid_capstyle="round")
            sel = all_metrics(p, y, lang, low, high)[l]
            ax.plot(100 * sel["auto"], sel[key] * (100 if key == "missed" else 1), "o", ms=8,
                    color=COLORS[l], mec="white", mew=2, zorder=5)
            if key != "missed":  # right panel: end labels collide; the shared legend names the lines
                ax.annotate(l, (xs[-1], ys[-1]), xytext=(4, 0),
                            textcoords="offset points", fontsize=8.5, color=TEXT, va="center")
        if ref is not None:
            r = ref * (100 if key == "missed" else 1)
            ax.axhline(r, color=TEXT2, lw=1, ls=(0, (4, 3)), zorder=1)
            ax.annotate(ref_lbl, (0.01, r), xycoords=("axes fraction", "data"), xytext=(0, 4),
                        textcoords="offset points", fontsize=8.5, color=TEXT2)
        ax.set_title(title, fontsize=10.5, color=TEXT, loc="left")
        ax.set_xlabel("Comments auto-decided (%)")
        ax.set_ylabel(ylabel + (" (%)" if key == "missed" else ""))
        ax.grid(color=GRIDC, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(GRIDC)
    axes[0].legend(frameon=False, fontsize=9, loc="lower left")
    fig.suptitle(f"Offensive-model thresholds on dev data (dots = selected low {low} / high {high}; "
                 "previous 0.17 / 0.87)", fontsize=11, color=TEXT, x=0.01, ha="left")
    CHART.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(CHART, dpi=150, facecolor="white")


def row(name, m):
    return (f"| {name} | {m['n']} | {m['auto']:.1%} | {m['flagged']} | {m['precision']:.3f} | {m['recall']:.1%} | "
            f"{m['missed']:.1%} | {'yes' if ok(m) else '**no**'} |")


def table(title, mm):
    return "\n".join([f"**{title}**", "",
                      "| Dev set | n | Auto-decided | Auto-flagged | Precision | Offensive auto-flagged | "
                      "Wrongly cleared | Meets both limits |", "|---|---|---|---|---|---|---|---|",
                      *[row(l, mm[l]) for l in LANGS], ""])


def sweep_table(p, y, lang, pairs, label):
    lines = [f"| {label} | " + " | ".join(f"{l} auto / prec / flagged / cleared" for l in LANGS) + " |",
             "|---|" + "---|" * len(LANGS)]
    for lo, hi in pairs:
        m = all_metrics(p, y, lang, lo, hi)
        lines.append(f"| {lo} / {hi} | " + " | ".join(
            f"{m[l]['auto']:.0%} / {m[l]['precision']:.2f} / {m[l]['recall']:.0%} / {m[l]['missed']:.1%}"
            for l in LANGS) + " |")
    return "\n".join(lines)


def main():
    p, y, lang = offensive_dev()
    current_th = json.loads(THRESHOLDS.read_text(encoding="utf-8"))["offensive"]
    current = (current_th["low"], current_th["high"])
    cur = all_metrics(p, y, lang, *current)

    shared = best_pair(p, y, lang, ["Tamil/Tanglish", "English"])
    per_lang = {l: best_pair(p, y, lang, [l], objective=l) for l in ("Tamil/Tanglish", "English")}

    if shared:
        low, high, prop = shared
        status = "applied in `thresholds.json`" if (low, high) == current else "proposed, not yet applied"
        verdict = (f"A shared pair meets both limits for **both** languages: **low {low} / high {high}** "
                   f"({status}).")
    else:
        low, high, prop = *current, cur
        verdict = ("**No shared pair meets both limits for both languages.** Current thresholds are kept.")
    plot(p, y, lang, low, high, current)

    per_lang_lines = []
    for l, r in per_lang.items():
        if r is None:
            per_lang_lines.append(f"- {l}: **no** pair meets both limits; current thresholds would be kept.")
        else:
            per_lang_lines.append(f"- {l} alone: low {r[0]} / high {r[1]} → {l} auto-decided {r[2][l]['auto']:.1%} "
                                  f"(precision {r[2][l]['precision']:.3f}, wrongly cleared {r[2][l]['missed']:.1%}).")

    highs = [round(h, 2) for h in np.arange(0.70, 0.96, 0.05)]
    lows = [round(v, 2) for v in np.arange(0.05, 0.31, 0.05)]
    section = "\n".join([
        "<!-- SWEEP:START (written by scripts/threshold_sweep.py) -->",
        "## 10. Offensive threshold trade-off (dev only)",
        "",
        "Dev data only (Tamil dev 4,216 + OLID dev 1,325; combined model trained on train only). "
        f"No test data is used. `thresholds.json` currently holds low {current[0]} / high {current[1]}; "
        "the previous pair was 0.17 / 0.87.",
        "",
        "Rule, fixed before the sweep: maximise pooled dev auto-decided %, subject to, for Tamil/Tanglish "
        "**and** English separately: OFFENSIVE precision of auto-flagged comments ≥ 0.80, and offensive "
        "comments wrongly cleared (p ≤ low) ≤ 10% of **all** genuinely offensive comments in that language's "
        "dev set. Ties: lower wrongly-cleared, then higher precision. Grid: 0.01 steps, low < high.",
        "",
        verdict,
        "",
        "![Threshold trade-off](docs/img/threshold_tradeoff.png)",
        "",
        "Left/middle: `high` varies with `low` fixed at the selected value. Right: `low` varies with `high` fixed. "
        "Dots mark the selected pair. \"Offensive auto-flagged\" = auto-flagged offensive ÷ all offensive.",
        "",
        table("Previous thresholds (low 0.17 / high 0.87)", all_metrics(p, y, lang, 0.17, 0.87)),
        table(f"Selected thresholds (low {low} / high {high})", prop),
        "Per-language optimum under the same rule (information only; a single shared pair is all that can be "
        "deployed without a language router, DEBT #19):",
        "",
        *per_lang_lines,
        "",
        "Supporting sweep (each cell: auto-decided / precision / offensive auto-flagged / wrongly cleared):",
        "",
        sweep_table(p, y, lang, [(low, h) for h in highs if h > low], "low / high (vary high)"),
        "",
        sweep_table(p, y, lang, [(lo, high) for lo in lows if lo < high], "low / high (vary low)"),
        "",
        "Caveat: the selected pair sits on the limits by construction, and the English dev margin is thin "
        "(see §9, *Margin to the limits*).",
        "<!-- SWEEP:END -->",
    ])
    path = ROOT / "ML_RESULTS.md"
    text = path.read_text(encoding="utf-8")
    pat = re.compile(r"<!-- SWEEP:START.*?<!-- SWEEP:END -->", re.S)
    text = pat.sub(lambda _: section, text) if pat.search(text) else text.rstrip() + "\n\n" + section + "\n"
    path.write_text(text, encoding="utf-8")

    (PROCESSED / "threshold_sweep.json").write_text(json.dumps({
        "rule": {"precision_min": PRECISION_MIN, "missed_max": MISSED_MAX, "objective": "pooled dev auto-decided"},
        "current": {"low": current[0], "high": current[1], "metrics": cur},
        "proposed": None if not shared else {"low": low, "high": high, "metrics": prop},
        "per_language": {l: None if r is None else {"low": r[0], "high": r[1]} for l, r in per_lang.items()},
    }, indent=2), encoding="utf-8")
    print(section)


if __name__ == "__main__":
    main()
