# Measuring Accuracy Across Sites, Without Pooling the Data

Once the labeling container runs on more than one client, a natural question is: **how accurate
is it across all of them together?** On FCP you can't copy each site's notes and answers into one
place to find out. You can, however, compute the *aggregate* accuracy with the Rhino SDK's
federated metrics, so only summary numbers ever leave each client.

This guide explains how, and the one idea you have to get right to do it correctly. The companion
notebook [`federated_evaluation.ipynb`](../federated_evaluation.ipynb) runs it end to end on two
simulated sites.

## Contents
- [The one idea: sum the counts, don't average the rates](#the-one-idea-sum-the-counts-dont-average-the-rates)
- [What the container emits](#what-the-container-emits)
- [Computing each metric with the SDK](#computing-each-metric-with-the-sdk)
- [What stays private](#what-stays-private)
- [Caveats](#caveats)

## The one idea: sum the counts, don't average the rates

Every accuracy number here is a **ratio of two counts**:

| Metric | = | Numerator | / | Denominator |
|---|---|---|---|---|
| Accuracy (all fields correct) | | records fully correct | | records scored |
| Precision (a list field) | | true positives | | predicted items |
| Recall (a list field) | | true positives | | true items |
| Trap-leakage rate | | traps wrongly extracted | | traps present |

To combine such a ratio across sites, you add up the numerators and denominators across all sites
and divide **once at the end**. You do **not** average each site's ratio.

Averaging the ratios gives the wrong answer whenever the sites differ in size or difficulty. A
quick example for precision, two sites:

| | True positives | Predicted | Site precision |
|---|---|---|---|
| Site A | 90 | 100 | 0.90 |
| Site B | 5 | 50 | 0.10 |
| **Pooled** | **95** | **150** | **0.633** |

The average of the site precisions is (0.90 + 0.10) / 2 = **0.50**. The real pooled precision is
95 / 150 = **0.633**. The average is off because Site A predicted far more items than Site B, so
it should carry more weight. Summing the counts weights each site automatically; averaging the
rates throws that weight away.

This is why the labeling container, when asked, emits **per-record counts** rather than per-site
percentages: counts add up across records and across sites, and the SDK's federated `Sum` and
`Mean` do exactly that addition on the clients.

> **F1 is not a sum or an average at all.** It's derived from precision and recall
> (`2PR / (P+R)`). So you never aggregate F1 directly: you aggregate the true-positive, predicted
> and true counts, compute the pooled precision and recall from them, and then compute F1 from
> those. Averaging per-site F1 is doubly wrong.

## What the container emits

Pass `"federated_eval": true` in `run_params` (together with the known-answers input, as in
[Measuring accuracy when you can't see the data](../README.md#measuring-accuracy-when-you-cant-see-the-data)),
and the run writes a third output dataset: **one row per scored record, of integer counts only.**
No labels, no note text, no ids of what was right or wrong — just counts. The columns:

| Column | Meaning |
|---|---|
| `<id column>` | the record id (so a site can join back to its own data; it never leaves) |
| `all_fields_correct` | 1 if every field matched the answer key for this record, else 0 |
| `parse_failure` | 1 if the model's output couldn't be parsed |
| `tp_<field>` | true positives for a list field (predicted items that matched a true item) |
| `npred_<field>` | items the model predicted for that field |
| `ntrue_<field>` | items in the answer key for that field |
| `exact_<field>` | 1 if the predicted list matched the true list exactly |
| `trap_present_<kind>` | 1 if the record contained a trap of this kind (e.g. a planned procedure) |
| `trap_leaked_<kind>` | 1 if that trap was wrongly extracted |

Each site produces one such dataset from its own run. A dataset is written only if the site has at
least `min_eval_records` records (20 by default), so a tiny site never emits per-record rows.

## Computing each metric with the SDK

Collect the per-record metric dataset UID from each site's run, then aggregate across them with
[`project.aggregate_dataset_metric`](https://docs.rhinofcp.com/), which runs the query on every
client and returns only the combined result.

```python
from rhino_health.lib.metrics import Mean, Sum

sites = [site_a_metrics.uid, site_b_metrics.uid]  # the per-record metric datasets, one per site

# Cross-site accuracy: a federated Mean of a 0/1 column is the pooled fraction (it is
# count-weighted: sum of 1s across all sites, divided by the total number of records).
accuracy = session.project.aggregate_dataset_metric(sites, Mean(variable="all_fields_correct"))

# Precision / recall / F1 for a list field: aggregate the COUNTS, then divide.
def summed(column):
    resp = session.project.aggregate_dataset_metric(sites, Sum(variable=column))
    return resp.output["sum"]

for field in ["conditions", "medications", "procedures"]:
    tp = summed(f"tp_{field}")
    precision = tp / summed(f"npred_{field}")
    recall = tp / summed(f"ntrue_{field}")
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    print(f"{field}: P={precision:.3f} R={recall:.3f} F1={f1:.3f}")

# Trap-leakage rate for one kind of trap, across sites:
leak = summed("trap_leaked_planned_procedure") / summed("trap_present_planned_procedure")
```

`Mean` and `Sum` are the only two aggregations needed, because every metric reduces to them.
`aggregate_dataset_metric` requires an *aggregatable* metric (these both are); the single-dataset
`dataset.get_dataset_metric` works the same way for one site.

## What stays private

- **Only aggregates leave the client.** Each `aggregate_dataset_metric` call returns one combined
  number. The per-record dataset stays on the site that produced it.
- **The per-record rows are counts, not content.** The most granular thing in them is "this record
  was fully correct / not", and small integer counts per field. There are no labels, no text, and
  no indication of *which* item was missed.
- **Low-count groups are protected.** The container suppresses the whole per-record output below
  `min_eval_records`, and FCP's federated metrics apply their own minimum-group-size and
  differential-privacy protections when aggregating (see [Caveats](#caveats)).

If even per-record correctness flags are more than a site wants to store, use the summary
accuracy output instead (`metric`/`count`/`total` per metric, one row each) and sum its `count`
and `total` columns across sites by hand — the same arithmetic, one row per site instead of one
per record. The per-record form is what lets the SDK do the summing for you.

## Caveats

- **Differential privacy adds noise.** FCP can add calibrated noise to federated results. For a
  `Sum` of thousands of items the relative effect is tiny; for a rare trap present only a handful
  of times per site, the noise can be a meaningful fraction of the count. Read a leakage rate
  built on small denominators with that in mind.
- **Minimum group size.** A federated metric over a site contributing fewer than the platform's
  minimum number of records may be refused or returned empty. Keep each site's evaluation sample
  above `min_eval_records`.
- **Match the split across sites.** Use the same `"eval_split"` (`"test"`, usually) at every site,
  so you're combining comparable samples.
- **Verify once against a pooled result** on data you *can* see (synthetic or public), as the
  notebook does: aggregate across the two sites with the SDK, then pool the same rows locally and
  check the numbers match. It's the cheapest way to be sure your column names and aggregations are
  right before trusting the number on data you can't see.
