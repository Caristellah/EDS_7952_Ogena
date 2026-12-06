"""AGR-03 NPK Synergy Ratios: data pipeline (no Flask code in this file)."""
import json
import os
import time
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE, "data", "Crop_recommendation.csv")
CLEAN_PATH = os.path.join(BASE, "data", "cleaned_agr03.csv")
OUT = os.path.join(BASE, "outputs")
RESULTS_PATH = os.path.join(OUT, "tables", "results.json")

NUTRIENTS = ["N", "P", "K"]
NUM_COLS = NUTRIENTS + ["temperature", "humidity", "ph", "rainfall"]
REQUIRED = NUM_COLS + ["label"]
RATIOS = {"N_P": ("N", "P"), "N_K": ("N", "K"), "P_K": ("P", "K")}
ANALYSIS_VARS = NUTRIENTS + list(RATIOS)
PAIRS = [("N", "P"), ("N", "K"), ("P", "K")]


GROUPS = {
    "Pulses": ["chickpea", "kidneybeans", "pigeonpeas", "mothbeans", "mungbean", "blackgram", "lentil"],
    "Fruit crops": ["pomegranate", "banana", "mango", "grapes", "watermelon",
                    "muskmelon", "apple", "orange", "papaya", "coconut"],
}
COLORS = {"Pulses": "#22d3ee", "Fruit crops": "#f59e0b"}
CROP_TO_GROUP = {c: g for g, crops in GROUPS.items() for c in crops}
SEED = 42
DDOF = 1  


class PipelineError(Exception):
    """Expected, user-readable pipeline failure."""


def _log(log, stage, detail):
    log.append({"stage": stage, "detail": detail})



def load_data(path=DATA_PATH):
    if not os.path.exists(path):
        raise PipelineError(f"Dataset not found at {path}. Download Crop_recommendation.csv "
                            "from Kaggle and place it in the data/ folder.")
    try:
        df = pd.read_csv(path)
    except Exception as exc:
        raise PipelineError(f"The dataset file could not be read: {exc}")
    if df.empty:
        raise PipelineError("The dataset file is empty.")
    lower = {c.strip().lower(): c for c in df.columns}
    missing = [c for c in REQUIRED if c.lower() not in lower]
    if missing:
        raise PipelineError(f"Required column(s) missing: {', '.join(missing)}. "
                            f"Found: {', '.join(df.columns)}")
    df = df.rename(columns={lower[c.lower()]: c for c in REQUIRED})
    return df[REQUIRED].copy()



def standardize(df, log):
    df = df.copy()
    failures = {}
    for col in NUM_COLS:
        before = int(df[col].isna().sum())
        df[col] = pd.to_numeric(df[col], errors="coerce")
        failures[col] = int(df[col].isna().sum()) - before
    df["label"] = df["label"].astype(str).str.strip().str.lower()
    total = sum(failures.values())
    _log(log, "Standardize", f"Numeric conversion failures (set to NaN): {total}. "
                             "Crop labels trimmed and lower-cased. No unit conversion was needed.")
    return df, total



def apply_filter(df, log):
    n0 = len(df)
    df = df[df["label"].isin(CROP_TO_GROUP)].copy()
    if df.empty:
        raise PipelineError("The filter retained 0 rows. Check the crop names in GROUPS.")
    df["group"] = df["label"].map(CROP_TO_GROUP)
    _log(log, "Filter", f"Kept rows whose crop label is in the Pulses or Fruit crops lists: "
                        f"{len(df)} of {n0} rows retained, {n0 - len(df)} excluded. "
                        "Applied after standardizing and before cleaning.")
    return df



def _iqr_mask(series):
    arr = series.to_numpy(float)
    if np.all(np.isnan(arr)):
        return pd.Series(False, index=series.index)
    q1, q3 = np.nanpercentile(arr, [25, 75])
    iqr = q3 - q1
    return pd.Series((arr < q1 - 1.5 * iqr) | (arr > q3 + 1.5 * iqr), index=series.index)


