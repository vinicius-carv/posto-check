import re
import unicodedata
from datetime import date, timedelta

_PRODUCTS = {
    "GASOLINA": "gasolina",
    "GASOLINA ADITIVADA": "gasolina_aditivada",
    "ETANOL": "etanol",
    "DIESEL S10": "diesel_s10",
    "DIESEL S500": "diesel_s500",
    "DIESEL": "diesel_s500",
}


def cnpj_digits(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = raw.strip()
    # ANP spreadsheets read as numbers append ".0" and lose leading zeros
    if s.endswith(".0"):
        s = s[:-2]
    digits = re.sub(r"\D", "", s)
    return digits.zfill(14) if 12 <= len(digits) <= 14 else None


def br_float(raw: str | None) -> float | None:
    if raw is None or not raw.strip():
        return None
    try:
        return float(raw.strip().replace(",", "."))
    except ValueError:
        # shortcut: unparseable price becomes null instead of aborting the batch, revisit if ANP changes format
        return None


def canonical_product(raw: str) -> str | None:
    return _PRODUCTS.get(" ".join(raw.upper().split()))


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def slug(s: str) -> str:
    ascii_s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_s.lower()).strip("-")
