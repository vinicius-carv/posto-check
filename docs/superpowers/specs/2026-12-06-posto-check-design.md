# posto-check — design

Date: 2026-12-06 · Status: approved by owner 2026-12-06

## Intent

A pt-BR site for **drivers choosing where to fill up**. Search a municipality, pick a fuel, and see every surveyed station with its **price** next to its **ANP inspection and fuel-quality record**: when it was inspected, what was found, and whether it failed a fuel sample or had a pump measuring wrong. A neutral badge shows how far a station's price sits below the local median.

The data-science core is a question drivers already ask: **"is a price that is much cheaper than its neighbours a warning sign?"** The project tests, on held-out later data, whether stations priced well below the local median are more likely to be caught later with **bad fuel or short volume**. The answer, positive or negative, goes on a methodology page and decides how the badge is worded.

Why it exists (owner's goal): second data-science portfolio project, "to show I can treat data effectively to develop new solutions". Project 1 (pncp-price-check) showed entity matching and robust statistics; this one shows **joining messy public sources at the entity level, defining labels from free-text enforcement records, and an honest out-of-time evaluation of a predictive signal, including selection bias**.

Audience of the repo: international remote roles and Brazilian companies → README English-first with a pt-BR line. Audience of the app: Brazilian drivers → UI in pt-BR.

## Goals

- Search a municipality (the ~416 covered by the ANP weekly survey) → list of stations for a chosen fuel, sorted by price, with brand (bandeira), address and survey date.
- Each station card shows its ANP record since 2019: date, document type (Auto de Infração, Interdição, Apreensão, Notificação, Boletim…), result text, and PMQC fuel-quality tests (date, product, pass/fail, failed parameter). Records are shown **as recorded**, newest first, with a link to the ANP source.
- Highlight on the card, without a score: count and date of the latest **bad-fuel or short-volume** event (definition below).
- Neutral price-gap badge, e.g. "12% abaixo da mediana do município" (wording finalized by the evaluation result, see below).
- Methodology page (pt-BR) with the evaluation: does a large negative price gap predict a later bad-fuel / short-volume event? Effect size with confidence intervals, base rates, caveats.
- Weekly refresh with one local command.
- Live demo URL (Vercel) — only when the owner says so.

## Non-goals (v1)

- Any per-station model score or "risco alto/médio/baixo" label.
- Price forecasting; refinery→pump pass-through analysis.
- Map, geolocation, "near me" (price data has no coordinates).
- GNV and GLP (P13).
- Fines dataset (multas aplicadas): annual, odd encoding, adds little over the Autos de Infração.
- User accounts, alerts, notifications.
- Municipalities outside the ANP weekly survey.

## Anti-goals

- **Accusing a named business.** Never "suspeito", "fraude", "arriscado" for a station. The card shows ANP facts and a price gap; the inference lives on the methodology page, at aggregate level only.
- **Exposing individuals.** The inspection file's `CNPJ/CPF` column holds CPFs for some agents. Drop every record whose identifier is not a 14-digit CNPJ, before anything is written to disk outside `data/raw/`.
- **Overclaiming.** Inspections are targeted, not random. Results must be stated with that bias spelled out; a null or confounded result is reported as such.
- Paid APIs, servers, databases.

## Data sources (verified 2026-12-06 by download; see constraints for access)

Base: `https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/`

| Source | Files | Shape | History / cadence |
|---|---|---|---|
| Retail prices per station (SHPC) | `shpc/qus/ultimas-4-semanas-gasolina-etanol.csv`, `…-diesel-gnv.csv`; monthly `shpc/dsan/YYYY/MM-gasolina-etanol.csv`, `MM-diesel-gnv.csv` (file names vary across years; discover from the landing page); semesters `shpc/dsas/ca/ca-YYYY-0N.(csv\|zip)` | `;`-separated, comma decimal, UTF-8 BOM. Columns: `Regiao - Sigla; Estado - Sigla; Municipio; Revenda; CNPJ da Revenda; Nome da Rua; Numero Rua; Complemento; Bairro; Cep; Produto; Data da Coleta; Valor de Venda; Valor de Compra; Unidade de Medida; Bandeira`. CNPJ formatted with a leading space. `Valor de Compra` empty. Last 4 weeks: 46.5k rows, 5,918 stations, 416 municipalities. | Semesters from 2004, monthly from 2023, weekly survey |
| Inspection actions (Ações de Fiscalização) | `…/paineis-dinamicos-da-anp/arquivos-dados-brutos-do-painel-dinamico-da-fiscalizacao-do-abastecimento-da-sfi/dados-fisc-a-partir-2019.xlsx` (16 MB) | 247k rows, 2019-01-02 → 2026-11-06. Columns: `UF, Município, Bairro, ENDEREÇO, CNPJ/CPF` (digits only), `Agente Econômico, Segmento Fiscalizado, DATA DO DF, Número do Documento, Procedimento de Fiscalização, Resultado`. One document can have several rows (one per result). Filter `Segmento Fiscalizado = Revenda de Combustíveis` (193k rows, 36k CNPJs). | Monthly (~20th), ≥15 days lag |
| Fuel quality monitoring (PMQC) | `pmqc/pmqc_YYYY.zip` (2016–2025), `pmqc/pmqc_2026_MM.zip`; each ZIP has CSV + JSON | `;`-separated, UTF-8. One row per lab test: `DataColeta; IdNumeric` (sample id)`; GrupoProduto; Produto; RazaoSocialPosto; CnpjPosto; Distribuidora; Endereço; Complemento; Bairro; Município; Latitude; Longitude; Uf; RegiaoPolitica; Ensaio; Resultado; UnidadeEnsaio; Conforme` (Sim/Não). 09/2026: 4,164 samples, 1,594 stations, 5.3% of samples with ≥1 failed test. Not an enforcement programme (no fines). | Annual to 2025, monthly in 2026 |

Coverage check (last 4 weeks of prices × inspections since 2019, joined on CNPJ digits): 4,765 of 5,918 priced stations (80%) were inspected; 1,797 (30%) received an Auto de Infração, Interdição or Apreensão.

## Label: "bad fuel or short volume" event

An event at CNPJ *c* on date *d* is any of:

1. **Fiscalização, bad fuel:** `Procedimento` ∈ {Auto de Infração, Auto de Interdição, Auto de Apreensão} and `Resultado` matches a failed-sample pattern (e.g. "Amostra Prova de … Reprovada – …"). ~6.0k rows / 2.8k stations since 2019.
2. **Fiscalização, short volume:** same procedures, `Resultado` about pump metering or volume tampering ("Bomba Medidora – Aferição Irregular", "Interdição por Bomba Medidora com Aferição Irregular", "Utilizar dispositivos que possibilitem a alteração do volume comercializado"). ~3.7k rows / 2.0k stations.
3. **PMQC failure:** a sample (`IdNumeric`) with any test `Conforme = Não`.

Paperwork findings (registration, LMC, stickers, MRC…) are **shown on the card** but are **not events**.

The rule is a list of `Resultado` patterns in a versioned file (`labels.toml`). The builder drafts it from the distinct `Resultado` values; **the owner reviews and freezes it before the evaluation is run** (same discipline as project 1's frozen labels). Changing it afterwards means re-running and saying so.

## Price-gap signal

For each price observation (station, product, survey week): `gap = (price − median) / median`, where the median is over all stations surveyed for the same product, municipality and week (week = ISO week of `Data da Coleta`). Require ≥5 stations in the group; otherwise gap is undefined and no badge is shown. (Checked: in the last 4 weeks, 1,513 of 1,582 Gasolina municipality-weeks had ≥5 stations.)

**Which stations the site lists:** a single week does not cover everyone (4,355–4,643 stations and 389–406 municipalities per week, vs 5,918 / 416 across the 4-week file). The site shows, per station and product, its **latest price within the rolling 4-week file**, with its survey date and the gap from that observation's own week. Products: Gasolina, Gasolina Aditivada, Etanol, Diesel S10, Diesel S500 (each its own group). Per station, the evaluation uses the mean gap over the station's observations in the feature window, per product; the headline uses Gasolina comum.

## Evaluation (the data-science core)

Question: are stations priced far below the local median more likely to have a bad-fuel / short-volume event in the following period?

- **Out-of-time design.** Feature window: one calendar year of weekly prices (main: 2024). Outcome window: the following 12 months (2025). Repeat for 2023→2024 to check stability. Only stations present in the feature window are scored. Data from the outcome window never touches the features.
- **Unit and outcome.** One row per station (CNPJ). Score only stations with ≥4 weekly Gasolina observations in the feature window; feature = mean Gasolina gap. Outcome is **binary**: ≥1 event in the outcome window. Before counting, deduplicate inspection rows by `Número do Documento` and PMQC rows by `IdNumeric`.
- **Product matching.** `events.parquet` carries a `product` column (from the `Resultado` text for inspections, `Produto` for PMQC; `null` for short-volume events). Main outcome: gasoline-related events (gasoline sample failures, PMQC gasoline samples) **plus all short-volume events** (pump problems are not product-specific). Secondary: any-product events, reported alongside.
- **Buckets.** Gap buckets: ≤ −10%, −10% to −5%, −5% to +5%, > +5%. Report, per bucket: stations, events, event rate, rate ratio vs the −5%..+5% bucket, bootstrap 95% CI (resampling stations).
- **Selection bias, stated and measured.** A station with no event may simply not have been inspected. Report three versions:
  - (a) all stations (event = any of 1–3);
  - (b) only stations inspected or sampled in the outcome window (conditional on being looked at). "Looked at" = any inspection document of any kind (paperwork visits and Notificações included) or any PMQC sample;
  - (c) PMQC only, as the less-targeted label (PMQC samples by lab programme, not by enforcement targeting). Denominator: stations with ≥1 PMQC gasoline sample in the outcome window; event = ≥1 such sample failed.
  If cheap stations are inspected more often, (a) inflates the effect; (b) and (c) are the honest checks. Also report the inspection rate per bucket.
- **Controls.** A logistic regression of event ~ gap bucket + UF + bandeira (branded vs bandeira branca) + product availability (number of canonical products the station sells), to see whether the effect survives brand and state. Report odds ratios with CIs. This is a check, not a product feature.
- **Prior record.** Report whether past events (before the feature window) predict future ones, as context, and whether gap adds anything beyond it.
- **Output.** `eval/report.md` (English) and the pt-BR methodology page, with numbers, CIs, base rates and caveats. Negative or confounded results are documented, not dropped.

**How the result changes the site** (decision rule chosen by the owner before evaluation — "strict"; frozen with the labels):
- The finding is shown only if **all three** hold for the ≤ −10% bucket vs the −5%..+5% bucket, on the main (gasoline + short-volume) outcome:
  1. main window 2024→2025: rate-ratio 95% CI entirely above 1 in version (b) **or** (c);
  2. stability window 2023→2024: rate-ratio point estimate above 1 in the same version that passed (1);
  3. logistic regression with controls (main window, same version): odds-ratio 95% CI for the ≤ −10% bucket entirely above 1.
- Version (a) never triggers the finding; the "prior record" analysis is context only.
- If all three hold: badge reads "X% abaixo da mediana do município" with a short tooltip linking to the finding ("postos com preço muito abaixo da mediana tiveram N× mais ocorrências de combustível fora do padrão ou bomba irregular — ver metodologia").
- Otherwise: same neutral badge, tooltip says no association was found in the data. The price is just a price.

## Design

**Pipeline (Python, uv, polars, httpx; mirrors pncp-price-check layout):**
- `ingest` — download raw files to `data/raw/` (GET only; ANP returns 403 to HEAD). Cache by file name; re-download only the rolling 4-week files, the current inspection xlsx and the current PMQC month on refresh.
- `normalize` — parse each source to a tidy parquet: CNPJ as 14 digits, dates as dates, prices as floats, products mapped to the 5 canonical names; drop CPF rows from inspections.
- `labels` — apply `labels.toml` to inspections + PMQC → `events.parquet` (cnpj, date, kind: bad_fuel | short_volume | pmqc_fail, source, detail text).
- `gap` — per (product, municipality, week) medians and station gaps.
- `export` — one JSON per municipality for the latest survey week: stations (name, address, bandeira, prices per product with date and gap) + record (inspection docs grouped by `Número do Documento`, PMQC samples grouped by `IdNumeric`, events flagged). Plus `municipios.json` index for search.
- `evaluate` — builds the study above from the historical price files; writes `eval/report.md` and the numbers the methodology page uses.
- `scripts/refresh.ps1` — runs ingest→export locally (VPN off), then the owner commits and deploys.

**Site (static, pt-BR, vanilla JS like project 1):**
- `index.html`: municipality search (accent-insensitive) → fuel selector → station cards sorted by price.
- Card: name, address, bandeira, price + date, gap badge; "Histórico ANP" section collapsed by default, showing the highlight line ("2 ocorrências de combustível fora do padrão/bomba irregular; última em 03/2025") and the full list on expand.
- `como-calculamos.html`: sources, label rule, evaluation results, caveats, update date.
- Footer: data source attribution (ANP, dados abertos), date of each source, disclaimer that records are ANP's and may have been appealed/resolved.

## Success

- Site works for all surveyed municipalities with data from the latest week.
- Label rule frozen by the owner before the evaluation runs.
- Evaluation report with out-of-time results, CIs, three bias-aware versions and a stability check across two years; README states the finding and its limits.
- Tests on the risky parts: CNPJ normalization, CPF drop, label matching, gap computation, export shape; a JS test for search.
- Refresh is one command on Windows/PowerShell.

## Constraints

- Windows 11, PowerShell. Python via uv.
- gov.br/ANP blocks non-Brazilian IPs (verified: 403 from a Mexico egress, 200 from Brazil). VPN off for any download. GitHub Actions on foreign runners will likely be blocked, so refresh is local.
- ANP returns 403 to HEAD requests; use GET.
- Encodings vary by file (UTF-8 BOM for prices; xlsx for inspections; UTF-8 for PMQC); detect per source.
- No push, GitHub repo or deploy without the owner's explicit permission.
- Code and comments in English; UI and methodology page in pt-BR; README English.

## Approaches considered

1. **Batch pipeline + static JSON + static site on Vercel (chosen).** Matches the weekly data rhythm, no hosting cost, reuses project 1's proven stack. Cost: refresh runs on the owner's machine because of the IP block.
2. API + database (FastAPI + Postgres). Live queries and richer filters, but hosting and upkeep for data that changes weekly; nothing the static version can't do with ~416 small files.
3. Analysis report only (notebook/Quarto). Fastest data-science showcase, but nothing a driver can use; breaks the "as useful as possible" goal.

Core analysis options considered: (A) "too cheap to be true" price-gap study — **chosen**; (B) weekly price forecasting per city; (C) record lookup with no model.
Label options: bad fuel or short volume — **chosen**; bad fuel only; any serious enforcement action.
Presentation options: facts + validated neutral signal — **chosen**; per-station model score; area-level score only.

## Calls made by Claude (owner can override)

- Project name `posto-check`.
- Municipality median as the reference (no coordinates in price data; bairro groups too sparse).
- ≥5 stations per group for a gap; buckets at −10% / −5% / +5%.
- Inspection history from 2019 (the 1998–2018 file is skipped in v1).
- Products: Gasolina, Gasolina Aditivada, Etanol, Diesel S10, Diesel S500.
- Fines dataset out of v1.
- Feature/outcome windows 2024→2025 (main) and 2023→2024 (stability).
- Site lists each station's latest price within the rolling 4-week file; gap vs that observation's own week.
- Station-level binary outcome, deduplicated by document / sample id; ≥4 weekly Gasolina observations to be scored.
- Main outcome = gasoline-related events + all short-volume events; any-product events as secondary.
- "Looked at" for version (b) = any inspection document or PMQC sample; version (c) denominator = stations with a PMQC gasoline sample in the outcome window.
- Regression "product availability" = number of canonical products sold.

## Left to the builder

- Exact module/file names and JSON field names.
- How to discover monthly/semester file URLs (scrape the landing page vs. a URL list).
- Site styling, within pt-BR and accessibility basics.
- Bootstrap iterations, regression library (statsmodels or plain numpy).