def clean(df, log):
    s = {}
    n = len(df)
    df = df.dropna(subset=NUM_COLS + ["label"])
    s["missing_removed"] = n - len(df)
    n = len(df)
    df = df.drop_duplicates()
    s["duplicates_removed"] = n - len(df)
    bad = ((df[NUTRIENTS] < 0).any(axis=1) | ~df["ph"].between(0, 14)
           | ~df["humidity"].between(0, 100) | (df["rainfall"] < 0))
    s["invalid_removed"] = int(bad.sum())
    df = df[~bad].copy()
    if df.empty:
        raise PipelineError("No valid rows remain after cleaning.")
    for name, (num, den) in RATIOS.items():
        d = df[den].to_numpy(float)
        ratio = np.full(len(df), np.nan)
        ok = d > 0
        ratio[ok] = df[num].to_numpy(float)[ok] / d[ok]
        df[name] = ratio
        s[f"{name}_undefined"] = int((~ok).sum())
    for v in ANALYSIS_VARS:  
        df[f"out_{v}"] = df.groupby("group")[v].transform(_iqr_mask).astype(bool)
    s["final_rows"] = len(df)
    _log(log, "Clean", f"Rows with missing values removed (listwise): {s['missing_removed']}. "
                       f"Exact duplicate rows removed: {s['duplicates_removed']}. "
                       f"Physically invalid rows removed (negative N/P/K/rainfall, pH outside 0-14, "
                       f"humidity outside 0-100): {s['invalid_removed']}. Ratios with a zero/invalid "
                       f"denominator are set to NaN, never 0. Outliers (1.5xIQR within each group) are "
                       f"flagged but kept. Final rows: {len(df)}.")
    return df.reset_index(drop=True), s



def describe(values):
    x = np.asarray(values, float)
    x = x[~np.isnan(x)]
    if x.size < 3:
        return None
    mean, sd_pop = float(np.mean(x)), float(np.std(x))
    q1, q3 = np.percentile(x, [25, 75])
    skew = float(np.mean((x - mean) ** 3) / sd_pop ** 3) if sd_pop > 0 else None
    return {"count": int(x.size), "mean": mean, "median": float(np.median(x)),
            "std": float(np.std(x, ddof=DDOF)), "variance": float(np.var(x, ddof=DDOF)),
            "skewness": skew, "iqr": float(q3 - q1), "range": float(np.max(x) - np.min(x))}


