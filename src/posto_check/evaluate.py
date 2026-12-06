"""Out-of-time study: do stations priced far below the municipality median have more later events?

python -m posto_check.evaluate --cache data/raw --out eval
"""
import argparse
import json
import math
import re
import sys
import warnings
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import numpy as np
import polars as pl

from posto_check.gap import add_gaps
from posto_check.ingest import FISC_URL, PMQC_PAGE, SHPC_PAGE, download, pmqc_links, price_links
from posto_check.labels import events, load_rules
from posto_check.normalize import read_inspections, read_pmqc, read_prices

BUCKETS = ["le_m10", "m10_m5", "m5_p5", "gt_p5"]
REF = "m5_p5"
MAIN = (date(2024, 1, 1), date(2024, 12, 31), date(2025, 1, 1), date(2025, 12, 31))
STAB = (date(2023, 1, 1), date(2023, 12, 31), date(2024, 1, 1), date(2024, 12, 31))
PMQC_YEARS = range(2022, 2026)  # outcome windows need 2024-2025; 2022-2023 feed the prior record
TERM = f"C(bucket, Treatment('{REF}'))[T.le_m10]"
SCOPE_SHARE, SCOPE_MAX_UFS = 0.9, 3  # Ruling 11: scope the finding when <=3 UFs hold >=90% of le_m10 stations


def bucket(gap: float) -> str:
    if gap <= -0.10:
        return "le_m10"
    if gap <= -0.05:
        return "m10_m5"
    return "m5_p5" if gap <= 0.05 else "gt_p5"


def station_features(pg: pl.DataFrame, start: date, end: date) -> pl.DataFrame:
    win = pg.filter(pl.col("date").is_between(start, end)).sort("date")
    other = win.group_by("cnpj").agg(
        pl.col("uf").last(), pl.col("municipio").last(), (pl.col("bandeira").last() == "BRANCA").alias("branca"),
        pl.col("product").n_unique().alias("n_products"),
    )
    gas = (
        win.filter((pl.col("product") == "gasolina") & pl.col("gap").is_not_null())
        .group_by("cnpj")
        .agg(pl.col("week").n_unique().alias("n_weeks"), pl.col("gap").mean().alias("mean_gap"))
        .filter(pl.col("n_weeks") >= 4)
    )
    return (
        gas.join(other, on="cnpj")
        .with_columns(pl.col("mean_gap").map_elements(bucket, return_dtype=pl.String).alias("bucket"))
        .select("cnpj", "uf", "municipio", "branca", "n_products", "n_weeks", "mean_gap", "bucket")
        .sort("cnpj")
    )


def outcomes(ev: pl.DataFrame, insp: pl.DataFrame, pmqc: pl.DataFrame, start: date, end: date) -> pl.DataFrame:
    def win(df):
        return df.filter(pl.col("date").is_between(start, end))

    main = (pl.col("kind") == "short_volume") | (pl.col("product") == "gasolina")
    e = win(ev).group_by("cnpj").agg(main.any().alias("ev_main"), pl.lit(True).alias("ev_any"))
    p = win(pmqc).filter(pl.col("group").is_not_null())  # Ruling 6
    gas = (p.filter(pl.col("group") == "gasolina").group_by("cnpj")
           .agg(pl.lit(True).alias("pmqc_gas_sampled"), (~pl.col("conforme")).any().alias("pmqc_gas_fail")))
    looked = pl.concat([win(insp).select("cnpj"), p.select("cnpj")]).unique().with_columns(looked_at=pl.lit(True))
    cols = ["ev_main", "ev_any", "looked_at", "pmqc_gas_sampled", "pmqc_gas_fail"]
    out = pl.concat([e.select("cnpj"), looked.select("cnpj"), gas.select("cnpj")]).unique()
    for df in (e, looked, gas):
        out = out.join(df, on="cnpj", how="left")
    return out.with_columns(pl.col(cols).fill_null(False)).select("cnpj", *cols).sort("cnpj")


def _joined(feat: pl.DataFrame, out: pl.DataFrame) -> pl.DataFrame:
    cols = [c for c in out.columns if c != "cnpj"]
    return feat.join(out, on="cnpj", how="left").with_columns(pl.col(cols).fill_null(False))


def _num(x) -> float | None:
    return float(x) if x is not None and math.isfinite(x) else None


