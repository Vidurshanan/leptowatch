# Model input provenance (Detector B, 84 inputs)

Generated from the live bundle `leptowatch_bundle_experimental_staging.pkl` (trained on issue weeks 2007-01-27 to 2024-12-28).
Timing rule (features/build.py): a forecast issued at week t uses case counts only for weeks published by then (t-8 and earlier), environmental values up to t-1, and thresholds from earlier years only. `test_time_travel_no_leakage` in packages/leptowatch/tests/test_core.py rebuilds the table with every later row deleted and checks every value is identical.
Gain = share of LightGBM split gain (count head / surge head). Zero gain means the trees never used the input (soil, radar and river had no values in the training data).

| # | Input | Group | What it is | Source | Available at issue time because | Gain count | Gain surge |
|---|---|---|---|---|---|---|---|
| 1 | `thrE35` | Seasonal baseline | P75 of 3-week totals for the target window in earlier years only | WER Table 1, earlier years only | earlier years only | 2.5% | 4.6% |
| 2 | `thrH35` | Seasonal baseline | P90 of the same | WER Table 1, earlier years only | earlier years only | 1.5% | 1.2% |
| 3 | `n_ref_years` | Seasonal baseline | number of earlier years behind the thresholds | WER Table 1, earlier years only | earlier years only | 2.7% | 23.7% |
| 4 | `thrE_now` | Seasonal baseline | P75 for the most recent 3 weeks, earlier years only | WER Table 1, earlier years only | earlier years only | 0.3% | 1.0% |
| 5 | `c_last1` | Recent cases | latest published week (issue week minus 8) | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.1% | 0.7% |
| 6 | `c_l0` | Recent cases | published weekly count 0 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.0% | 0.1% |
| 7 | `c_l1` | Recent cases | published weekly count 1 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.0% | 1.6% |
| 8 | `c_l2` | Recent cases | published weekly count 2 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.0% | 0.3% |
| 9 | `c_l3` | Recent cases | published weekly count 3 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.1% | 0.2% |
| 10 | `c_l4` | Recent cases | published weekly count 4 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.0% | 0.2% |
| 11 | `c_l5` | Recent cases | published weekly count 5 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.1% | 0.4% |
| 12 | `c_l6` | Recent cases | published weekly count 6 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.0% | 0.7% |
| 13 | `c_l7` | Recent cases | published weekly count 7 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.1% | 0.0% |
| 14 | `c_l8` | Recent cases | published weekly count 8 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.0% | 0.2% |
| 15 | `c_l9` | Recent cases | published weekly count 9 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.1% | 0.2% |
| 16 | `farr_upper` | Recent cases | Farrington-style upper limit from the last 2-3 years of published weeks | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 1.2% | 1.3% |
| 17 | `c_last2` | Recent cases | published weekly count ast2 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.5% | 0.9% |
| 18 | `c_last4` | Recent cases | published weekly count ast4 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.6% | 0.9% |
| 19 | `c_last8` | Recent cases | published weekly count ast8 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 1.2% | 4.3% |
| 20 | `c_last13` | Recent cases | published weekly count ast13 weeks before the latest published week | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 16.3% | 4.3% |
| 21 | `c_trend4` | Recent cases | log change of last 4 published weeks vs the 4 before | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.3% | 0.6% |
| 22 | `b0_same_window_last_year` | Recent cases | same 3-week window one year earlier (published) | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 1.3% | 2.4% |
| 23 | `b1_clim_mean` | Recent cases | mean of the target window in earlier years | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 2.1% | 1.8% |
| 24 | `scale_3y` | Recent cases | typical 3-week total over the last 3 years of published weeks | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 43.2% | 2.8% |
| 25 | `c_ratio_vs_last_year` | Recent cases | recent published weeks vs the same weeks last year | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.4% | 2.0% |
| 26 | `nowcast_unpublished` | Recent cases | estimate of the 8 unpublished weeks: last year x shrunk ratio | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 2.4% | 1.9% |
| 27 | `nowcast_last3` | Recent cases | same estimate for the last 3 weeks | WER Table 1 (Epidemiology Unit), parsed and audited | only weeks published by the issue date (8-week lag) | 0.4% | 0.2% |
| 28 | `rain_l0` | Rainfall | log weekly rain, week ending 1 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.5% |
| 29 | `rain_l1` | Rainfall | log weekly rain, week ending 2 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.2% |
| 30 | `rain_l2` | Rainfall | log weekly rain, week ending 3 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.0% | 0.3% |
| 31 | `rain_l3` | Rainfall | log weekly rain, week ending 4 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.3% |
| 32 | `rain_l4` | Rainfall | log weekly rain, week ending 5 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.2% | 0.5% |
| 33 | `rain_l5` | Rainfall | log weekly rain, week ending 6 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.3% | 0.7% |
| 34 | `rain_l6` | Rainfall | log weekly rain, week ending 7 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.4% |
| 35 | `rain_l7` | Rainfall | log weekly rain, week ending 8 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.3% |
| 36 | `rain_l8` | Rainfall | log weekly rain, week ending 9 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.3% |
| 37 | `rain_l9` | Rainfall | log weekly rain, week ending 10 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.0% | 0.1% |
| 38 | `rain_l10` | Rainfall | log weekly rain, week ending 11 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.0% | 0.2% |
| 39 | `rain_l11` | Rainfall | log weekly rain, week ending 12 week(s) before the issue week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.1% |
| 40 | `soil_l0` | Soil moisture | weekly soil moisture, lag 1 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 41 | `soil_l1` | Soil moisture | weekly soil moisture, lag 2 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 42 | `soil_l2` | Soil moisture | weekly soil moisture, lag 3 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 43 | `soil_l3` | Soil moisture | weekly soil moisture, lag 4 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 44 | `soil_l4` | Soil moisture | weekly soil moisture, lag 5 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 45 | `soil_l5` | Soil moisture | weekly soil moisture, lag 6 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 46 | `soil_l6` | Soil moisture | weekly soil moisture, lag 7 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 47 | `soil_l7` | Soil moisture | weekly soil moisture, lag 8 week(s) | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 48 | `pflood_l0` | Radar flooding | paddy wetness index, lag 1 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 49 | `pflood_l1` | Radar flooding | paddy wetness index, lag 2 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 50 | `pflood_l2` | Radar flooding | paddy wetness index, lag 3 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 51 | `pflood_l3` | Radar flooding | paddy wetness index, lag 4 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 52 | `pflood_l4` | Radar flooding | paddy wetness index, lag 5 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 53 | `pflood_l5` | Radar flooding | paddy wetness index, lag 6 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 54 | `pflood_l6` | Radar flooding | paddy wetness index, lag 7 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 55 | `pflood_l7` | Radar flooding | paddy wetness index, lag 8 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 56 | `lflood_l0` | Radar flooding | all-land wetness index, lag 1 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 57 | `lflood_l1` | Radar flooding | all-land wetness index, lag 2 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 58 | `lflood_l2` | Radar flooding | all-land wetness index, lag 3 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 59 | `lflood_l3` | Radar flooding | all-land wetness index, lag 4 week(s) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 60 | `rain_2w` | Rainfall | rain total over the last 2w up to the previous week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.1% | 0.5% |
| 61 | `rain_4w` | Rainfall | rain total over the last 4w up to the previous week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 1.2% | 1.1% |
| 62 | `rain_8w` | Rainfall | rain total over the last 8w up to the previous week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 3.1% | 3.5% |
| 63 | `rain_12w` | Rainfall | rain total over the last 12w up to the previous week | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.9% | 0.5% |
| 64 | `soil_4w` | Soil moisture | soil 4w | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 65 | `pflood_max2w` | Radar flooding | pflood max2w | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 66 | `pflood_max4w` | Radar flooding | pflood max4w | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 67 | `pflood_max8w` | Radar flooding | pflood max8w | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 68 | `lflood_max4w` | Radar flooding | lflood max4w | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 69 | `river_max4w` | River level | max river level, last 4 weeks before the issue week | not supplied in this build | up to the week before | 0.0% | 0.0% |
| 70 | `rain_fcst_7d` | Rainfall | 7-day forecast total issued at the issue date | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 0.0% | 0.0% |
| 71 | `rain_4w_anom` | Rainfall | 4w rain total minus normal for the time of year (earlier years) | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 1.2% | 1.1% |
| 72 | `rain_12w_anom` | Rainfall | 12w rain total minus normal for the time of year (earlier years) | Open-Meteo ERA5 archive (forecast: Open-Meteo forecast API) | up to the week before the issue week (forecast: issued at the issue date) | 2.5% | 3.9% |
| 73 | `soil_4w_anom` | Soil moisture | soil 4w anom | Open-Meteo ERA5-Land | up to the week before | 0.0% | 0.0% |
| 74 | `pflood_max4w_ratio` | Radar flooding | pflood max4w ratio | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 75 | `pflood_max2w_ratio` | Radar flooding | pflood max2w ratio | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 76 | `lflood_max4w_ratio` | Radar flooding | lflood max4w ratio | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 77 | `river_max4w_anom` | River level | the same vs normal for the time of year | not supplied in this build | up to the week before | 0.0% | 0.0% |
| 78 | `sin1` | Season | calendar: annual sine | calendar | known in advance | 2.1% | 1.9% |
| 79 | `cos1` | Season | calendar: annual cosine | calendar | known in advance | 0.9% | 2.8% |
| 80 | `sin2` | Season | calendar: semi-annual sine | calendar | known in advance | 1.2% | 3.1% |
| 81 | `cos2` | Season | calendar: semi-annual cosine | calendar | known in advance | 0.9% | 0.5% |
| 82 | `cultivation_window` | Season | 1 in Apr-May and Oct-Dec (Yala/Maha land preparation) | calendar | known in advance | 0.2% | 0.0% |
| 83 | `flood_available` | Radar flooding | 1 if a radar value exists (pilot districts) | Sentinel-1 via Earth Engine (pilot districts) | up to the week before | 0.0% | 0.0% |
| 84 | `rdhs_code` | District | RDHS area identifier | RDHS boundary list | static | 7.1% | 18.9% |

## Totals by group

| Group | Inputs | Gain count | Gain surge |
|---|---|---|---|
| Recent cases | 23 | 70.5% | 27.9% |
| Rainfall | 19 | 10.3% | 14.4% |
| District | 1 | 7.1% | 18.9% |
| Seasonal baseline | 4 | 6.9% | 30.5% |
| Season | 5 | 5.2% | 8.3% |
| Radar flooding | 20 | 0.0% | 0.0% |
| River level | 2 | 0.0% | 0.0% |
| Soil moisture | 10 | 0.0% | 0.0% |

Detector A (NB-GLM) uses case history, season and district terms plus `rain_4w_anom` and `rain_12w_anom`; the two detectors are averaged 50/50 for counts and ranges, and a stacker combines their surge probabilities (leptowatch/pipeline.py, forecast_latest).

Note on `n_ref_years`: it grows by one each year, so the surge head can use it as a rough clock. Since 2019 surge weeks are more common (57% of district-weeks in 2019-2024 vs 43% over 2012-2024), part of its 23.7% gain reflects that trend rather than a disease signal.