def pearson(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = ~(np.isnan(x) | np.isnan(y))
    x, y = x[m], y[m]
    if x.size < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = ~(np.isnan(x) | np.isnan(y))
    if m.sum() < 3:
        return None
    return pearson(pd.Series(x[m]).rank().to_numpy(), pd.Series(y[m]).rank().to_numpy())


def _r(v, nd=3):
    return None if v is None else round(float(v), nd)


def analyze(df):
    for g in GROUPS:
        if (df["group"] == g).sum() < 3:
            raise PipelineError(f"Insufficient data: group '{g}' has fewer than 3 valid rows.")
    st = {"overall": {}, "groups": {}, "outliers": {}, "pairs": [], "corr": {}}
    for v in ANALYSIS_VARS:
        st["overall"][v] = describe(df[v])
        st["outliers"][("All", v)] = int(df[f"out_{v}"].sum())
    for g in GROUPS:
        sub = df[df["group"] == g]
        st["groups"][g] = {v: describe(sub[v]) for v in ANALYSIS_VARS}
        for v in ANALYSIS_VARS:
            st["outliers"][(g, v)] = int(sub[f"out_{v}"].sum())
    for a, b in PAIRS:
        st["pairs"].append({"pair": f"{a} vs {b}", "scope": "All",
                            "pearson": pearson(df[a], df[b]), "spearman": spearman(df[a], df[b]),
                            "n": len(df)})
        for g in GROUPS:
            sub = df[df["group"] == g]
            st["pairs"].append({"pair": f"{a} vs {b}", "scope": g, "pearson": pearson(sub[a], sub[b]),
                                "spearman": spearman(sub[a], sub[b]), "n": len(sub)})
    st["corr"] = {a: {b: pearson(df[a], df[b]) for b in NUM_COLS} for a in NUM_COLS}
    return st


def build_findings(st, df):
    """Interpretation text is generated from the computed values, never hard-coded."""
    g1, g2 = list(GROUPS)
    f = {}
    parts = []
    for v in NUTRIENTS:
        a, b = st["groups"][g1][v], st["groups"][g2][v]
        hi = g1 if a["mean"] > b["mean"] else g2
        parts.append(f"{v}: mean {a['mean']:.1f} ({g1}) vs {b['mean']:.1f} ({g2}), higher in {hi}")
    f["fig1"] = ("Question: do N, P and K differ between pulses and fruit crops? " + "; ".join(parts) +
                 ". The differences describe this sample only and do not establish optimal fertilizer rates.")
    best, bv = None, 0
    for a in NUM_COLS:
        for b in NUM_COLS:
            c = st["corr"][a][b]
            if a < b and c is not None and abs(c) > abs(bv):
                best, bv = (a, b), c
    strength = "strong" if abs(bv) >= 0.6 else "moderate" if abs(bv) >= 0.3 else "weak"
    f["fig2"] = ("Question: which measured variables move together? The strongest pairwise Pearson "
                 f"correlation is {best[0]} vs {best[1]} (r = {bv:.2f}, {strength}). Pearson measures "
                 "linear association only; it does not show causation.")
    n1, n2 = st["groups"][g1]["N_K"], st["groups"][g2]["N_K"]
    f["fig3"] = (f"Question: how is the N:K ratio spread? Median {n1['median']:.2f} ({g1}) vs "
                 f"{n2['median']:.2f} ({g2}); skewness {_r(n1['skewness'], 2)} vs {_r(n2['skewness'], 2)}. "
                 f"IQR-rule outliers: {st['outliers'][(g1, 'N_K')]} vs {st['outliers'][(g2, 'N_K')]}. "
                 "N:K is a derived index, not a measured value.")
    f["anim1"] = (f"Frame variable: crop (category frames, not time). Each frame shows mean N, P, K "
                  f"+/- SD (reported index units) for one crop; {len(GROUPS[g1])} pulses then "
                  f"{len(GROUPS[g2])} fruit crops. The y-axis is fixed so bar heights are comparable.")
    f["anim2"] = (f"Frame variable: cumulative number of observations after a seeded shuffle "
                  f"(seed {SEED}); the data have no timestamp, so frames are not chronological. "
                  "It shows how the two groups separate in the N-K plane as the sample grows.")
    return f


def table_rows(st):
    keys = ["mean", "median", "std", "variance", "skewness", "iqr", "range"]
    overall = [{"variable": v, **{k: _r(st["overall"][v][k]) for k in keys},
                "count": st["overall"][v]["count"], "outliers": st["outliers"][("All", v)]}
               for v in ANALYSIS_VARS]
    groups = []
    for g in GROUPS:
        for v in ANALYSIS_VARS:
            d = st["groups"][g][v]
            groups.append({"group": g, "variable": v, **{k: _r(d[k]) for k in keys},
                           "count": d["count"], "outliers": st["outliers"][(g, v)]})
    pairs = [{**p, "pearson": _r(p["pearson"]), "spearman": _r(p["spearman"])} for p in st["pairs"]]
    return overall, groups, pairs



def make_static_plots(df, st):
    folder = os.path.join(OUT, "static")
    os.makedirs(folder, exist_ok=True)
    gnames = list(GROUPS)
    fig, axes = plt.subplots(1, 3, figsize=(11, 4))
    for ax, v in zip(axes, NUTRIENTS):
        data = [df.loc[df["group"] == g, v].to_numpy() for g in gnames]
        bp = ax.boxplot(data, patch_artist=True, tick_labels=gnames)
        for patch, g in zip(bp["boxes"], gnames):
            patch.set_facecolor(COLORS[g])
        ax.set_title(f"{v} by crop class")
        ax.set_ylabel(f"{v} (reported index)")
    fig.suptitle(f"Fig. 1  N, P, K distributions: Pulses (n={(df.group == gnames[0]).sum()}) "
                 f"vs Fruit crops (n={(df.group == gnames[1]).sum()})")
    fig.tight_layout()
    fig.savefig(os.path.join(folder, "fig1_boxplot_npk.png"), dpi=150)
    plt.close(fig)
    cols = NUM_COLS
    mat = np.array([[np.nan if st["corr"][a][b] is None else st["corr"][a][b] for b in cols] for a in cols])
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(mat, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), cols, rotation=45, ha="right")
    ax.set_yticks(range(len(cols)), cols)
    for i in range(len(cols)):
        for j in range(len(cols)):
            if not np.isnan(mat[i, j]):
                ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, label="Pearson r")
    ax.set_title(f"Fig. 2  Correlation of measured variables (n={len(df)})")
    fig.tight_layout()
    fig.savefig(os.path.join(folder, "fig2_corr_heatmap.png"), dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    allv = df["N_K"].dropna().to_numpy()
    bins = np.linspace(np.min(allv), np.max(allv), 31)
    for g in gnames:
        ax.hist(df.loc[df["group"] == g, "N_K"].dropna(), bins=bins, alpha=0.6,
                color=COLORS[g], label=g)
    ax.set_xlabel("N:K ratio (dimensionless, derived)")
    ax.set_ylabel("Number of observations")
    ax.set_title("Fig. 3  Distribution of the N:K ratio by crop class")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(folder, "fig3_hist_nk_ratio.png"), dpi=150)
    plt.close(fig)


