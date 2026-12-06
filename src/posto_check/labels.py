"""Event labels (bad fuel, short volume, failed PMQC sample) from ANP inspections and tests."""
import argparse
import tomllib
from pathlib import Path

import polars as pl

COLS = ["cnpj", "date", "kind", "product", "source", "ref", "detail"]
SCHEMA = {"cnpj": pl.String, "date": pl.Date, "kind": pl.String, "product": pl.String,
          "source": pl.String, "ref": pl.String, "detail": pl.String}


def load_rules(path: Path = Path("labels.toml")) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def _any(patterns: list[str]) -> str:
    return "(?i)" + "|".join(f"(?:{p})" for p in patterns)


def _product(rules: dict) -> pl.Expr:
    """Product group named earliest in Resultado; null when none (lubricants etc.)."""
    pos = {n: pl.col("result").str.find(f"(?i){rx}") for n, rx in rules["product"].items()}
    first = pl.min_horizontal(*pos.values())
    return pl.coalesce([pl.when(p == first).then(pl.lit(n)) for n, p in pos.items()])


def _hit(kind: str, rules: dict) -> pl.Expr:
    hit = pl.col("result").str.contains(_any(rules["patterns"][kind]))
    # bad_fuel needs a fuel product; a non-fuel sample (lubricant) is not an event
    return hit & _product(rules).is_not_null() if kind == "bad_fuel" else hit


def fisc_events(insp: pl.DataFrame, rules: dict) -> pl.DataFrame:
    base = insp.filter(pl.col("procedure").is_in(rules["procedures"]))
    parts = []
    for kind in rules["patterns"]:
        prod = _product(rules) if kind == "bad_fuel" else pl.lit(None, dtype=pl.String)
        parts.append(base.filter(_hit(kind, rules)).select(
            "cnpj", "date", pl.lit(kind).alias("kind"), prod.alias("product"),
            pl.lit("fisc").alias("source"), pl.col("doc").alias("ref"), pl.col("result").alias("detail"),
        ))
    if not parts:
        return pl.DataFrame(schema=SCHEMA)
    return pl.concat(parts).unique(["ref", "kind", "product"], keep="first", maintain_order=True).select(COLS)


def pmqc_events(pmqc: pl.DataFrame) -> pl.DataFrame:
    failed = pmqc.filter(pl.col("group").is_not_null() & ~pl.col("conforme"))
    return (
        failed.group_by("sample_id", maintain_order=True)
        .agg(pl.col("cnpj").first(), pl.col("date").first(), pl.col("group").first(),
             pl.col("test").unique(maintain_order=True).str.join("; ").alias("detail"))
        .select("cnpj", "date", pl.lit("pmqc_fail").alias("kind"), pl.col("group").alias("product"),
                pl.lit("pmqc").alias("source"), pl.col("sample_id").alias("ref"), "detail")
        .cast(SCHEMA)
    )


def events(insp: pl.DataFrame, pmqc: pl.DataFrame, rules: dict) -> pl.DataFrame:
    return pl.concat([fisc_events(insp, rules).cast(SCHEMA), pmqc_events(pmqc)])


def dump(insp: pl.DataFrame, rules: dict, out: Path) -> pl.DataFrame:
    """Every Resultado under the candidate procedures, with the kind the rules assign (no CNPJs)."""
    cand = insp.filter(pl.col("procedure").is_in(rules["procedures"]))
    assigned = pl.concat_str(
        [pl.when(_hit(k, rules)).then(pl.lit(k)) for k in rules["patterns"]],
        separator="+", ignore_nulls=True,
    )
    df = (
        cand.group_by("result", "procedure")
        .agg(pl.len().alias("rows"), pl.col("cnpj").n_unique().alias("stations"))
        .with_columns(assigned.alias("kind_assigned"))
        .rename({"result": "resultado"})
        .select("resultado", "procedure", "rows", "stations", "kind_assigned")
        .sort("rows", descending=True)
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    df.write_csv(out)
    return df


if __name__ == "__main__":
    from posto_check.normalize import read_inspections

    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("eval/resultados.csv"))
    a = ap.parse_args()
    rules = load_rules()
    insp = read_inspections(a.dump)
    dump(insp, rules, a.out)
    ev = fisc_events(insp, rules)
    print(ev.group_by("kind").agg(pl.len().alias("events")))
