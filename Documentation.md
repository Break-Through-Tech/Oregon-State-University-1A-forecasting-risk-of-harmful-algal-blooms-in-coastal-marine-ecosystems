# Harmful algal bloom project documentation

[Project overview and results](README.md) · [Modeling files](#modeling-files) · [Validation periods](#validation-periods)

## Milestone 1. Clean the HAEDAT records

We checked the event, start and end dates alongside latitude and longitude. We excluded records without usable coordinates from spatial matching and corrected a misplaced decimal in a longitude near −800°. A year alone was insufficient for matching a record to a daily ocean observation.

The original cleaning notes describe two midpoint rules. Use the midpoint of start and end when both are available, or the midpoint of event and end when the start is missing. The fallback fields are event date and start date.

When reviewing the output, check `Target_Date` and `Date_Derivation_Method` in the cleaning notebook. Later fallback assignments can overwrite an earlier midpoint. For example, when start is missing and both event and end are present, check whether the saved value is the event date or the midpoint. Use the saved `observation_date` to reproduce the downstream match.

A midpoint can fall after the bloom began. Keep the date source with each record so that later analyses can distinguish reported dates from estimates.

![Distribution of HAEDAT events](image-1.png)

## Milestone 2. Explore environmental conditions

We compared Pearson and Spearman correlations between environmental variables and the event label. The initial analysis suggested an association with sea temperature, with a stronger Spearman correlation. The later model evaluation tests how well these measurements distinguish reported blooms from comparison dates in later years.

## Copernicus biogeochemistry matching

The notebook also matches Copernicus Marine biogeochemistry (BGC) values to HAB
events and synthetic non-events. Each record is matched using its
`observation_date`, `latitude`, and `longitude`. The environmental values are
predictors, while `target` is the outcome (`1` for a HAB event and `0` for a
synthetic non-event).

The BGC datasets used in the notebook provide the following variables:

- BIO: `nppv`, `o2`
- CAR: `dissic`, `ph`, `talk`
- NUT: `fe`, `no3`, `po4`, `si`

The requests use a small spatial window around each record and shallow depths
because HABs are primarily a surface or near-surface phenomenon. The notebook
uses the nearest available Copernicus grid point and saves one row per record
to `data/processed/hab_bgc_matches.csv`. It saves after each record so an
interrupted run can resume without repeating completed records.

### Date coverage limitation

The selected BGC analysis/forecast datasets cover approximately
2021-11-01 through 2026-11-08. Records outside that range cannot be matched to
these BGC variables and are saved with missing BGC values. Older records can
still be analyzed with the physics variables, which have broader historical
coverage. These dates apply to the notebook products. The [historical nutrient script](#historical-nutrient-features) uses a separate reanalysis.

### Correlation analysis

After matching, the notebook calculates Spearman and Pearson correlations
between each BGC variable and `target`. Rows missing a particular variable are
excluded from that variable's calculation. A large correlation based on only a
few non-events is exploratory and should not be treated as reliable evidence.
The BGC overlap currently contains many HAB events but few eligible
non-events, so the physics-based model should remain the primary predictive
analysis until the BGC sample is better balanced.

![Exploratory summary statistics](image-2.png)

![Box plots of environmental measurements](image-3.png)

![Spearman correlations](image-4.png)

## Regional interaction features

[`regional_feature_engineering.py`](regional_feature_engineering.py) defines geography at two levels.

- `country_region` preserves the HAEDAT `country` value.
- `ocean_basin` assigns a broad basin from coordinates (Arctic, North Atlantic, South Atlantic, North Pacific, South Pacific, Indian Ocean, Mediterranean or Other).

For each of the six surface temperature and salinity summaries, the script creates terms of the form `variable × region_indicator`. This allows a linear model to estimate a separate temperature or salinity coefficient in each region. Existing HAEDAT `region` labels remain available as a third optional level.

With the environment active, run the script from the repository root. This example writes a new file so existing team exports remain intact.

```bash
python regional_feature_engineering.py data/processed/hab_train_seasonal.csv data/processed/hab_train_regional_example.csv
```

## Historical nutrient features

Lidia Workneh’s [nutrient extraction script](scripts/extract_bgc_features.py) reads `hab_model_dataset_initial.csv` and writes `hab_model_dataset_bgc.csv` under `data/processed/`. It uses `cmems_mod_glo_bgc_my_0.25deg_P1D-m` with a configured date range of January 1993 through August 2026. The script starts with a ±0.5° box and widens it to ±1° and then ±1.5° if necessary to find water cells.

For each of nitrate (`no3`), phosphate (`po4`) and silicate (`si`), the script builds five features. All windows end the day before the observation.

| Suffix | Calculation |
| --- | --- |
| `_mean7`, `_mean30` | Mean over the preceding 7 or 30 days |
| `_chg14`, `_chg30`, `_chg60` | Value on the preceding day minus the value 14, 30 or 60 days earlier |

Missing history produces missing values. Check coverage by class and fold before comparing models. The existing CSV can be reviewed without downloading ocean data. To regenerate it, authenticate with Copernicus as described in the [setup instructions](README.md#setup-and-installation), then run the following from the repository root in a working copy. This command writes to the standard output CSV.

```bash
python scripts/extract_bgc_features.py
```

## Modeling files

The files below are in [data/processed](data/processed/). Start with the paired dataset and the saved fold assignments when reviewing the baseline experiment.

| File | Purpose |
| --- | --- |
| [hab_model_dataset_initial.csv](data/processed/hab_model_dataset_initial.csv) | Expanded sample of 382 reported events and 382 matched comparison dates |
| [hab_model_dataset_methodology.json](data/processed/hab_model_dataset_methodology.json) | Random seed, pairing rules, predictors and validation settings |
| [lfo_cross_validation_assignments.csv](data/processed/lfo_cross_validation_assignments.csv) | Record assignments for the expanding training and validation periods |
| [lfo_cross_validation_summary.csv](data/processed/lfo_cross_validation_summary.csv) | Date boundaries and class counts for each fold |
| [seasonal_random_forest_lfo_results.csv](data/processed/seasonal_random_forest_lfo_results.csv) | Results by fold and model configuration |
| [seasonal_random_forest_model_comparison.csv](data/processed/seasonal_random_forest_model_comparison.csv) | Mean scores used in the README |
| [hab_model_dataset_regional.csv](data/processed/hab_model_dataset_regional.csv) | Regional features |
| [hab_model_dataset_bgc.csv](data/processed/hab_model_dataset_bgc.csv) | Historical nutrient features |

The earlier 194-row experiment used 154 training and 40 validation observations. Check the row count before using an older export. Seasonal and regional versions of the same observations should never be appended as additional samples.

## Surface temperature and salinity

We matched each site and date to the nearest daily observation in `cmems_mod_glo_phy_my_0.083deg_P1D-m`. We selected the shallowest depth (about 0.494 m) and a box extending one degree in each direction from the site. For each variable, the statistics summarize differences across valid ocean cells on that date.

| Input | Mean | 95th percentile | Spatial variance |
| --- | --- | --- | --- |
| Potential temperature | `thetao_mean` | `thetao_p95` | `thetao_variance` |
| Salinity | `so_mean` | `so_p95` | `so_variance` |

The seasonal models add `sin_month` and `cos_month` to these six predictors. Keep valid-cell counts, matched dates, depth and buffer size for quality checks. Exclude identifiers, `sample_type`, `is_synthetic` and matching metadata from model inputs because they can reveal how a row was labeled.

## Constructing comparison dates

We selected up to 500 eligible reports by cycling through years, using random seed 42. Each comparison date used the same location and calendar month as its source event, within two years of that event. We required at least 45 days between the paired dates and excluded candidates within 150 km and 30 days of a recorded bloom.

The resulting 382 pairs each contain one report (`target = 1`) and one assumed non-event (`target = 0`). A bloom could have occurred without being reported. The equal class counts reflect the sampling design and cannot establish real-world bloom frequency.

## Validation periods

In the earlier training sample, all 77 reported blooms fell in 2025 or 2026, while 75 of 77 comparison dates fell before 2025. The revised matching procedure produced both classes in all five validation periods. Each fold trains on earlier observations, leaves a gap of at least 30 days and evaluates on later dates.

| Fold | Last training date | Training rows | Validation dates | Reports | Comparison dates |
| ---: | --- | ---: | --- | ---: | ---: |
| 1 | 1997-08-01 | 129 | 1997-09-09 to 2001-12-30 | 62 | 64 |
| 2 | 2001-11-19 | 254 | 2002-01-05 to 2006-10-18 | 59 | 68 |
| 3 | 2006-08-26 | 383 | 2006-10-27 to 2015-06-04 | 61 | 61 |
| 4 | 2015-04-30 | 502 | 2015-06-24 to 2021-06-09 | 71 | 57 |
| 5 | 2021-06-09 | 634 | 2021-07-25 to 2026-09-07 | 60 | 70 |

The five validation periods contain 633 observations in total. The earliest records provide training history. Training sets overlap across folds, so adding their sizes would count some observations repeatedly.

### Check the saved results

Run this cell from the repository root with pandas installed. It checks the saved tables without retraining models or contacting Copernicus.

```python
from pathlib import Path
import pandas as pd

folder = Path("data/processed")
sample = pd.read_csv(folder / "hab_model_dataset_initial.csv")
folds = pd.read_csv(folder / "lfo_cross_validation_summary.csv",
                    parse_dates=["train_end", "validation_start"])
scores = pd.read_csv(folder / "seasonal_random_forest_model_comparison.csv")

assert len(sample) == 764 and sample["target"].value_counts().to_dict() == {0: 382, 1: 382}
assert len(folds) == 5
assert (folds["validation_start"] - folds["train_end"]).dt.days.ge(30).all()
counts = folds[["validation_events", "validation_non_events"]]
assert counts.gt(0).all().all()
assert counts.sum(axis=1).eq(folds["validation_rows"]).all()
print(scores.sort_values("accuracy", ascending=False).round(3).to_string(index=False))
```

## Interpreting the experiments

The highest mean accuracy was 45.6% for Random Forest using the six ocean features. Logistic regression with month had the highest recall (54.3%), meaning it identified a larger share of reported blooms. These are averages across validation periods. No independent holdout result is reported here.

The separate [climatology comparison](README.md#climatology-comparison) asked whether departures from historical conditions helped. F1 fell by 0.006 for logistic regression and 0.015 for Random Forest. For a repeat comparison, use the same eligible observations and folds for both feature sets and verify that the historical reference excludes future information.

The nutrient features stop the day before each observation, while the baseline physics features use the observation date itself. A forecast issued in advance would need all inputs to respect the same forecast cutoff.
