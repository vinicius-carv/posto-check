"""python -m posto_check.pipeline --out site/data [--cache data/raw] [--refresh]"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import polars as pl

from posto_check.export import export_all, swap_in
from posto_check.gap import add_gaps, latest
from posto_check.ingest import FISC_URL, AnpBlocked, PMQC_PAGE, SHPC_PAGE, download, pmqc_links, price_links
from posto_check.labels import events, load_rules
from posto_check.normalize import read_inspections, read_pmqc, read_prices

SINCE_YEAR = 2019


def _page(fetch, url, cache, client) -> str:
    return fetch(url, cache, client, force=True).read_text(encoding="utf-8", errors="replace")


def run(out: Path, cache: Path, refresh: bool, fetch=download, results: Path = Path("eval/results.json")) -> dict:
    out, cache = Path(out), Path(cache)

    def build(tmp: Path) -> None:
        with httpx.Client() as c:
            rolling = price_links(_page(fetch, SHPC_PAGE, cache, c))["rolling"]
            pmqc_urls = pmqc_links(_page(fetch, PMQC_PAGE, cache, c), SINCE_YEAR)
            prices = pl.concat([read_prices(fetch(u, cache, c, force=refresh)) for u in rolling])
            insp = read_inspections(fetch(FISC_URL, cache, c, force=refresh))
            # only the newest PMQC file still grows; older ones are final
            pmqc = pl.concat([read_pmqc(fetch(u, cache, c, force=refresh and i == len(pmqc_urls) - 1))
                              for i, u in enumerate(pmqc_urls)])
        ev = events(insp, pmqc, load_rules())
        lat = latest(add_gaps(prices))
        meta.update(
            generated_at=datetime.now(timezone.utc).isoformat(),
            prices_from=str(prices["date"].min()), prices_to=str(prices["date"].max()),
            inspections_to=str(insp["date"].max()), pmqc_to=str(pmqc["date"].max()),
            n_stations=lat["cnpj"].n_unique(), n_municipios=lat.select("uf", "municipio").unique().height,
            finding=json.loads(results.read_text(encoding="utf-8")).get("finding") if results.exists() else None,
        )
        export_all(lat, insp, pmqc, ev, tmp, meta)

    meta: dict = {}
    swap_in(build, out)
    return meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=Path("data/raw"))
    ap.add_argument("--refresh", action="store_true", help="re-download rolling prices, inspections and newest PMQC")
    a = ap.parse_args()
    try:
        print(json.dumps(run(a.out, a.cache, a.refresh), indent=1, ensure_ascii=False))
    except AnpBlocked as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
