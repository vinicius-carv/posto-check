# posto-check — "too cheap to be true" evaluation

Generated 2026-12-06T20:46:07.246088+00:00. Labels (`labels.toml`) frozen on **2026-12-06**, before this evaluation was run.

## Finding

**Shown** (version b): No estado de SP, entre os postos fiscalizados ou analisados no ano seguinte, os com gasolina 10% ou mais abaixo da mediana do município tiveram ocorrência de combustível fora do padrão ou bomba irregular com frequência cerca de 5,7× maior (IC 95% 2,9–8,9) — ver metodologia.

Scoped to SP: at least 90% of the winning version's ≤ −10% stations (main window) are there, so the site shows the sentence only in municipalities of those states.

Rule: for the ≤ −10% bucket vs the −5%..+5% bucket on the main outcome, in version (b) or (c): main-window rate-ratio 95% CI entirely above 1, stability-window rate ratio above 1, and the controlled logistic odds-ratio 95% CI entirely above 1. Version (a) never triggers it.

**The ≤ −10% bucket is small**, so its rate ratios have wide intervals: main (b) 66 stations / 14 events; main (c) 29 stations / 5 events; stability (b) 39 stations / 7 events; stability (c) 12 stations / 0 events.

## Method

- Feature = mean weekly Gasolina gap vs the municipality median (≥5 stations per product, municipality and week), over stations with ≥4 weekly Gasolina observations in the feature year.
- Outcome = ≥1 event in the following calendar year (binary, per CNPJ). Main outcome: gasoline sample failures, failed PMQC gasoline samples, and all short-volume (pump) events.
- Main window: features 2024-01-01..2024-12-31 → outcomes 2025-01-01..2025-12-31. Stability: 2023-01-01..2023-12-31 → 2024-01-01..2024-12-31. Only 2023–2024 price files are loaded.
- Rate-ratio CIs: 2,000 bootstrap resamples of stations within each bucket (seed 0), percentile 95%.
- Regression: logit `y ~ bucket + C(uf) + branca + n_products` (reference bucket m5_p5), fitted with BFGS; C(uf) is dropped only if that fit fails, and the fit used is printed next to each odds ratio.

## Main window (2024 → 2025)

### (a) All scored stations — main outcome (gasoline + short-volume events)

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 100 | 14 | 14.0% | 7.55 | 3.91–11.79 |
| m10_m5 | 386 | 33 | 8.5% | 4.61 | 3.06–6.44 |
| m5_p5 | 7924 | 147 | 1.9% | 1.00 | 1.00–1.00 |
| gt_p5 | 368 | 3 | 0.8% | 0.44 | 0.00–1.05 |

### (b) Stations inspected or PMQC-sampled in the outcome window — main outcome

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 66 | 14 | 21.2% | 5.74 | 2.95–8.89 |
| m10_m5 | 222 | 33 | 14.9% | 4.02 | 2.72–5.54 |
| m5_p5 | 3978 | 147 | 3.7% | 1.00 | 1.00–1.00 |
| gt_p5 | 192 | 3 | 1.6% | 0.42 | 0.00–1.00 |

### (c) Stations with a PMQC gasoline sample in the outcome window — failed PMQC gasoline sample

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 29 | 5 | 17.2% | 6.84 | 1.40–13.23 |
| m10_m5 | 150 | 16 | 10.7% | 4.23 | 2.35–6.80 |
| m5_p5 | 3212 | 81 | 2.5% | 1.00 | 1.00–1.00 |
| gt_p5 | 153 | 2 | 1.3% | 0.52 | 0.00–1.38 |

### (a, secondary) All scored stations — any-product event

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 100 | 22 | 22.0% | 4.70 | 2.91–6.62 |
| m10_m5 | 386 | 45 | 11.7% | 2.49 | 1.79–3.30 |
| m5_p5 | 7924 | 371 | 4.7% | 1.00 | 1.00–1.00 |
| gt_p5 | 368 | 14 | 3.8% | 0.81 | 0.41–1.27 |

### Where the ≤ −10% stations are (per UF)

| version | UF | stations | events | municipalities |
|---|---|---:|---:|---:|
| a | SP | 100 | 14 | 43 |
| b | SP | 66 | 14 | 35 |
| c | SP | 29 | 5 | 21 |

### Share of stations looked at (inspected or PMQC-sampled) per bucket

| bucket | stations | looked at | share |
|---|---:|---:|---:|
| le_m10 | 100 | 66 | 66.0% |
| m10_m5 | 386 | 222 | 57.5% |
| m5_p5 | 7924 | 3978 | 50.2% |
| gt_p5 | 368 | 192 | 52.2% |

