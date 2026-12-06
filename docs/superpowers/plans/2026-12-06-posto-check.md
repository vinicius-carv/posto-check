# posto-check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A pt-BR static site where drivers see each surveyed station's fuel price next to its ANP inspection and fuel-quality record, plus an out-of-time study of whether "too cheap" prices predict bad fuel or short volume.

**Architecture:** A Python batch pipeline (download → normalize → events → price gaps → per-municipality JSON) writes `site/data/`; a vanilla-JS static site reads it. A separate `evaluate` module builds the study from 2023–2025 monthly price files and writes `eval/results.json` + `eval/report.md`; the site reads the finding from `site/data/meta.json`.

**Tech Stack:** Python ≥3.12 via uv; httpx, polars, fastexcel, numpy, statsmodels; pytest (+ xlsxwriter for test fixtures). Vanilla HTML/CSS/JS, `node --test`. Vercel static hosting (deploy only on owner's say-so).

**Spec:** `docs/superpowers/specs/2026-12-06-posto-check-design.md`. Layout and conventions mirror `C:\Users\vinic\Documents\projects\pncp-price-check` (see its `src/pncp_price/pipeline.py`, `export.py` `swap_in`, `scripts/refresh.ps1`, `site/search.js`).

## Global Constraints

- Windows 11, PowerShell. Run Python as `uv run …`; set `$env:PYTHONIOENCODING='utf-8'` in scripts.
- Any real ANP download needs the VPN **off** (ANP answers 403 to non-Brazilian IPs). Use GET only; ANP answers 403 to HEAD.
- Code, comments, README: English. UI, methodology page: pt-BR.
- Never "suspeito", "fraude", "arriscado", "risco" in UI copy about a station. Records shown as ANP recorded them.
- Drop every inspection record whose identifier is not a CNPJ before writing anything outside `data/raw/`.
- No push, GitHub repo or deploy without the owner's explicit permission.
- Git identity is already set in the repo's local config (`vinicius-carv`); check `git config user.name` before the first commit and do not change it. Commit style `feat: …` / `docs: …` / `data: …`; every commit message ends with:
  ```
  Generated with AI

  Co-Authored-By: AI <ai@example.com>
  ```
- `data/` (raw downloads, parquet) is gitignored; `site/data/` and `eval/` are committed.
- Canonical products: `gasolina`, `gasolina_aditivada`, `etanol`, `diesel_s10`, `diesel_s500`. Event product groups: `gasolina`, `etanol`, `diesel`, or null.
- Gap: `(price − median) / median` per (product, uf, municipio, week); week = Monday of the ISO week of the survey date; requires ≥5 stations, else null.
- Buckets: `le_m10` (gap ≤ −0.10), `m10_m5` (−0.10 < gap ≤ −0.05), `m5_p5` (−0.05 < gap ≤ 0.05, reference), `gt_p5` (gap > 0.05).

## Review Focus

1. **CNPJs with leading zeros, read from xlsx as numbers** (e.g. `8220930000162.0`) must become `08220930000162`, not be dropped as a CPF nor fail to join — tests in Tasks 1 and 3.
2. **A priced station with no ANP record** must render "Sem registros da ANP desde 2019" and count as zero events, not error or vanish — tests in Tasks 6 and 8.
3. **Municipality-week with <5 stations for a product** must give no gap and no badge, while the price still shows — tests in Tasks 5 and 8.
4. **Older files with different encoding or headers** (latin-1 monthly CSVs, PMQC 2019 ZIP) must decode correctly or fail loudly naming the file and the missing column, never silently yield empty frames — tests in Task 3 plus its real-file smoke step.
5. **VPN on / ANP 403** must stop with a clear message ("ANP returned 403 — is the VPN on?") and leave the previous `site/data` untouched — tests in Tasks 2 and 7.

---

### Task 1: Scaffold + shared parsing helpers

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/posto_check/__init__.py`, `src/posto_check/util.py`, `tests/test_util.py`

**Interfaces:**
- Produces:
  - `cnpj_digits(raw: str | None) -> str | None` — strip a trailing `.0`, then non-digits; if 12–14 digits, `zfill(14)`; else `None` (CPF or junk).
  - `br_float(raw: str | None) -> float | None` — `"7,19"` → `7.19`; empty → `None`.
  - `canonical_product(raw: str) -> str | None` — `GASOLINA`→`gasolina`, `GASOLINA ADITIVADA`→`gasolina_aditivada`, `ETANOL`→`etanol`, `DIESEL S10`→`diesel_s10`, `DIESEL S500` or `DIESEL`→`diesel_s500`, anything else (GNV, GLP) → `None`. Case/space-insensitive.
  - `week_start(d: date) -> date` — Monday of d's ISO week.
  - `slug(s: str) -> str` — lowercase, accents stripped, non-alnum runs → `-`, trimmed.

- [ ] **Step 1: Create `pyproject.toml`** mirroring pncp-price-check's (hatchling, `packages = ["src/posto_check"]`, `testpaths = ["tests"]`), name `posto-check`, deps `httpx, polars, fastexcel, numpy, statsmodels`, dev group `pytest, xlsxwriter`. `.gitignore`: `data/`, `.venv/`, `__pycache__/`, `.pytest_cache/`. Run `uv sync`; expected: exit 0.

- [ ] **Step 2: Write failing tests in `tests/test_util.py`**

```python
from datetime import date
from posto_check.util import cnpj_digits, br_float, canonical_product, week_start, slug

def test_cnpj_formatted_with_space(): assert cnpj_digits(" 08.220.930/0001-62") == "08220930000162"
def test_cnpj_numeric_lost_leading_zero(): assert cnpj_digits("8220930000162.0") == "08220930000162"
def test_cpf_dropped(): assert cnpj_digits("12345678901") is None
def test_cnpj_none(): assert cnpj_digits(None) is None
def test_br_float(): assert br_float("7,19") == 7.19 and br_float("") is None
def test_products():
    assert canonical_product("GASOLINA ADITIVADA") == "gasolina_aditivada"
    assert canonical_product("diesel s10") == "diesel_s10"
    assert canonical_product("DIESEL") == "diesel_s500"
    assert canonical_product("GNV") is None
def test_week_start(): assert week_start(date(2026, 12, 3)) == date(2026, 11, 30)
def test_slug(): assert slug("São João del-Rei") == "sao-joao-del-rei"
```

- [ ] **Step 3:** `uv run pytest tests/test_util.py -v` → FAIL (module not found).
- [ ] **Step 4: Implement the five functions in `src/posto_check/util.py`** (stdlib `unicodedata` for accents).
- [ ] **Step 5:** `uv run pytest tests/test_util.py -v` → all PASS.
- [ ] **Step 6: Commit** `feat: scaffold and parsing helpers` (repo already initialised).

---

### Task 2: Ingest — discover links and download with cache

**Files:**
- Create: `src/posto_check/ingest.py`, `tests/test_ingest.py`, `tests/fixtures/shpc.html`, `tests/fixtures/pmqc.html`

**Interfaces:**
- Produces:
  - Constants: `SHPC_PAGE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis"`, `PMQC_PAGE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/pmqc-programa-de-monitoramento-da-qualidade-dos-combustiveis"`, `FISC_URL = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/paineis-dinamicos-da-anp/arquivos-dados-brutos-do-painel-dinamico-da-fiscalizacao-do-abastecimento-da-sfi/dados-fisc-a-partir-2019.xlsx"`. (Verified 2026-12-06: both landing pages list every file as a plain `href`.)
  - `class AnpBlocked(RuntimeError)` — message `"ANP returned 403 — is the VPN on? ({url})"`.
  - `links(html: str, pattern: str) -> list[str]` — unique `href` values matching regex, sorted.
  - `price_links(html: str) -> dict` — `{"rolling": [qus gasolina-etanol URL, qus diesel-gnv URL], "monthly": {(year, month): [urls…]}}` from `shpc/qus/` and `shpc/dsan/YYYY/` hrefs; keep only files whose name contains `gasolina` or `diesel`; month = the 1–2 digit number in the file name (`precos-diesel-gnv-01.csv`, `11-gasolina-etanol.csv`).
  - `pmqc_links(html: str, since_year: int) -> list[str]` — `pmqc_YYYY.zip` and `pmqc_YYYY_MM.zip` with year ≥ since_year, chronological.
  - `download(url: str, cache: Path, client: httpx.Client, force: bool = False) -> Path` — path `cache / <last URL segment>`; skip if exists and not force; GET with 300 s timeout, browser-like User-Agent, follow redirects; write to `*.part` then rename; 403 → `AnpBlocked`; other non-200 → `httpx.HTTPStatusError`.

- [ ] **Step 1: Fixtures.** Trimmed HTML with hrefs: two `shpc/qus/ultimas-4-semanas-{gasolina-etanol,diesel-gnv}.csv`, one `ultimas-4-semanas-glp.csv`, monthly `shpc/dsan/2023/precos-diesel-gnv-01.csv`, `shpc/dsan/2026/11-gasolina-etanol.csv`, `shpc/dsan/2026/11-glp.csv`; PMQC `pmqc_2018.zip`, `pmqc_2025.zip`, `pmqc_2026_09.zip`, `pmqc-tutorial.pdf`.
- [ ] **Step 2: Failing tests** (`httpx.MockTransport` for downloads):
  - `test_price_links_rolling_and_monthly`: rolling has 2 URLs; keys `(2023, 1)` and `(2026, 11)` present; no URL containing `glp`.
  - `test_pmqc_links_since`: `pmqc_links(html, 2019)` == [`…pmqc_2025.zip`, `…pmqc_2026_09.zip`].
  - `test_download_caches`: second call with a transport that would fail returns the same path without a request.
  - `test_download_force_refetches`.
  - `test_download_403_raises_blocked`: `pytest.raises(AnpBlocked, match="VPN")`, and no file (nor `.part`) left in cache.
- [ ] **Step 3:** `uv run pytest tests/test_ingest.py -v` → FAIL.
- [ ] **Step 4: Implement** the functions above in `ingest.py`.
- [ ] **Step 5:** tests PASS.
- [ ] **Step 6: Commit** `feat: ANP link discovery and cached download`.

---

### Task 3: Normalize the three sources

**Files:**
- Create: `src/posto_check/normalize.py`, `tests/test_normalize.py`, `tests/fixtures/prices_utf8bom.csv`, `tests/fixtures/prices_latin1.csv`

**Interfaces:**
- Consumes: `util.cnpj_digits`, `br_float`, `canonical_product`.
- Produces (each returns `pl.DataFrame` with exactly these columns):
  - `read_prices(path: Path) -> [cnpj, name, street, number, bairro, municipio, uf, cep, bandeira, product, date, price]` — `;`-separated; decode `utf-8-sig`, fall back to `latin-1`; columns by header (`CNPJ da Revenda`, `Revenda`, `Nome da Rua`, `Numero Rua`, `Bairro`, `Municipio`, `Estado - Sigla`, `Cep`, `Bandeira`, `Produto`, `Data da Coleta` as `%d/%m/%Y`, `Valor de Venda`); accepts a `.zip` holding one CSV; drops rows with product `None` or null price.
  - `read_inspections(path: Path) -> [cnpj, date, doc, procedure, result, municipio, uf]` — xlsx, all columns read as strings; `DATA DO DF` → date; `doc` = `Número do Documento` without `.0`; keeps only `Segmento Fiscalizado == "Revenda de Combustíveis"`; drops rows where `cnpj_digits` is None.
  - `read_pmqc(path: Path) -> [cnpj, date, sample_id, group, product, test, conforme, municipio, uf]` — the ZIP's CSV (`;`, `utf-8-sig`, latin-1 fallback); `group` = `GrupoProduto` lowercased, kept only if in `gasolina|etanol|diesel` (prefix match, e.g. "Óleo Diesel" → `diesel`); `conforme` = `Conforme == "Sim"`.
  - `class SchemaError(ValueError)` — raised by every reader when a required header is missing; message names the file and the missing columns.

- [ ] **Step 1: Fixtures.** `prices_utf8bom.csv`: spec header + 7 rows (one is `GNV`, CNPJ with a leading space). `prices_latin1.csv`: same header, latin-1, an `ETANOL` row in `SÃO PAULO`. Inspections xlsx and PMQC zip are built inside the tests (`pl.DataFrame.write_excel`, `zipfile`): inspections include a revenda row whose CNPJ cell is the number `8220930000162`, a CPF row `12345678901`, a `Revenda de GLP` row.
- [ ] **Step 2: Failing tests:**
  - `test_prices_utf8bom`: 6 rows; `cnpj[0] == "08220930000162"`; `price` Float64; `date` Date.
  - `test_prices_latin1`: `municipio` contains `"SÃO PAULO"`.
  - `test_prices_missing_column_raises`: no `Valor de Venda` → `pytest.raises(SchemaError, match="Valor de Venda")`.
  - `test_inspections_cnpj_zero_and_cpf_drop`: only revenda rows; no CPF row; `"08220930000162"` present.
  - `test_pmqc_reads_zip`: `group` ⊆ {gasolina, etanol, diesel}; `conforme` Boolean.
- [ ] **Step 3:** FAIL. **Step 4:** implement. **Step 5:** PASS.
- [ ] **Step 6: Real-file smoke check (VPN off).** Using Task 2, download into `data/raw/`: both rolling CSVs, one 2023 and one 2025 monthly gasolina file, `FISC_URL`, `pmqc_2019.zip`, `pmqc_2026_09.zip`; read each, print shape and null counts. Expected: no `SchemaError`; rolling gasolina-etanol ≈46k rows; inspections ≈193k rows. If an older file uses different headers, add a header-alias map to the reader with a fixture test for it.
- [ ] **Step 7: Commit** `feat: normalize prices, inspections and PMQC`.

---

### Task 4: Labels — events from inspections and PMQC (owner gate)

**Files:**
- Create: `labels.toml`, `src/posto_check/labels.py`, `tests/test_labels.py`

**Interfaces:**
- Consumes: frames from `read_inspections`, `read_pmqc`.
- Produces:
  - `labels.toml` (draft; owner freezes):
    ```toml
    frozen = ""   # owner sets "YYYY-MM-DD" after review; evaluate refuses to run while empty
    procedures = ["Auto de Infração", "Auto de Interdição", "Auto de Apreensão"]
    [patterns]    # case-insensitive regexes on Resultado
    bad_fuel = ["Amostra .*Reprovada"]
    short_volume = ["Bomba Medidora.*Aferição Irregular", "altera[çc][ãa]o do volume comercializado"]
    [product]     # regex on Resultado → event product group (bad_fuel only)
    gasolina = "gasolina"
    etanol = "etanol"
    diesel = "diesel"
    ```
  - `load_rules(path: Path = Path("labels.toml")) -> dict`.
  - `fisc_events(insp, rules) -> pl.DataFrame[cnpj, date, kind, product, source, ref, detail]` — `kind` ∈ {`bad_fuel`, `short_volume`}; `product` null for short_volume; `source="fisc"`; `ref=doc`; `detail=result`; dedup on (doc, kind, product).
  - `pmqc_events(pmqc) -> same columns` — one row per failed `sample_id`, `kind="pmqc_fail"`, `product=group`, `source="pmqc"`, `ref=sample_id`, `detail` = failed test names joined by `"; "`.
  - `events(insp, pmqc, rules) -> same columns` — concat.
  - CLI `uv run python -m posto_check.labels --dump data/raw/dados-fisc-a-partir-2019.xlsx` → `eval/resultados.csv` with `resultado, procedure, rows, stations, kind_assigned`, sorted by rows desc.

- [ ] **Step 1: Failing tests:**
  - `test_bad_fuel_gasoline`: `"Amostra Prova de Gasolina Reprovada - percentual de etanol"` under `Auto de Infração` → one event, `bad_fuel`, product `gasolina`.
  - `test_short_volume_no_product`: `"Interdição por Bomba Medidora com Aferição Irregular"` under `Auto de Interdição` → `short_volume`, product null.
  - `test_paperwork_not_event`: `"LMC - Não apresentação / Apresentação em desacordo"` under `Auto de Infração` → 0 events.
  - `test_wrong_procedure_not_event`: failed-sample text under `Notificação` → 0 events.
  - `test_dedup_by_doc`: two identical rows, same doc → 1 event.
  - `test_pmqc_one_event_per_failed_sample`: sample with tests Sim, Não, Não → 1 event whose detail has both failed test names; an all-Sim sample → 0.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5: Dump for review.** Run the `--dump` CLI on the real file. Expected: `eval/resultados.csv` exists; bad_fuel ≈6k rows, short_volume ≈3.7k rows (spec's since-2019 figures).
- [ ] **Step 6: Commit** `feat: event labels from inspections and PMQC` (include `eval/resultados.csv`).
- [ ] **Step 7: OWNER GATE — stop and ask.** Ask the owner (pt-BR) to review `eval/resultados.csv` and `labels.toml`, adjust patterns, and freeze by setting `frozen = "<date>"`. Task 9's real run must not start while `frozen` is empty. Tasks 5–8 may proceed meanwhile.

---

### Task 5: Price gaps

**Files:**
- Create: `src/posto_check/gap.py`, `tests/test_gap.py`

**Interfaces:**
- Consumes: `read_prices` frame; `util.week_start`.
- Produces:
  - `MIN_GROUP = 5`
  - `add_gaps(prices) -> prices + [week, median, n_group, gap]` — group key (product, uf, municipio, week); before the median, keep one price per (cnpj, product, week): the latest date; `gap` null when `n_group < MIN_GROUP`.
  - `latest(prices_with_gaps) -> one row per (cnpj, product)`, the most recent `date`.

- [ ] **Step 1: Failing tests:**
  - `test_gap_value`: 5 stations at 5.00, 6.00, 6.00, 6.00, 7.00 → station at 5.00 has `gap == pytest.approx(-1/6)`.
  - `test_small_group_no_gap`: 4 stations → all `gap` null, prices kept.
  - `test_groups_split_by_week_and_product`: same municipality, two weeks → different medians.
  - `test_same_name_other_uf_separate`: `BOM JESUS`/PI and `BOM JESUS`/RS not pooled.
  - `test_latest_picks_most_recent`.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5: Commit** `feat: weekly municipal price gaps`.

---

### Task 6: Export per-municipality JSON

**Files:**
- Create: `src/posto_check/export.py`, `tests/test_export.py`

**Interfaces:**
- Consumes: `latest(...)`, inspections, PMQC, `events(...)`, `util.slug`.
- Produces:
  - `muni_id(uf: str, municipio: str) -> str` — `f"{uf.lower()}-{slug(municipio)}"`.
  - `station_record(cnpj, insp, pmqc, ev) -> list[dict]` — newest first; inspection items `{"type": "fiscalizacao", "date": "YYYY-MM-DD", "doc", "procedure", "results": [str], "event": bool}` grouped by doc; PMQC items `{"type": "pmqc", "date", "sample", "product", "ok": bool, "failed": [test names]}` grouped by sample.
  - `export_all(latest_df, insp, pmqc, ev, out: Path, meta: dict) -> None` — writes `out/m/<muni_id>.json`:
    ```json
    {"id": "sp-sao-paulo", "uf": "SP", "municipio": "SÃO PAULO",
     "stations": [{"cnpj": "…", "name": "…", "address": "street, number - bairro", "bandeira": "…",
       "prices": {"gasolina": {"price": 6.19, "date": "2026-12-01", "gap": -0.04}},
       "events": {"count": 2, "last": "2025-03-14"},
       "record": []}]}
    ```
    plus `out/municipios.json` (`[{"id", "uf", "municipio", "n_stations"}]`, sorted by uf then municipio) and `out/meta.json` (= `meta`). Events/record use 2019-01-01 onward only.
  - `swap_in(build: Callable[[Path], None], out: Path) -> None` — copy pncp-price-check's `export.swap_in` (build in a temp sibling, replace `out` only on success).

- [ ] **Step 1: Failing tests:**
  - `test_station_without_record`: → `record == []`, `events == {"count": 0, "last": None}`.
  - `test_record_grouped_and_sorted`: two rows same doc → one item with 2 results; newest first.
  - `test_event_flag_on_doc`: doc with a bad-fuel result → `event: true`.
  - `test_files_written`: `m/sp-sao-paulo.json`, `municipios.json`; distinct ids for same-name municipalities in two UFs.
  - `test_no_cpf_in_output`: no standalone 11-digit number in any written JSON.
  - `test_swap_in_keeps_old_on_failure`: `build` raises → old `out` unchanged.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5: Commit** `feat: per-municipality JSON export`.

---

### Task 7: Pipeline CLI + weekly refresh script

**Files:**
- Create: `src/posto_check/pipeline.py`, `scripts/refresh.ps1`, `tests/test_pipeline.py`

**Interfaces:**
- Consumes: Tasks 2–6.
- Produces:
  - `run(out: Path, cache: Path, refresh: bool, fetch=download) -> dict` — fetch both landing pages, rolling price CSVs (force if `refresh`), `FISC_URL` (force if `refresh`), PMQC ZIPs since 2019 (force only the newest if `refresh`); normalize; `events(…, load_rules())`; `add_gaps` + `latest`; `swap_in` around `export_all`. Returns `meta` = `{"generated_at", "prices_from", "prices_to", "inspections_to", "pmqc_to", "n_stations", "n_municipios", "finding"}`; `finding` = `eval/results.json["finding"]` if that file exists, else `None`.
  - CLI `python -m posto_check.pipeline --out site/data [--cache data/raw] [--refresh]`.
  - `scripts/refresh.ps1` — same shape as pncp's: run with `--refresh`, `git add site/data`, commit `data: weekly refresh <date>` only if something besides `meta.json` changed, never push, print "Review, then push yourself".

- [ ] **Step 1: Failing tests** (fake `fetch` copying fixtures into the cache):
  - `test_run_end_to_end_fixtures`: `out/municipios.json` non-empty; `meta["n_stations"] > 0`; `meta["finding"] is None` without `eval/results.json`.
  - `test_blocked_leaves_site_untouched`: fake fetch raises `AnpBlocked` → exception propagates; pre-existing `out/marker.txt` still present.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5: Real run (VPN off):** `uv run python -m posto_check.pipeline --out site/data`. Expected: ≈416 files in `site/data/m/`, `n_stations` ≈5,900.
- [ ] **Step 6: Commit** `feat: pipeline and weekly refresh script`, then `data: first export`.

---

### Task 8: Static site (pt-BR)

**Files:**
- Create: `site/index.html`, `site/app.js`, `site/search.js`, `site/search.test.js`, `site/card.js`, `site/card.test.js`, `site/style.css`, `site/como-calculamos.html`, `vercel.json` (copy pncp's)

**Interfaces:**
- Consumes: `site/data/municipios.json`, `site/data/m/<id>.json`, `site/data/meta.json`.
- Produces:
  - `search(q, idx) -> Muni[]` (`search.js`, ES module) — accent/case-insensitive AND of words over `municipio + " " + uf`, ranked by `n_stations` desc, max 20.
  - `badge(gap, finding) -> {text, tip} | null` (`card.js`) — null gap → null; gap < 0 → `` `${Math.round(-gap*100)}% abaixo da mediana do município` ``; gap ≥ 0 → `` `${Math.round(gap*100)}% acima da mediana do município` ``; `tip` = `finding.sentence` when `finding?.shown`, else `"Não encontramos associação entre preço baixo e ocorrências nos dados — ver metodologia."`.
  - `highlight(events) -> string` (`card.js`) — count 0 → `"Sem ocorrências de combustível fora do padrão ou bomba irregular desde 2019"`; 1 → `"1 ocorrência de combustível fora do padrão ou bomba irregular; última em MM/AAAA"`; n>1 → `"n ocorrências … ; última em MM/AAAA"`.
  - `RECORD_EMPTY = "Sem registros da ANP desde 2019"` (`card.js`).
  - Page: search → municipality → fuel `<select>` (Gasolina comum, Gasolina aditivada, Etanol, Diesel S10, Diesel S500) → cards sorted by price asc; stations without that fuel hidden. Card: name, address, bandeira, price `R$ 6,19`, survey date, badge (with `title`/tooltip), highlight line, `<details>` "Histórico ANP" listing record items (date, procedure or "Análise de qualidade (PMQC)", results or failed tests; event items visually marked) or `RECORD_EMPTY`. Footer: source dates from `meta.json`, "Dados da ANP (dados abertos). Registros podem ter sido contestados ou resolvidos.", link to `como-calculamos.html`.
  - `como-calculamos.html` sections: Fontes; O que conta como ocorrência; Como calculamos a diferença de preço; O que os dados mostram (placeholder, filled in Task 10); Limitações.

- [ ] **Step 1: Failing tests** (`node --test site/`):
  - search: `"sao paulo"` finds `SÃO PAULO`; `"bom jesus rs"` returns only the RS entry; `"xyz"` → `[]`.
  - badge: `badge(null, null) === null`; `badge(-0.123, null).text === "12% abaixo da mediana do município"`; `badge(-0.2, {shown: true, sentence: "X"}).tip === "X"`.
  - highlight: 0, 1 and 3 events with `last: "2025-03-14"` → exact strings above (`03/2025`); `RECORD_EMPTY` exact.
  - copy guard: none of `/suspeit|fraude|arriscad|risco/i` in `card.js`, `app.js`, `index.html`.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5: Manual check.** `uv run python -m http.server -d site 8000`, open a large city and a small one with <5 stations: badge absent where gap is null while price shows; a station with no record shows `RECORD_EMPTY`. Screenshot both for the owner.
- [ ] **Step 6: Commit** `feat: pt-BR static site`.

---

### Task 9: Evaluation — "too cheap to be true" study (needs frozen labels)

**Files:**
- Create: `src/posto_check/evaluate.py`, `tests/test_evaluate.py`

**Interfaces:**
- Consumes: `price_links`, `pmqc_links`, `download`, `read_prices`, `read_inspections`, `read_pmqc`, `events`, `load_rules`, `add_gaps`.
- Produces:
  - `bucket(gap: float) -> str` — edges from Global Constraints.
  - `station_features(prices_with_gaps, start, end) -> [cnpj, uf, branca, n_products, n_weeks, mean_gap, bucket]` — gap from `gasolina` rows with non-null gap; require `n_weeks ≥ 4`; `branca = bandeira == "BRANCA"` (most recent in window); `n_products` = distinct canonical products in window.
  - `outcomes(ev, insp, pmqc, start, end) -> [cnpj, ev_main, ev_any, looked_at, pmqc_gas_sampled, pmqc_gas_fail]` — `ev_main`: ≥1 event with kind `short_volume`, or product `gasolina` (bad_fuel or pmqc_fail); `ev_any`: ≥1 event of any kind; `looked_at`: any inspection doc or PMQC sample; PMQC columns from gasoline samples only. Missing stations → all False.
  - `rate_table(df, outcome: str, n_boot: int = 2000, seed: int = 0) -> list[dict]` — per bucket `{bucket, n, events, rate, rr, rr_lo, rr_hi}`; rr vs `m5_p5`; 95% CI by resampling stations with replacement (numpy); rr fields `None` when the reference rate is 0.
  - `versions(feat, out) -> dict` — `"a"`: all stations, `ev_main`; `"b"`: `looked_at` only, `ev_main`; `"c"`: `pmqc_gas_sampled` only, `pmqc_gas_fail`; `"a_any"`: all, `ev_any`; `"inspection_rate"`: share `looked_at` per bucket.
  - `regression(df, outcome: str) -> dict | None` — statsmodels `Logit` with formula `y ~ C(bucket, Treatment('m5_p5')) + C(uf) + branca + n_products`; returns `{"or", "lo", "hi"}` for `le_m10` (exp of coef and 95% CI); on non-convergence/separation returns `None` and the reason is logged into results.
  - `decide(main: dict, stability: dict, reg: dict) -> dict` — the spec's strict rule: for v in ("b", "c"): main[v] `le_m10.rr_lo > 1` **and** stability[v] `le_m10.rr > 1` **and** `reg[v]["lo"] > 1` → `{"shown": True, "version": v, "rr": …, "sentence": "Postos com gasolina 10% ou mais abaixo da mediana do município tiveram {rr:.1f}× mais ocorrências de combustível fora do padrão ou bomba irregular no ano seguinte (ver metodologia)."}` (decimal comma in the sentence); otherwise `{"shown": False, "reason": "<first failed condition per version>"}`.
  - CLI `python -m posto_check.evaluate --cache data/raw --out eval` — exits 2 with a message if `labels.toml` `frozen` is empty; main windows: features 2024-01-01..2024-12-31 → outcomes 2025-01-01..2025-12-31; stability: 2023 → 2024; regression on main window for versions b and c; "prior record" context: table of stations with any event before the feature window vs not (same main outcome), and the version-b regression re-fit with a `prior` covariate added, reporting the `le_m10` OR with and without it (does the gap add anything beyond past record?). Context only; not used by `decide`. Writes `eval/results.json` (`main, stability, regression, prior, finding, labels_frozen, generated_at`) and `eval/report.md` (English tables + caveats: targeted inspections, PMQC sampling, stations outside the survey, municipality-median reference).

- [ ] **Step 1: Failing tests** (synthetic frames, no network):
  - `test_bucket_edges`: `-0.10→le_m10`, `-0.0999→m10_m5`, `-0.05→m10_m5`, `0.05→m5_p5`, `0.0501→gt_p5`.
  - `test_features_require_4_weeks`: station with 3 weekly observations excluded.
  - `test_outcome_window_excludes_feature_period`: event dated inside the feature window → `ev_main` False.
  - `test_ev_main_ignores_etanol_bad_fuel`: only an etanol bad_fuel → `ev_main` False, `ev_any` True.
  - `test_rate_table_known_rr`: le_m10 10/100, m5_p5 5/100 → `rr == 2.0` and `rr_lo < 2 < rr_hi`.
  - `test_rr_none_when_reference_zero`.
  - `test_decide_requires_all_three`: all pass on "b" → shown, version "b"; stability fails → not shown, reason mentions stability; only version "a" passes → not shown.
  - `test_cli_refuses_unfrozen`: temp `labels.toml` with `frozen = ""` → exit code 2.
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** PASS.
- [ ] **Step 5: Real run (VPN off, labels frozen).** `uv run python -m posto_check.evaluate --cache data/raw --out eval` in the background (downloads 2023–2025 monthly files). Expected: `eval/results.json`, `eval/report.md`; report lists n per bucket for every version.
- [ ] **Step 6: Commit** `feat: price-gap evaluation`, then `docs: evaluation results`.

---

### Task 10: Methodology page, finding on the site, README

**Files:**
- Modify: `site/como-calculamos.html`
- Create: `README.md`

- [ ] **Step 1:** Re-run `uv run python -m posto_check.pipeline --out site/data`; check `meta.json` `finding` equals `eval/results.json` `finding`.
- [ ] **Step 2: Fill "O que os dados mostram"** (pt-BR) from `eval/results.json`: main table per version (postos, ocorrências, taxa, razão com IC 95%), stability, regression, the rule's verdict and why, limitations (fiscalização direcionada, PMQC amostral, mediana municipal, postos fora da pesquisa). Numbers copied from the JSON, one decimal.
- [ ] **Step 3: README.md** (English, one pt-BR line on top): what and for whom; data sources with URLs; the question and headline result with CIs and the selection-bias caveat; how labels were frozen; how to run (`uv sync`, pipeline, evaluate, `scripts/refresh.ps1`, VPN note); tests (`uv run pytest`, `node --test site/`); layout; "Live demo: not deployed yet".
- [ ] **Step 4: Verify:** `uv run pytest -v` and `node --test site/` → all pass; local site tooltip matches `finding`.
- [ ] **Step 5: Commit** `docs: methodology page and README`.
- [ ] **Step 6: STOP.** Report to the owner. GitHub repo, push and Vercel deploy only on explicit permission.
