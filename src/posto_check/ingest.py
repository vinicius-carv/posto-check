import re
from pathlib import Path

import httpx

_BASE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/"
SHPC_PAGE = _BASE + "dados-abertos/serie-historica-de-precos-de-combustiveis"
PMQC_PAGE = _BASE + "dados-abertos/pmqc-programa-de-monitoramento-da-qualidade-dos-combustiveis"
FISC_URL = (
    _BASE + "paineis-dinamicos-da-anp/arquivos-dados-brutos-do-painel-dinamico-"
    "da-fiscalizacao-do-abastecimento-da-sfi/dados-fisc-a-partir-2019.xlsx"
)

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class AnpBlocked(RuntimeError):
    pass


def links(html: str, pattern: str) -> list[str]:
    hrefs = re.findall(r'href="([^"]+)"', html)
    return sorted({h for h in hrefs if re.search(pattern, h)})


def _wanted(url: str) -> bool:
    name = url.rsplit("/", 1)[1]
    return "gasolina" in name or "diesel" in name


def price_links(html: str) -> dict:
    rolling = [u for u in links(html, r"shpc/qus/") if _wanted(u)]
    monthly: dict[tuple[int, int], list[str]] = {}
    for u in links(html, r"shpc/dsan/\d{4}/"):
        if not _wanted(u):
            continue
        year = int(re.search(r"dsan/(\d{4})/", u).group(1))
        # first 1-2 digit number in the name; file names may also embed the year
        month = int(re.search(r"(?<!\d)(\d{1,2})(?!\d)", u.rsplit("/", 1)[1]).group(1))
        monthly.setdefault((year, month), []).append(u)
    return {"rolling": rolling, "monthly": monthly}


def pmqc_links(html: str, since_year: int) -> list[str]:
    def key(u):
        m = re.search(r"pmqc_(\d{4})(?:_(\d{2}))?\.zip$", u)
        return int(m.group(1)), int(m.group(2) or 0)

    found = [u for u in links(html, r"pmqc_\d{4}(_\d{2})?\.zip$") if key(u)[0] >= since_year]
    return sorted(found, key=key)


def download(url: str, cache: Path, client: httpx.Client, force: bool = False) -> Path:
    *_, parent, name = url.split("/")
    # ANP reuses monthly file names across years, so key those by year
    dest = cache / parent / name if re.fullmatch(r"\d{4}", parent) else cache / name
    if dest.exists() and not force:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = client.get(url, timeout=300, headers={"User-Agent": _UA}, follow_redirects=True)
    if r.status_code == 403:
        raise AnpBlocked(f"ANP returned 403 — is the VPN on? ({url})")
    r.raise_for_status()
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(r.content)
    part.replace(dest)
    return dest
