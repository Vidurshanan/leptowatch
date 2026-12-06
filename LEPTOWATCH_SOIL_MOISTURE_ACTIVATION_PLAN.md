# LEPTOWATCH — SOIL MOISTURE FEASIBILITY, PHASE 2 EVIDENCE & SAFE INTEGRATION PLAN

**Document status:** Updated research and governance record  
**System mode:** `EXPERIMENTAL_STAGING_NOT_PRODUCTION_APPROVED`  
**Scope:** Read-only assessment and future integration guidance  
**Production policy:** Do not modify the frozen production model or deployed bundle on the basis of these experiments alone.

> **Supersession notice:** This document updates the 19 November 2026 feasibility assessment. Earlier statements in that assessment that asserted a verified 60–90-day ERA5-Land publication delay, declared E12 operationally available, or treated the 2023 CSV as the only historical soil-moisture source are not established by the evidence currently available and must not be repeated as verified facts. The historical publication-time availability of the ERA5-Land data remains unresolved.

---

## 1. Executive assessment

Soil moisture is a potentially relevant environmental variable for leptospirosis surveillance, but its usefulness must be demonstrated through temporally valid evaluation and reliable historical data-availability evidence.

The current evidence supports three separate conclusions:

1. **Production model:** The previously audited production bundle had soil-moisture features present in its feature schema but dormant in the trained model (the audit reported zero soil-feature splits and zero gain for the inspected Detector B bundle). This describes that specific frozen bundle, not every later experimental model.
2. **Phase 2 experiments:** Separate rolling-origin OOF experiments reported small, lag-dependent changes in the y12 target when SWVL1 and/or SWVL2 were added. The strongest reported individual configuration was rainfall + SWVL2 at E10. These results are exploratory and do not authorize production activation.
3. **Data availability:** The repository evidence reviewed so far does not establish the historical ERA5-Land publication/issue timestamp for each observation. Therefore, the actual as-of availability of soil-moisture values at historical forecast issue dates remains unresolved. No specific 2-day, 60-day or 90-day delay should be represented as verified without external, dated evidence.

**Recommendation:** Retain the current production model unchanged. Preserve soil moisture as environmental intelligence and a research candidate. Any future model integration must first establish as-of data availability and pass a pre-specified temporal evaluation on an appropriate locked evaluation period.

## 2. Soil-moisture data sources and coverage

### 2.1 The 2023 weekly staging file

The earlier audit examined `LeptoWatch_E3_soil_moisture_2023.csv` and reported:

- 25 administrative-district rows;
- 52 weekly observations per district, from `w_20230107` through `w_20231230`;
- 1,300 district-week cells;
- no missing values in those 1,300 cells;
- `swvl1` values reported in volumetric units of m³/m³.

These figures describe that particular 2023 staging file. They do not, by themselves, establish completeness for all 26 RDHS health areas or for other years. The earlier audit also described a Kalmunai-to-Ampara proxy mapping in parts of the application. That mapping must be explicitly accounted for whenever district-level observations are translated to RDHS-level coverage; a proxy is not an independent Kalmunai measurement.

### 2.2 Full ERA5-Land daily staging archive

A separate archive used in Phase 2 was reported at:

`data/staging/model_readiness/era5land_daily_soil_moisture_by_rdhs_staging.csv`

The reported audit characteristics were:

- 184,574 rows and 8 columns;
- 26 RDHS areas;
- 7,099 dates, from 2007-01-01 through 2026-06-08;
- 7,099 rows per RDHS;
- no duplicate `(date, rdhs)` keys;
- non-null SWVL1 and SWVL2 values in the inspected archive.

These are reported characteristics of the daily staging archive. They must not be conflated with the 2023 weekly staging file. The existence of historical observation values does not prove when those values became available to a forecaster.

### 2.3 Soil-layer terminology and units

Use the exact layer definitions and metadata associated with the ERA5-Land product version used by the pipeline. In the Phase 2 experiment documentation, SWVL1 and SWVL2 were treated as the first and second soil-water layers, respectively. Avoid casually describing SWVL1 as both 0–7 cm and 0–10 cm, or SWVL2 as 10–40 cm, unless the product metadata and aggregation method support the stated depth range.

Values are volumetric soil-water content, expressed as m³/m³. A percentage display is a unit conversion (`value × 100`), not a separate measurement.

## 3. Historical availability and temporal leakage

### 3.1 What is known