def rate_table(df: pl.DataFrame, outcome: str, n_boot: int = 2000, seed: int = 0) -> list[dict]:
    rng = np.random.default_rng(seed)
    stats = {b: (df.filter(pl.col("bucket") == b)[outcome].sum(), df.filter(pl.col("bucket") == b).height)
             for b in BUCKETS}
    # Resampling n binary stations with replacement == Binomial(n, k/n); stratified by bucket.
    boot = {b: rng.binomial(n, k / n, n_boot) / n if n else None for b, (k, n) in stats.items()}
    k0, n0 = stats[REF]
    ref = k0 / n0 if n0 else 0.0
    rows = []
    for b, (k, n) in stats.items():
        rate = k / n if n else None
        rr = lo = hi = None
        if ref > 0 and n:
            rr = rate / ref
        if rr and k:  # no CI for a 0-event bucket: bootstrap would give a degenerate 0-0
            with np.errstate(divide="ignore", invalid="ignore"):
                lo, hi = np.percentile(boot[b] / boot[REF], [2.5, 97.5])
        rows.append({"bucket": b, "n": n, "events": int(k), "rate": rate,
                     "rr": _num(rr), "rr_lo": _num(lo), "rr_hi": _num(hi)})
    return rows


def by_uf(df: pl.DataFrame, outcome: str) -> list[dict]:
    """Per-UF composition of the le_m10 bucket: stations, events, municipalities (most stations first)."""
    le = df.filter(pl.col("bucket") == "le_m10")
    g = le.group_by("uf").agg(pl.len().alias("stations"), pl.col(outcome).sum().alias("events"),
                              pl.col("municipio").n_unique().alias("municipalities"))
    return g.sort(["stations", "uf"], descending=[True, False]).to_dicts()


def versions(feat: pl.DataFrame, out: pl.DataFrame) -> dict:
    j = _joined(feat, out)
    looked = j.filter("looked_at")
    pm = j.filter("pmqc_gas_sampled")
    return {
        "le_m10_by_uf": {"a": by_uf(j, "ev_main"), "b": by_uf(looked, "ev_main"), "c": by_uf(pm, "pmqc_gas_fail")},
        "a": rate_table(j, "ev_main"),
        "b": rate_table(looked, "ev_main"),
        "c": rate_table(pm, "pmqc_gas_fail"),
        "a_any": rate_table(j, "ev_any"),
        "inspection_rate": [{"bucket": r["bucket"], "n": r["n"], "looked_at": r["events"], "rate": r["rate"]}
                            for r in rate_table(j, "looked_at", n_boot=1)],
    }


def _fit(df: pl.DataFrame, formula: str):
    import pandas as pd
    import statsmodels.formula.api as smf

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = smf.logit(formula, data=pd.DataFrame(df.to_dict(as_series=False))).fit(method="bfgs", maxiter=1000, disp=0)
    if not res.mle_retvals.get("converged", True):
        raise RuntimeError("did not converge")
    lo, hi = res.conf_int().loc[TERM]
    coef = res.params[TERM]
    if not all(map(math.isfinite, (coef, lo, hi))) or abs(coef) > 20:
        raise RuntimeError("non-finite or separated le_m10 estimate")
    return {"or": math.exp(coef), "lo": math.exp(lo), "hi": math.exp(hi), "n": int(res.nobs)}


def regression(df: pl.DataFrame, outcome: str, extra: str = "", notes: list | None = None) -> dict | None:
    """Logit OR (95% CI) for le_m10 vs m5_p5 (BFGS); retries once without C(uf); None with reason in notes."""
    notes = [] if notes is None else notes
    d = df.with_columns(pl.col(outcome).cast(pl.Int8).alias("y"), pl.col("branca").cast(pl.Int8))
    if d.filter(pl.col("bucket") == "le_m10").is_empty():
        notes.append(f"{outcome}: no le_m10 stations")
        return None
    base = f"y ~ C(bucket, Treatment('{REF}')) + branca + n_products{extra}"
    err = ""
    for formula, label in ((base.replace(" + branca", " + C(uf) + branca"), "with C(uf)"), (base, "without C(uf)")):
        try:
            fit = f"bfgs {label}" + (f" (C(uf) fit failed: {err})" if err else "")
            return _fit(d, formula) | {"uf_dropped": bool(err), "fit": fit}
        except (np.linalg.LinAlgError, RuntimeError, ValueError, KeyError) as e:  # singular, separated, no term
            err = f"{type(e).__name__}: {e}"
            notes.append(f"{outcome}{extra} {label}: {err}")
    return None


def _le(tbl: list[dict]) -> dict:
    return next(r for r in tbl if r["bucket"] == "le_m10")


