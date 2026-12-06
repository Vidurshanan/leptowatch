# LeptoWatch: Finals Playbook (Sat 12 Dec 2026)

Everything you need for the 10-minute live pitch and 5 minutes of questions. The final is judged on:
**the system working live on real data (35%)**, **insight and its value (25%)**, **problem significance (20%)**,
**depth under questioning (20%)**. Every section below is built to score on one of those.

---

## 1. Before the day (run once, on the laptop you will present from)

```bash
# API dependencies (Python 3.11-3.13)
cd apps/api
pip install -r requirements.txt
pip install requests beautifulsoup4 rdata   # only for the WER and disease-panel refresh steps

# 1) Environmental history, one-off, about an hour (resumable; safe to stop and re-run)
python -m app.live.refresh env-backfill --since 2016-01-01

# 2) Newest Weekly Epidemiological Reports (all diseases), then the feature table
python -m app.live.refresh wer          # needs git + poppler (pdftotext); first run clones the PDF archive
                                        # Windows: `conda install -c conda-forge poppler`, or run this step in WSL/Colab
python -m app.live.refresh features

# 3) Answer H1 on the real data (a few minutes) -> shows on the Proof page
cd ../.. && python scripts/h1_ablation.py

# 4) Front end
cd apps/web && npm ci && npm run build
```

Then commit `data/live/`, `data/processed/`, `data/diseases/` so the hosted API has the same data.

**On the morning of the final** (2 minutes): `python -m app.live.refresh env` then `python -m app.live.refresh features`.
If the Ministry has published a new WER that week, also run `refresh wer`.

### Offline fallback (required by the rules)
`scripts/start_local.bat` (Windows) or `scripts/start_local.sh` starts the API on :8000 and the site on :3000.
Nothing on the four main pages needs the internet: the map is drawn from a local file (no tile server), fonts
are system fonts, and every input is read from disk. With no network the "Fetch latest rainfall" button reports
the failure and keeps the saved copy, which is itself a good thing to show.

---

## 2. The 10-minute run sheet

| Time | Who | Screen | What to say (short) |
|---|---|---|---|
| 0:00-1:30 | Presenter A | Slides | **Problem.** 13,328 cases in 2024, a record; ~200 deaths a year reported, ~730 estimated. The Ministry wrote in April 2025 that *no leptospirosis early-warning system exists* (WER Vol 52 No 15). Today a district learns of a surge ~8 weeks after it happens, because that is how long the weekly report takes. |
| 1:30-2:30 | A | Slides | **Gap.** Published Sri Lankan models are monthly, zone-level, weather-only, and none forecasts weekly by district with honest uncertainty or says when the data are too thin. That is our niche, and we say so narrowly. |
| 2:30-5:00 | Presenter B | **This week** | Open on the map. "Every Monday, for each of 26 districts, the chance that weeks +3 to +5 exceed the district's usual level." Click the top district: chance of surge, expected range, *Why* (three reasons, each backed by data this week), and the chart: grey = published, beige = **not published yet**, green = our forecast. *"This beige gap is the problem. We fill it."* Point at the freshness bars. |
| 5:00-5:45 | B | **This week → Fetch latest rainfall now** | Press it live. Rainfall updates in seconds from Open-Meteo. If the hall Wi-Fi is down, say: "It failed, kept the last good copy and told us. That is the design." |
| 5:45-7:15 | Presenter C | **Proof** | KPIs: 19% lower error than the seasonal average, 6% lower than the rainfall-only approach in the literature, 80% ranges cover 78%. Press **Play** on the 2023 replay: the alert line rises with the surge bars. "Every forecast here was made with only the data available that week. 2025 onwards is locked." |
| 7:15-8:15 | C | **Data** | The five steps, the source table with live ages, the **95.9%** agreement of our parser with an independent extraction, and "~8 weeks" (why forecasting matters). |
| 8:15-9:30 | Presenter D | **Other diseases** | Click Dengue (data to Sep 2026): same map, same engine, 32% lower error than the seasonal average. Click Typhus, Enteric fever. "Leptospirosis is our hardest case: it needs exposure data. Any WER disease plugs into the same pipeline with a config line." |
| 9:30-10:00 | A | Slides | Ask: pilot with one Regional Epidemiologist (Ratnapura or Kurunegala) for one Maha season, scored against the locked test. Thank you. |