The date attached to a reanalysis observation identifies the observation period. It does not, by itself, identify when the value was published, downloaded, ingested or available to the forecasting system.

The available repository evidence does not include sufficient per-observation publication/issue-time metadata or an independently verified historical release schedule to establish the as-of availability of the ERA5-Land values used in Phase 2.

### 3.2 What must not be claimed

Until supported by dated source records, do not claim that:

- ERA5-Land values were consistently published exactly 2 days after observation;
- the historical delay was verified as 60–90 days;
- E12 is guaranteed to be operationally available;
- E10, E12 or E14 is automatically leakage-free solely because of its lag label;
- a historical backtest reproduces real-time information availability.

### 3.3 Required evidence before operational use

For every candidate soil-moisture feature, establish an as-of rule using trustworthy publication/availability timestamps or a documented data-provider availability policy. Then verify that every feature value used for a forecast issued at time `t` was actually available by `t`. If this cannot be established, keep the feature out of operational forecasting and label retrospective experiments accordingly.

Temporal leakage is about information availability at the forecast issue time, not merely whether the observation date precedes the target date.

## 4. Feature engineering and missingness

The full daily archive was mapped to weekly case-reporting keys for Phase 2. The reported process used a backward date match with a six-day tolerance, RDHS matching, and weekly aggregation. Lagged feature matrices were prepared for E10, E12 and E14.

The Phase 2 feature matrices were reported as containing 26,936 rows and 26 RDHS areas, with 546 unavailable soil values at the newest dates for each soil variable/lag. The reported reconstruction checks found matching keys and no numeric mismatches between the source reconstruction and lag files. These are experiment audit results, not evidence of publication-time availability.

Missing values must not be replaced with fabricated zeros or filled by forward-fill, back-fill or interpolation unless a separately justified and documented method is designed and validated. Native LightGBM missing-value handling does not solve temporal availability or selection bias.

The earlier 2023-only staging audit noted that a multi-year climatological anomaly cannot be estimated from a single year alone. Any anomaly feature requires a documented climatology period, sufficient coverage and an as-of-safe calculation.

## 5. Production model status versus experimental models

### 5.1 Frozen production bundle

The earlier production-bundle audit reported:

- Detector A's fitted design did not include active soil-moisture terms;
- Detector B's inspected LightGBM count model contained soil-feature columns in its schema, but those features had zero reported split count and zero gain in that bundle;
- changing soil values therefore did not affect predictions through those unused tree splits.

These findings apply to the inspected frozen bundle and audit snapshot. They do not establish that all future models or Phase 2 experimental models ignore soil moisture.

Do not modify the deployed bundle, Detector A, Detector B, simulator or production feature pipeline solely to activate soil moisture based on the Phase 2 results.

### 5.2 Phase 2 experimental model configurations

The Phase 2 experiment compared the following feature sets:

| Configuration | Predictors |
|---|---|
| A | Rainfall only (baseline) |
| B | Rainfall + SWVL1 |
| C | Rainfall + SWVL2 |
| D | Rainfall + SWVL1 + SWVL2 |

The experiments used soil-lag scenarios E10, E12 and E14. These are soil predictor lag scenarios; they do not change the configured 8-week case-reporting lag.

The targets were defined as sums of reported cases:

- **y12:** weeks `t+1` and `t+2`;
- **y35:** weeks `t+3`, `t+4` and `t+5`.

These names are internal target identifiers, not 12-week and 35-week forecast horizons.

## 6. Phase 2 y12 findings (exploratory)

The corrected findings report supplied the following y12 aggregate metrics, with `n = 14,369` for every listed configuration:

| Soil lag | Config | MAE | RMSE | Bias | WAPE |
|---|---:|---:|---:|---:|---:|
| E10 | A | 6.513 | 12.039 | 2.345 | 0.790 |
| E10 | B | 6.431 | 11.990 | 2.283 | 0.780 |
| E10 | C | 6.382 | 11.828 | 2.168 | 0.774 |
| E10 | D | 6.440 | 12.100 | 2.315 | 0.781 |
| E12 | A | 6.513 | 12.039 | 2.345 | 0.790 |
| E12 | B | 6.459 | 11.981 | 2.304 | 0.784 |
| E12 | C | 6.481 | 12.071 | 2.337 | 0.786 |
| E12 | D | 6.509 | 12.180 | 2.360 | 0.790 |
| E14 | A | 6.513 | 12.039 | 2.345 | 0.790 |
| E14 | B | 6.462 | 12.009 | 2.239 | 0.784 |
| E14 | C | 6.439 | 11.923 | 2.317 | 0.781 |
| E14 | D | 6.530 | 12.231 | 2.383 | 0.792 |