def scope_ufs(comp: list[dict]) -> list[str] | None:
    """Smallest set of UFs holding >=90% of le_m10 stations, if it has at most SCOPE_MAX_UFS; else None."""
    total, acc, ufs = sum(r["stations"] for r in comp), 0, []
    for r in sorted(comp, key=lambda r: -r["stations"]):
        if total and acc >= SCOPE_SHARE * total:
            break
        acc += r["stations"]
        ufs.append(r["uf"])
    return sorted(ufs) if ufs and len(ufs) <= SCOPE_MAX_UFS else None


def _br(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")  # Ruling 3: pt-BR decimal comma


SENTENCE = {  # Ruling 13: frequency ratio among stations ANP looked at, with CI, per version
    "b": ("entre os postos fiscalizados ou analisados no ano seguinte, os com gasolina 10% ou mais abaixo da mediana "
          "do município tiveram ocorrência de combustível fora do padrão ou bomba irregular com frequência cerca de "),
    "c": ("entre os postos com gasolina analisada pelo PMQC no ano seguinte, os com gasolina 10% ou mais abaixo da "
          "mediana do município tiveram amostra de gasolina fora do padrão com frequência cerca de "),
}


def sentence(v: str, rr: float, lo: float, hi: float, ufs: list[str] | None) -> str:
    body = SENTENCE[v] + f"{_br(rr)}× maior (IC 95% {_br(lo)}–{_br(hi)}) — ver metodologia."
    if not ufs:
        return body[0].upper() + body[1:]
    names = ufs[0] if len(ufs) == 1 else ", ".join(ufs[:-1]) + " e " + ufs[-1]
    return (f"No estado de {names}, " if len(ufs) == 1 else f"Nos estados de {names}, ") + body


def decide(main: dict, stability: dict, reg: dict) -> dict:
    reasons = []
    for v in ("b", "c"):
        m, s, r = _le(main[v]), _le(stability[v]), reg.get(v)
        if not (m["rr_lo"] is not None and m["rr_lo"] > 1):
            reasons.append(f"{v}: main-window rate-ratio CI not entirely above 1")
        elif not (s["rr"] is not None and s["rr"] > 1):
            reasons.append(f"{v}: stability-window rate ratio not above 1")
        elif not (r is not None and r["lo"] > 1):
            reasons.append(f"{v}: regression odds-ratio CI not entirely above 1")
        else:
            ufs = scope_ufs(main.get("le_m10_by_uf", {}).get(v, []))
            out = {"shown": True, "version": v, "rr": m["rr"], "rr_lo": m["rr_lo"], "rr_hi": m["rr_hi"],
                   "sentence": sentence(v, m["rr"], m["rr_lo"], m["rr_hi"], ufs)}
            return out | ({"ufs": ufs} if ufs else {})
    return {"shown": False, "reason": "; ".join(reasons)}


# ---------------------------------------------------------------- real run


def _load(cache: Path):
    with httpx.Client() as c:
        page = download(SHPC_PAGE, cache, c, force=True).read_text(encoding="utf-8", errors="replace")
        monthly = price_links(page)["monthly"]
        # feature windows only (2023-2024): outcome-year prices never enter a gap median
        urls = [u for (y, _), us in sorted(monthly.items()) if 2023 <= y <= 2024 for u in us]
        if len(urls) != 48:
            raise RuntimeError(f"expected 48 monthly price files for 2023-2024, found {len(urls)}")
        prices = pl.concat([read_prices(download(u, cache, c)) for u in urls])
        insp = read_inspections(download(FISC_URL, cache, c))
        page = download(PMQC_PAGE, cache, c, force=True).read_text(encoding="utf-8", errors="replace")
        purls = [u for u in pmqc_links(page, PMQC_YEARS[0]) if int(re.search(r"pmqc_(\d{4})", u).group(1)) in PMQC_YEARS]
        pmqc = pl.concat([read_pmqc(download(u, cache, c)) for u in purls])
    return prices, insp, pmqc


def _window(pg, ev, insp, pmqc, w):
    feat = station_features(pg, w[0], w[1])
    return feat, _joined(feat, outcomes(ev, insp, pmqc, w[2], w[3]))


def run(cache: Path, out: Path, labels: Path) -> dict:
    rules = load_rules(labels)
    prices, insp, pmqc = _load(Path(cache))
    ev = events(insp, pmqc, rules)
    pmqc = pmqc.select("cnpj", "date", "sample_id", "group", "conforme")
    pg = add_gaps(prices)
    del prices

    res = {"labels_frozen": rules["frozen"], "windows": {"main": [str(d) for d in MAIN],
                                                         "stability": [str(d) for d in STAB]}}
    feat, j = _window(pg, ev, insp, pmqc, MAIN)
    res["main"] = versions(feat, j)
    sfeat, sj = _window(pg, ev, insp, pmqc, STAB)
    res["stability"] = versions(sfeat, sj)

    notes: list[str] = []
    b, c = j.filter("looked_at"), j.filter("pmqc_gas_sampled")
    res["regression"] = {"b": regression(b, "ev_main", notes=notes),
                         "c": regression(c, "pmqc_gas_fail", notes=notes), "notes": notes}

    prior_ids = ev.filter(pl.col("date") < MAIN[0])["cnpj"].unique()
    jp = j.with_columns(pl.col("cnpj").is_in(prior_ids.implode()).alias("prior"))
    pn: list[str] = []
    res["prior"] = {
        "table": {name: [{"prior": p, "n": g.height, "events": int(g["ev_main"].sum()),
                          "rate": g["ev_main"].mean() if g.height else None}
                         for p in (True, False) for g in [df.filter(pl.col("prior") == p)]]
                  for name, df in (("a", jp), ("b", jp.filter("looked_at")))},
        "b_without_prior": res["regression"]["b"],
        "b_with_prior": regression(jp.filter("looked_at"), "ev_main", extra=" + prior", notes=pn),
        "notes": pn,
        "pmqc_years_loaded": [PMQC_YEARS[0], PMQC_YEARS[-1]],
    }
    res["finding"] = decide(res["main"], res["stability"], res["regression"])
    res["generated_at"] = datetime.now(timezone.utc).isoformat()

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "report.md").write_text(report(res), encoding="utf-8")
    return res


