"""Write the static site data: m/<muni>.json, municipios.json, meta.json. Output is swapped in atomically."""
import json
import shutil
from datetime import date
from pathlib import Path
from typing import Callable

import polars as pl

from posto_check.util import slug

SINCE = date(2019, 1, 1)


def _dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def muni_id(uf: str, municipio: str) -> str:
    return f"{uf.lower()}-{slug(municipio)}"


def station_record(cnpj: str, insp: pl.DataFrame, pmqc: pl.DataFrame, ev: pl.DataFrame) -> list[dict]:
    """Inspections (by doc) and PMQC samples (by sample) of one station, newest first. Frames may hold other CNPJs."""
    insp = insp.filter((pl.col("cnpj") == cnpj) & (pl.col("date") >= SINCE))
    pmqc = pmqc.filter((pl.col("cnpj") == cnpj) & (pl.col("date") >= SINCE) & pl.col("group").is_not_null())
    refs = set(ev.filter(pl.col("cnpj") == cnpj)["ref"].to_list())
    items = []
    for doc, g in insp.group_by("doc", maintain_order=True):
        items.append({"type": "fiscalizacao", "date": str(g["date"][0]), "doc": doc[0],
                      "procedure": g["procedure"][0], "results": g["result"].drop_nulls().unique(maintain_order=True).to_list(),
                      "event": doc[0] in refs})
    for sid, g in pmqc.group_by("sample_id", maintain_order=True):
        items.append({"type": "pmqc", "date": str(g["date"][0]), "sample": sid[0], "product": g["product"][0],
                      "ok": bool(g["conforme"].all()),
                      "failed": g.filter(~pl.col("conforme"))["test"].unique(maintain_order=True).to_list(),
                      "event": sid[0] in refs})
    return sorted(items, key=lambda i: i["date"], reverse=True)


def export_all(latest_df: pl.DataFrame, insp: pl.DataFrame, pmqc: pl.DataFrame, ev: pl.DataFrame,
               out: Path, meta: dict) -> None:
    out = Path(out)
    ev = ev.filter(pl.col("date") >= SINCE)
    ev_stats = {c: (n, d) for c, n, d in ev.group_by("cnpj").agg(pl.len(), pl.col("date").max()).iter_rows()}
    # partition once so the per-station work only touches that station's rows
    insp_by = {k[0]: g for k, g in insp.partition_by("cnpj", as_dict=True).items()}
    pmqc_by = {k[0]: g for k, g in pmqc.partition_by("cnpj", as_dict=True).items()}
    ev_by = {k[0]: g for k, g in ev.partition_by("cnpj", as_dict=True).items()}
    empty_i, empty_p, empty_e = insp.clear(), pmqc.clear(), ev.clear()

    munis: dict[str, dict] = {}
    for cnpj, g in latest_df.partition_by("cnpj", as_dict=True, maintain_order=True).items():
        cnpj = cnpj[0]
        first = g.row(0, named=True)
        mid = muni_id(first["uf"], first["municipio"])
        m = munis.setdefault(mid, {"id": mid, "uf": first["uf"], "municipio": first["municipio"], "stations": []})
        n, last = ev_stats.get(cnpj, (0, None))
        addr = f'{first["street"] or ""}, {first["number"] or ""}'.strip(", ")
        if first["bairro"]:
            addr += f' - {first["bairro"]}'
        m["stations"].append({
            "cnpj": cnpj, "name": first["name"], "address": addr, "bandeira": first["bandeira"],
            "prices": {r["product"]: {"price": r["price"], "date": str(r["date"]), "gap": r["gap"]}
                       for r in g.iter_rows(named=True)},
            "events": {"count": n, "last": str(last) if last else None},
            "record": station_record(cnpj, insp_by.get(cnpj, empty_i), pmqc_by.get(cnpj, empty_p),
                                     ev_by.get(cnpj, empty_e)),
        })
    for mid, m in munis.items():
        _dump(out / "m" / f"{mid}.json", m)
    _dump(out / "municipios.json", sorted(
        ({"id": m["id"], "uf": m["uf"], "municipio": m["municipio"], "n_stations": len(m["stations"])}
         for m in munis.values()), key=lambda x: (x["uf"], x["municipio"])))
    _dump(out / "meta.json", meta)


def swap_in(build: Callable[[Path], None], out: Path) -> None:
    """Run build(tmp_dir) then replace out with it; any exception leaves out untouched."""
    out = Path(out)
    new, bak = out.with_name(out.name + ".new"), out.with_name(out.name + ".bak")
    for p in (new, bak):
        shutil.rmtree(p, ignore_errors=True)
    try:
        new.mkdir(parents=True)
        build(new)
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    if out.exists():
        out.rename(bak)
    try:
        new.rename(out)
    except BaseException:
        if bak.exists():
            bak.rename(out)  # restore previous data before re-raising
        raise
    shutil.rmtree(bak, ignore_errors=True)
