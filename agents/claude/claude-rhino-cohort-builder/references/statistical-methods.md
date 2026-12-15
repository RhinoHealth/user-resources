# On-site survival and paired analyses

Use `rhino_metric_run` when the native metric matches the requested method. For a missing statistic or an unverified variant, use the applicable recipe with `rhino_join_query` on a single site. Adapt the input columns and cohort filter, and assign the permitted aggregate result to `df_output`. Use an authorized code object if the join route is unavailable or cannot support the analysis. Apply the site's disclosure rules to all outputs.

## Two-group log-rank (not returned by `kaplan_meier`)

Use the native `kaplan_meier` metric for the survival curves; it also works across sites, which this recipe does not. Read each median from the native curve: in time order, the first event time with survival at or below 0.5. Report “median not reached” when the complete curve stays above 0.5. Use the recipe's median only as a fallback, when the returned points are truncated or rounded around the crossing.

The recipe rebuilds the at-risk and event counts that log-rank needs, so the per-group median comes with it. Use one row per patient with the confirmed cohort, time origin, event, censoring, and group. Validate finite nonnegative durations, 0/1 event coding, group sizes, and missingness. State any exclusions. At each exact event time, keep patients censored at that time in the risk set. The recipe returns group counts, medians if needed, and the two-group log-rank chi-square and p-value. For more than two groups, use a verified multigroup implementation if authorized. Label Cox Wald p-values as Cox results. If the log-rank p-value underflows, report it as below numerical precision and give the test statistic.

Keep patient rows in the calculation input. For a statistics-only run, build `df_output` from the permitted summaries with one row per group and each comparison statistic stored once. Omit patient IDs and patient-level rows. Read group values with grouped metrics and the comparison with an ungrouped metric. Use `median_reached` to distinguish a missing median from day zero. If the platform suppresses a summary, use an approved aggregate readout or report it as unavailable.

```python
# validate: skip  (runs on-site inside a code object: needs pandas/numpy and /input files)
import math
import numpy as np
import pandas as pd

def summarize_survival(cohort, time, event, group):
    data = cohort[[time, event, group]].dropna()
    times = np.sort(data.loc[data[event] == 1, time].unique())
    groups = {}
    counts = []
    for label, rows in data.groupby(group, observed=True):
        duration = np.sort(rows[time].to_numpy())
        event_idx = np.searchsorted(times, rows.loc[rows[event] == 1, time])
        deaths = np.bincount(event_idx, minlength=len(times))
        at_risk = len(duration) - np.searchsorted(duration, times, side="left")
        hazard = np.divide(deaths, at_risk, out=np.zeros(len(times)), where=at_risk > 0)
        crossing = np.flatnonzero(np.cumprod(1 - hazard) <= 0.5)
        events = len(event_idx)
        groups[label] = {
            "n": len(rows), "events": events, "censored": len(rows) - events,
            "median": times[crossing[0]] if crossing.size else None,
        }
        counts.append((at_risk, deaths))

    result = {"groups": groups, "logrank_statistic": None, "logrank_p": None}
    if len(counts) == 2:
        (risk_a, deaths_a), (risk_b, deaths_b) = counts
        risk = risk_a + risk_b
        deaths = deaths_a + deaths_b
        fraction = risk_a / risk
        eligible = risk > 1
        variance = (
            (deaths * fraction * (1 - fraction))[eligible]
            * (risk - deaths)[eligible] / (risk[eligible] - 1)
        ).sum()
        if variance > 0:
            statistic = float((deaths_a - deaths * fraction).sum() ** 2 / variance)
            result.update(logrank_statistic=statistic, logrank_p=math.erfc(math.sqrt(statistic / 2)))
    return result

# Example output for a dataset with followup_days, event, and treatment.
result = summarize_survival(df1, "followup_days", "event", "treatment")
df_output = pd.DataFrame([
    {"treatment": group, **stats, "median_reached": int(stats["median"] is not None)}
    for group, stats in result["groups"].items()
], columns=["treatment", "n", "events", "censored", "median", "median_reached"])
if not df_output.empty:
    for column in ("logrank_statistic", "logrank_p"):
        df_output[column] = pd.Series([result[column]], dtype=float)
```

## Wilcoxon signed-rank and ICC

Verify the native statistic and p-value convention, or the ICC variant, before using the result. Use complete matched pairs. Round follow-up minus baseline to documented measurement precision where applicable. This example uses a two-sided Wilcoxon test with zeros excluded, average ranks for ties, and a normal approximation without continuity correction. The ICC is two-way random effects, absolute agreement, single measurement, also called ICC(2,1). Use a verified method for other requested variants and report unavailable statistics explicitly.

```python
# validate: skip  (runs on-site inside a code object: needs pandas/numpy and /input files)
import math
import numpy as np
import pandas as pd

def summarize_paired_tests(data, baseline, followup, decimals=None):
    pairs = data[[baseline, followup]].dropna().to_numpy(dtype=float)
    n, k = pairs.shape
    diff = pairs[:, 1] - pairs[:, 0]
    if decimals is not None:
        diff = np.round(diff, decimals)
    diff = diff[diff != 0]
    statistic = p_value = icc = None
    if diff.size:
        ranks = pd.Series(np.abs(diff)).rank(method="average").to_numpy()
        positive = ranks[diff > 0].sum()
        negative = ranks[diff < 0].sum()
        statistic = float(min(positive, negative))
        z = (positive - negative) / np.sqrt(np.square(ranks).sum())
        p_value = math.erfc(abs(z) / math.sqrt(2))

    if n >= 2:
        row_mean = pairs.mean(axis=1, keepdims=True)
        col_mean = pairs.mean(axis=0, keepdims=True)
        grand = pairs.mean()
        ms_rows = k * np.square(row_mean - grand).sum() / (n - 1)
        ms_cols = n * np.square(col_mean - grand).sum() / (k - 1)
        ms_error = np.square(pairs - row_mean - col_mean + grand).sum() / ((n - 1) * (k - 1))
        denom = ms_rows + (k - 1) * ms_error + k * (ms_cols - ms_error) / n
        if denom:
            icc = float((ms_rows - ms_error) / denom)
    return {
        "wilcoxon_statistic": statistic,
        "wilcoxon_p": p_value,
        "icc_absolute_agreement": icc,
    }
```