def _f(x, pct=False):
    if x is None:
        return "—"
    return f"{x:.1%}" if pct else f"{x:.2f}"


def _table(tbl: list[dict]) -> str:
    lines = ["| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |", "|---|---:|---:|---:|---:|---|"]
    for r in tbl:
        ci = f"{_f(r['rr_lo'])}–{_f(r['rr_hi'])}" if r["rr_lo"] is not None else "—"
        lines.append(f"| {r['bucket']} | {r['n']} | {r['events']} | {_f(r['rate'], True)} | {_f(r['rr'])} | {ci} |")
    return "\n".join(lines)


def _or(r: dict | None) -> str:
    if r is None:
        return "not estimable (see notes)"
    return f"OR {_f(r['or'])} (95% CI {_f(r['lo'])}–{_f(r['hi'])}), n={r['n']}; fit: {r['fit']}"


TITLES = {
    "a": "(a) All scored stations — main outcome (gasoline + short-volume events)",
    "b": "(b) Stations inspected or PMQC-sampled in the outcome window — main outcome",
    "c": "(c) Stations with a PMQC gasoline sample in the outcome window — failed PMQC gasoline sample",
    "a_any": "(a, secondary) All scored stations — any-product event",
}


def report(res: dict) -> str:
    fd = res["finding"]
    out = [
        "# posto-check — \"too cheap to be true\" evaluation", "",
        f"Generated {res['generated_at']}. Labels (`labels.toml`) frozen on **{res['labels_frozen']}**, "
        "before this evaluation was run.", "",
        "## Finding", "",
        (f"**Shown** (version {fd['version']}): {fd['sentence']}" if fd["shown"]
         else f"**Not shown.** The strict rule did not hold: {fd['reason']}."), "",
        *([f"Scoped to {', '.join(fd['ufs'])}: at least {SCOPE_SHARE:.0%} of the winning version's ≤ −10% stations "
           "(main window) are there, so the site shows the sentence only in municipalities of those states.", ""]
          if fd.get("ufs") else []),
        "Rule: for the ≤ −10% bucket vs the −5%..+5% bucket on the main outcome, in version (b) or (c): "
        "main-window rate-ratio 95% CI entirely above 1, stability-window rate ratio above 1, and the "
        "controlled logistic odds-ratio 95% CI entirely above 1. Version (a) never triggers it.", "",
        "**The ≤ −10% bucket is small**, so its rate ratios have wide intervals: "
        + "; ".join(f"{w} ({v}) {_le(res[w][v])['n']} stations / {_le(res[w][v])['events']} events"
                    for w in ("main", "stability") for v in ("b", "c")) + ".", "",
        "## Method", "",
        "- Feature = mean weekly Gasolina gap vs the municipality median (≥5 stations per product, municipality "
        "and week), over stations with ≥4 weekly Gasolina observations in the feature year.",
        "- Outcome = ≥1 event in the following calendar year (binary, per CNPJ). Main outcome: gasoline "
        "sample failures, failed PMQC gasoline samples, and all short-volume (pump) events.",
        f"- Main window: features {MAIN[0]}..{MAIN[1]} → outcomes {MAIN[2]}..{MAIN[3]}. Stability: "
        f"{STAB[0]}..{STAB[1]} → {STAB[2]}..{STAB[3]}. Only 2023–2024 price files are loaded.",
        "- Rate-ratio CIs: 2,000 bootstrap resamples of stations within each bucket (seed 0), percentile 95%.",
        "- Regression: logit `y ~ bucket + C(uf) + branca + n_products` (reference bucket m5_p5), fitted with BFGS; C(uf) is dropped only if that fit fails, and the fit used is printed next to each odds ratio.", "",
    ]
    for key, title in (("main", "Main window (2024 → 2025)"), ("stability", "Stability window (2023 → 2024)")):
        out += [f"## {title}", ""]
        for v in ("a", "b", "c", "a_any"):
            out += [f"### {TITLES[v]}", "", _table(res[key][v]), ""]
        out += ["### Where the ≤ −10% stations are (per UF)", "",
                "| version | UF | stations | events | municipalities |", "|---|---|---:|---:|---:|"]
        out += [f"| {v} | {u['uf']} | {u['stations']} | {u['events']} | {u['municipalities']} |"
                for v, rows in res[key]["le_m10_by_uf"].items() for u in rows]
        out += [""]
        out += ["### Share of stations looked at (inspected or PMQC-sampled) per bucket", "",
                "| bucket | stations | looked at | share |", "|---|---:|---:|---:|"]
        out += [f"| {r['bucket']} | {r['n']} | {r['looked_at']} | {_f(r['rate'], True)} |"
                for r in res[key]["inspection_rate"]]
        out.append("")
    reg = res["regression"]
    out += ["## Logistic regression (main window), le_m10 vs m5_p5", "",
            f"- (b) main outcome: {_or(reg['b'])}", f"- (c) PMQC gasoline failure: {_or(reg['c'])}", ""]
    out += [f"- note: {n}" for n in reg["notes"]] + [""]
    pr = res["prior"]
    out += ["## Prior record (context only; not used by the rule)", "",
            "Prior = any event (any kind) before 2024-01-01: inspections from 2019, PMQC from 2022 only.", "",
            "| population | prior event | stations | main-outcome events | rate |", "|---|---|---:|---:|---:|"]
    out += [f"| {p} | {'yes' if r['prior'] else 'no'} | {r['n']} | {r['events']} | {_f(r['rate'], True)} |"
            for p, rows in pr["table"].items() for r in rows]
    out += ["", f"- (b) le_m10 odds ratio without prior: {_or(pr['b_without_prior'])}",
            f"- (b) le_m10 odds ratio with a `prior` covariate: {_or(pr['b_with_prior'])}"]
    out += [f"- note: {n}" for n in pr["notes"]] + [""]
    out += [
        "## Caveats", "",
        "- **Inspections are targeted.** ANP enforcement visits follow complaints and intelligence, so who gets "
        "inspected is not random; version (a) mixes the event rate with the inspection rate.",
        "- **PMQC is a sample.** The quality programme tests a lab-driven sample of stations; most stations have "
        "no PMQC sample in a given year, and a passed sample is one snapshot.",
        "- **Stations outside the price survey** are not scored: ANP's weekly survey covers ~400 of Brazil's ~5,570 "
        "municipalities, and stations with fewer than 4 weekly Gasolina observations are excluded.",
        "- **Reference is the municipality median**, not nearby competitors; a large municipality mixes "
        "neighbourhoods with different price levels.",
        f"- Labels were frozen on {res['labels_frozen']}; changing them means re-running and saying so.",
        "- Association, not causation; a station's event is a record ANP made, not a verdict about it.", "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=Path("data/raw"))
    ap.add_argument("--out", type=Path, default=Path("eval"))
    ap.add_argument("--labels", type=Path, default=Path("labels.toml"))
    a = ap.parse_args(argv)
    if not load_rules(a.labels).get("frozen"):
        print(f"{a.labels}: 'frozen' is empty; the owner must freeze the labels before evaluating.", file=sys.stderr)
        sys.exit(2)
    res = run(a.cache, a.out, a.labels)
    print(json.dumps(res["finding"], ensure_ascii=False))


if __name__ == "__main__":
    main()