Rehearse against a visible 10-minute timer at least three times. Every member speaks to the part they built.

---

## 3. Questions to expect, and honest answers

**"Is this running on real data right now?"**
Yes. Case counts are parsed from the Ministry's weekly PDFs; rainfall and soil moisture are pulled live from
Open-Meteo (ERA5 / ERA5-Land) and rescaled per district to CHIRPS. The Data page shows the age of each input.

**"Your case data is months old. How can this be a live system?"**
That lag *is* the problem we solve. The Ministry publishes roughly 8 weeks after a week ends. When the newest
accepted report is older than 63 days, LeptoWatch refuses to pretend: every district goes *Unverified, treat as
Elevated*. Missing data never reads as safe.

**"Does the satellite radar signal actually help (H1)?"**
Pixel-level validation failed our own pre-set bar (F1 0.19 vs 0.70), so we stopped calling it a flood map. It is a
seasonal wetness signal for two pilot districts, peaking in land-preparation weeks in 89% of seasons. Nationally we
test rainfall and soil moisture with a rolling-origin ablation (Proof page, H1 card) and report the result either way.

**"Why do you alert so many districts?"**
Watch is tuned for recall (catch at least 90% of surge weeks); Advisory and Warning carry precision (69% and 83%).
2019-2024 was a rising trend toward the 2024 record, so most weeks exceeded the historical 75th percentile
(base rate 57%). A sensitivity version with a 5-year reference window is in the config (`reference_years: 5`).

**"How do you know the forecasts are honest?"**
Out-of-fold, time-respecting backtest: models only ever see data published before each issue date (8-week lag
enforced). 80% intervals covered 78% of outcomes. 2025+ was never used for building or tuning.

**"What did you fix since the semi-final?"**
(1) The deployed feature table had no rainfall, while the model was trained with it; the refresh pipeline now fills
it. (2) Explanations could cite rainfall in weeks with no rainfall data; now every reason needs a real value.
(3) The simulator could not import the model package on a fresh clone. (4) Next.js security advisory patched.
(5) A data watchdog for third-party series removes copied weeks and misprints rather than guessing.

**"Why not deep learning?"**
~13,000 correlated district-weeks; a deep model would overfit and could not explain itself. LightGBM + a
negative-binomial GLM, blended and calibrated, beat every baseline and give per-forecast reasons.

**"Could this become a doctor?"**
No. Population level only: no individual is assessed, no diagnosis, no treatment advice. It tells a health office
*where* and *when* risk is rising and *why*; the decision stays with them.

**"What about Kalmunai?"**
It is its own RDHS in the reports, but the district polygon is Ampara's; we build a provisional boundary from DS
divisions and never move cases between the two.

**"Who would use it on Monday?"**
The Regional Epidemiologist: which MOH areas get PHI visits first, when to time farmer-organisation awareness
sessions so they land before field preparation peaks, and when to warn hospitals.

---

## 4. Numbers to remember

| | |
|---|---|
| WER reports parsed | 1,014 (2007-2026); 908 pass automated checks |
| Parser vs independent extraction | 95.9% exact, 97.8% within one case (16,085 district-weeks) |
| Backtest MAE (2012-2024, 13,329 forecasts) | LeptoWatch 7.52 · rainfall-only B2 8.01 · seasonal average 9.34 · last year 9.60 |
| Watch recall (2019-2024) | 89%, precision 62% |
| 80% interval coverage | 78% |
| Dengue, same engine | 32% lower error than seasonal average (2022-2024) |

## 5. Data and licences

Weekly Epidemiological Report (Epidemiology Unit, public); Open-Meteo (CC BY 4.0) serving ERA5 / ERA5-Land
(Copernicus) and ECMWF forecasts; CHIRPS (public domain, for rainfall scaling); Sentinel-1 (Copernicus open data);
HDX / NSDI boundaries; denguedatahub and DISC R packages by T. S. Talagala et al. (GPL-3) for dengue and the
other diseases. AI assistance (Claude) was used for parts of the finals rebuild and is disclosed here, as the rules
require.
