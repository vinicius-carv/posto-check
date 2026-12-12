# posto-check

**Site:** https://posto.vinicius-carv.com.br

Preço do combustível ao lado do histórico de fiscalização e qualidade da ANP, por posto, e um estudo sobre postos muito abaixo da mediana de preço.

For drivers in Brazil: pick a municipality and see each gas station's latest fuel price next to what ANP (the national fuel regulator) has published about it since 2019: inspection records and fuel-quality samples. Static site (vanilla JS) backed by a Python batch pipeline; no server, no paid API.

![Campinas – SP: stations from cheapest to most expensive, with ANP inspection and quality history](docs/screenshot.png)

## Data sources

All ANP open data, base `https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/`:

- Retail prices per station (weekly survey, SHPC): `shpc/qus/` (last 4 weeks), `shpc/dsan/YYYY/` (monthly).
- Inspection actions (Ações de Fiscalização, since 2019): `paineis-dinamicos-da-anp/arquivos-dados-brutos-do-painel-dinamico-da-fiscalizacao-do-abastecimento-da-sfi/dados-fisc-a-partir-2019.xlsx`.
- Fuel quality monitoring (PMQC): `pmqc/pmqc_YYYY.zip`.

ANP answers 403 to non-Brazilian IPs and to HEAD requests; downloads use GET.

## The question and the result

Are stations priced at least 10% below the municipality median more likely to have a later bad-fuel or short-volume event? Out-of-time design: features from one year of weekly gasoline prices, outcome in the following year (main: 2024 to 2025; stability: 2023 to 2024).

Headline (version b, stations inspected or PMQC-sampled in the outcome year): the 66 stations at least 10% below the median had 14 events, a rate ratio of 5.7 (95% CI 2.9 to 8.9) against stations within 5% of the median. With state, brand and product-count controls the odds ratio is 4.8 (95% CI 2.3 to 9.9). The bucket is small, so these are wide point estimates.

**The finding is São Paulo only.** In the main window every station in the ≥10%-below bucket is in SP (version b: 66/66 stations, 14/14 events, 35 municipalities; version a: 100/100; version c: 29/29). Stability window: SP 38 and GO 1 (b). So the sentence is scoped ("No estado de SP, …"), `finding.ufs = ["SP"]`, and the site shows it only in SP municipalities; elsewhere it shows a neutral line. Rule: when ≤3 UFs hold ≥90% of the winning version's ≥10%-below stations, the finding is scoped to them. Per-UF tables are in `eval/report.md` and on the methodology page.

This is an association, not proof that a cheap station is irregular: ANP inspections are targeted, not random, and cheaper stations were looked at more often (66% vs 50%). The PMQC-only check (version c, the less targeted label) did not confirm the result in the stability window (0 events among 12 stations). The site shows the finding only because a rule fixed before the run was met; the methodology page (`site/como-calculamos.html`, pt-BR) and `eval/report.md` give all tables.

## Labels

An "event" is bad fuel ("Amostra ... Reprovada", "... fora das especificações"), short volume (pump metering irregular, volume tampering), or a failed PMQC sample. Paperwork findings are shown on the card but not counted. The rules in `labels.toml` were frozen by the owner on 2026-12-06, before the evaluation was run.

Privacy: inspection records whose identifier is not a CNPJ are dropped before anything is written outside `data/raw/`, and CPFs embedded in station names are stripped.

## How to run

```powershell
uv sync
uv run python -m posto_check.pipeline --out site/data    # downloads (cached in data/raw), writes the static JSON
uv run python -m posto_check.evaluate                    # writes eval/results.json and eval/report.md
scripts/refresh.ps1                                      # weekly refresh: re-download, rebuild site/data, commit (never pushes)
```

After re-running `evaluate`, re-run the pipeline (so `site/data/meta.json` carries the new finding) and update the numbers on `site/como-calculamos.html` and in this README by hand from `eval/results.json`; they are not generated.

Turn the VPN off before any ANP download. Serve `site/` with any static server, e.g. `python -m http.server -d site`.

## Tests

```powershell
uv run pytest
node --test "site/*.test.js"
```

## Layout

```
src/posto_check/   ingest, normalize, labels, gap, evaluate, export, pipeline
tests/             pytest (fixtures in tests/fixtures)
site/              static site: index.html, como-calculamos.html, app.js, card.js, search.js, data/
eval/              results.json, report.md (committed)
labels.toml        frozen event rules
scripts/           refresh.ps1
docs/superpowers/  design spec
```