## Stability window (2023 → 2024)

### (a) All scored stations — main outcome (gasoline + short-volume events)

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 57 | 7 | 12.3% | 8.44 | 2.75–15.20 |
| m10_m5 | 321 | 17 | 5.3% | 3.64 | 2.03–5.78 |
| m5_p5 | 7217 | 105 | 1.5% | 1.00 | 1.00–1.00 |
| gt_p5 | 393 | 6 | 1.5% | 1.05 | 0.33–2.08 |

### (b) Stations inspected or PMQC-sampled in the outcome window — main outcome

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 39 | 7 | 17.9% | 7.07 | 2.41–12.63 |
| m10_m5 | 195 | 17 | 8.7% | 3.44 | 1.93–5.43 |
| m5_p5 | 4138 | 105 | 2.5% | 1.00 | 1.00–1.00 |
| gt_p5 | 225 | 6 | 2.7% | 1.05 | 0.33–2.04 |

### (c) Stations with a PMQC gasoline sample in the outcome window — failed PMQC gasoline sample

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 12 | 0 | 0.0% | 0.00 | — |
| m10_m5 | 108 | 6 | 5.6% | 3.60 | 1.01–7.11 |
| m5_p5 | 3368 | 52 | 1.5% | 1.00 | 1.00–1.00 |
| gt_p5 | 173 | 4 | 2.3% | 1.50 | 0.32–3.39 |

### (a, secondary) All scored stations — any-product event

| bucket | stations | events | rate | rate ratio vs m5_p5 | 95% CI |
|---|---:|---:|---:|---:|---|
| le_m10 | 57 | 10 | 17.5% | 2.93 | 1.26–4.76 |
| m10_m5 | 321 | 39 | 12.1% | 2.03 | 1.40–2.68 |
| m5_p5 | 7217 | 432 | 6.0% | 1.00 | 1.00–1.00 |
| gt_p5 | 393 | 20 | 5.1% | 0.85 | 0.50–1.25 |

### Where the ≤ −10% stations are (per UF)

| version | UF | stations | events | municipalities |
|---|---|---:|---:|---:|
| a | SP | 56 | 7 | 26 |
| a | GO | 1 | 0 | 1 |
| b | SP | 38 | 7 | 19 |
| b | GO | 1 | 0 | 1 |
| c | SP | 11 | 0 | 9 |
| c | GO | 1 | 0 | 1 |

### Share of stations looked at (inspected or PMQC-sampled) per bucket

| bucket | stations | looked at | share |
|---|---:|---:|---:|
| le_m10 | 57 | 39 | 68.4% |
| m10_m5 | 321 | 195 | 60.7% |
| m5_p5 | 7217 | 4138 | 57.3% |
| gt_p5 | 393 | 225 | 57.3% |

## Logistic regression (main window), le_m10 vs m5_p5

- (b) main outcome: OR 4.81 (95% CI 2.35–9.86), n=4458; fit: bfgs with C(uf)
- (c) PMQC gasoline failure: OR 3.91 (95% CI 1.33–11.47), n=3544; fit: bfgs with C(uf)


## Prior record (context only; not used by the rule)

Prior = any event (any kind) before 2024-01-01: inspections from 2019, PMQC from 2022 only.

| population | prior event | stations | main-outcome events | rate |
|---|---|---:|---:|---:|
| a | yes | 1106 | 48 | 4.3% |
| a | no | 7672 | 149 | 1.9% |
| b | yes | 671 | 48 | 7.2% |
| b | no | 3787 | 149 | 3.9% |

- (b) le_m10 odds ratio without prior: OR 4.81 (95% CI 2.35–9.86), n=4458; fit: bfgs with C(uf)
- (b) le_m10 odds ratio with a `prior` covariate: OR 4.46 (95% CI 2.16–9.21), n=4458; fit: bfgs with C(uf)

## Caveats

- **Inspections are targeted.** ANP enforcement visits follow complaints and intelligence, so who gets inspected is not random; version (a) mixes the event rate with the inspection rate.
- **PMQC is a sample.** The quality programme tests a lab-driven sample of stations; most stations have no PMQC sample in a given year, and a passed sample is one snapshot.
- **Stations outside the price survey** are not scored: ANP's weekly survey covers ~400 of Brazil's ~5,570 municipalities, and stations with fewer than 4 weekly Gasolina observations are excluded.
- **Reference is the municipality median**, not nearby competitors; a large municipality mixes neighbourhoods with different price levels.
- Labels were frozen on 2026-12-06; changing them means re-running and saying so.
- Association, not causation; a station's event is a record ANP made, not a verdict about it.