def _controls(fig, names, prefix, duration):
    play = {"frame": {"duration": duration, "redraw": True}, "fromcurrent": True,
            "transition": {"duration": 0}}
    pause = {"frame": {"duration": 0, "redraw": False}, "mode": "immediate", "transition": {"duration": 0}}
    fig.update_layout(
        height=560, margin=dict(b=140),
        updatemenus=[dict(type="buttons", direction="left", x=0.0, y=-0.12, xanchor="left", yanchor="top",
                          buttons=[dict(label="Play", method="animate", args=[None, play]),
                                   dict(label="Pause", method="animate", args=[[None], pause])])],
        sliders=[dict(x=0.15, len=0.85, y=-0.05, yanchor="top", currentvalue={"prefix": prefix},
                      steps=[dict(method="animate", label=n,
                                  args=[[n], {"frame": {"duration": 0, "redraw": True}, "mode": "immediate"}])
                             for n in names])])


def make_animations(df):
    folder = os.path.join(OUT, "animations")
    os.makedirs(folder, exist_ok=True)
    crops = list(df.sort_values(["group", "label"])["label"].unique())
    gmap = df.drop_duplicates("label").set_index("label")["group"].to_dict()
    stats = {}
    for c in crops:
        v = df.loc[df["label"] == c, NUTRIENTS].to_numpy(float)
        stats[c] = (np.mean(v, axis=0), np.std(v, axis=0, ddof=1) if len(v) > 1 else np.zeros(3), len(v))
    ymax = max(float(np.max(m + s)) for m, s, _ in stats.values()) * 1.1

    def bar(c):
        m, s, _ = stats[c]
        return go.Bar(x=NUTRIENTS, y=m, error_y=dict(type="data", array=s, visible=True),
                      marker_color=COLORS[gmap[c]])

    def title(c):
        return f"Crop: {c} ({gmap[c]}), n={stats[c][2]}. Mean N, P, K (reported index) +/- SD"

    fig = go.Figure(data=[bar(crops[0])],
                    frames=[go.Frame(data=[bar(c)], name=c, layout=go.Layout(title_text=title(c)))
                            for c in crops])
    fig.update_layout(title_text=title(crops[0]), yaxis=dict(range=[0, ymax], title="Reported index"),
                      xaxis=dict(title="Nutrient"))
    _controls(fig, crops, "Crop: ", 1000)
    fig.write_html(os.path.join(folder, "anim1_crop_npk.html"), include_plotlyjs=True,
                   full_html=True, auto_play=False)
    rng = np.random.default_rng(SEED)
    d = df.iloc[rng.permutation(len(df))]
    x, y, g = d["K"].to_numpy(float), d["N"].to_numpy(float), d["group"].to_numpy()
    step = max(1, len(d) // 30)
    steps = sorted(set(list(range(step, len(d) + 1, step)) + [len(d)]))

    def traces(n):
        return [go.Scatter(x=x[:n][g[:n] == gr], y=y[:n][g[:n] == gr], mode="markers", name=gr,
                           marker=dict(color=COLORS[gr], size=6, opacity=0.7)) for gr in GROUPS]

    fig2 = go.Figure(data=traces(steps[0]),
                     frames=[go.Frame(data=traces(n), name=str(n)) for n in steps])
    fig2.update_layout(title_text="Cumulative observations: N vs K (seeded shuffle, not chronological)",
                       xaxis=dict(range=[0, float(np.max(x)) * 1.05], title="K (reported index)"),
                       yaxis=dict(range=[0, float(np.max(y)) * 1.05], title="N (reported index)"))
    _controls(fig2, [str(n) for n in steps], "Observations: ", 400)
    fig2.write_html(os.path.join(folder, "anim2_cumulative_nk.html"), include_plotlyjs=True,
                    full_html=True, auto_play=False)



def _json_default(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    raise TypeError(type(o))


def run_pipeline(path=DATA_PATH):
    t0 = time.perf_counter()
    log, timing = [], {}
    for sub in ("static", "animations", "tables"):
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)

    t = time.perf_counter()
    raw = load_data(path)
    _log(log, "Load", f"Read {len(raw)} rows; all required columns present: {', '.join(REQUIRED)}.")
    timing["load"] = time.perf_counter() - t
    t = time.perf_counter()
    df, conv_fail = standardize(raw, log)
    df = apply_filter(df, log)
    timing["standardize_filter"] = time.perf_counter() - t
    t = time.perf_counter()
    df, cs = clean(df, log)
    timing["clean"] = time.perf_counter() - t
    t = time.perf_counter()
    st = analyze(df)
    findings = build_findings(st, df)
    overall, groups, pairs = table_rows(st)
    timing["analyze"] = time.perf_counter() - t
    t = time.perf_counter()
    make_static_plots(df, st)
    timing["static_plots"] = time.perf_counter() - t
    t = time.perf_counter()
    make_animations(df)
    timing["animations"] = time.perf_counter() - t

    export = df[[c for c in df.columns if not c.startswith("out_")]]
    export.to_csv(CLEAN_PATH, index=False)
    tdir = os.path.join(OUT, "tables")
    pd.DataFrame(overall).to_csv(os.path.join(tdir, "stats_overall.csv"), index=False)
    pd.DataFrame(groups).to_csv(os.path.join(tdir, "stats_groups.csv"), index=False)
    pd.DataFrame(pairs).to_csv(os.path.join(tdir, "correlations.csv"), index=False)
    summary = {"rows_loaded": len(raw), "conversion_failures": conv_fail, **cs}
    pd.DataFrame([summary]).to_csv(os.path.join(tdir, "cleaning_summary.csv"), index=False)

    total = time.perf_counter() - t0
    res = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "timing_s": round(total, 2), "stage_timing_s": {k: round(v, 2) for k, v in timing.items()},
           "source": os.path.basename(path), "summary": summary, "log": log,
           "group_sizes": {g: int((df["group"] == g).sum()) for g in GROUPS},
           "crops": GROUPS, "ddof": DDOF, "findings": findings,
           "table_overall": overall, "table_groups": groups, "pairs": pairs,
           "preview": json.loads(export.head(10).round(3).to_json(orient="records"))}
    with open(RESULTS_PATH, "w") as fh:
        json.dump(res, fh, indent=2, default=_json_default)
    return res


def load_results():
    if not os.path.exists(RESULTS_PATH):
        return None
    try:
        with open(RESULTS_PATH) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None