### 6.1 Best reported configurations by MAE

Improvement is calculated as `MAE(A) - MAE(candidate)`. Positive values indicate lower MAE than the rainfall-only baseline.

| Lag | Best reported configuration | Absolute MAE improvement | Relative MAE improvement |
|---|---|---:|---:|
| E10 | C (rainfall + SWVL2) | 0.131 | 2.01% |
| E12 | B (rainfall + SWVL1) | 0.054 | 0.83% |
| E14 | C (rainfall + SWVL2) | 0.074 | 1.14% |

For E14 + D, the MAE change is `6.513 - 6.530 = -0.017`, corresponding to approximately **-0.26%**, i.e. a small degradation. The earlier -0.33% figure was a calculation error.

The best individual reported result is E10 + C (SWVL2), but the improvements are modest and not uniform across lags or metrics. Configuration D does not consistently improve the baseline and should not be selected merely because it includes both soil layers.

### 6.2 Reported district-level statistical tests

The corrected findings report district-level paired Wilcoxon tests using 26 RDHS areas. Holm-adjusted p-values reported for configuration C were:

- E10 + C: `p = 0.009`;
- E14 + C: `p = 0.042`.

These are exploratory results from the reported analysis. District-level pairing does not automatically remove all spatial dependence between districts, and the modest number of districts limits inference. Present these results with the test unit and caveats; do not describe them as definitive proof or causal evidence.

### 6.3 y35 status

No y35 OOF prediction files were located in the Phase 2 workspace during the findings review. Consequently, the soil-moisture effect on y35 is undetermined. Do not report y35 performance comparisons or imply that all 24 target/lag/configuration combinations have verified OOF predictions.

## 7. Simulator and environmental intelligence

The earlier audit reported that changing the soil-moisture offset in the existing simulator did not change the primary Detector B prediction because the inspected production booster had no active soil-feature splits. This is a production-bundle-specific finding.

Do not create an artificial prediction multiplier or present a physical saturation calculation as a validated disease-risk estimate. If the interface displays soil moisture while the production model does not use it, clearly label it as environmental context or a scenario indicator, separate from the model's predicted case count.

Any physical saturation or infiltration metric requires an appropriate soil-specific parameter and a documented scientific source. A fixed value such as `0.50 m³/m³` must not be presented as a universal saturation threshold. If retained for illustration, label it explicitly as an illustrative assumption and explain its limitations.

## 8. Safe future activation criteria

Before integrating soil moisture into an operational forecasting model, all of the following should be satisfied:

1. **Provenance:** source, product version, units, spatial mapping and processing steps are documented.
2. **As-of availability:** publication/availability time is established for every historical feature value used at forecast issue time.
3. **Coverage:** missingness and district coverage are measured across the full training and evaluation periods.
4. **Leakage-safe engineering:** lags, rolling windows, climatologies and joins use only information available at the issue time.
5. **Controlled comparison:** baseline and soil-enhanced models use identical temporal splits, evaluation keys and target definitions.
6. **Evaluation:** MAE, RMSE, bias, valid WAPE, district-level results and uncertainty are reported; comparisons are reproducible.
7. **Locked evaluation:** the locked test period remains untouched until the evaluation protocol is finalized.
8. **Operational validation:** data freshness, failure handling, monitoring and rollback are tested independently.
9. **Approval:** production changes are reviewed and explicitly approved; experimental evidence alone is insufficient.

## 9. Final recommendation

- Keep the currently deployed production model and bundle unchanged.
- Retain the 2023 and full ERA5-Land archives as separately documented environmental data sources.
- Preserve the Phase 2 y12 findings as exploratory research evidence.
- Treat E10 + SWVL2 as the leading candidate for further controlled investigation, not as an approved production feature.
- Do not make claims about y35 soil-moisture performance until verified y35 OOF predictions exist.
- Do not claim a verified ERA5-Land publication delay or operationally safe E10/E12/E14 availability until historical as-of evidence is obtained.
- Keep environmental visualization separate from model-derived predictions wherever the production model does not consume the displayed variable.

**This document records feasibility and research evidence. It does not authorize production activation or imply that the experimental soil-moisture features are operationally available.**
