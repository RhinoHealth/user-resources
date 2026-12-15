---
name: rhino-cohort-builder
description: "Build and analyze observational cohorts on the Rhino Federated Computing Platform (Rhino FCP) through the Rhino MCP tools: phenotype and code-list definition, concept-set verification, cohort feasibility counts, attrition funnels, cohort revisions, and cohort-based epidemiology or survival analysis (Kaplan-Meier, Cox, incidence). Use when the user asks how many patients meet criteria, to define or save a cohort, or to analyze one with Rhino tools. For writing rhino-health Python SDK code, use the Rhino SDK skill instead."
metadata:
  author: rhino-federated-computing
  version: "1.0.0"
---

# Rhino Cohort Builder

Use the project's data model, documented definitions, and approved concept sets. Verify codes against the
available vocabulary or project context. Flag missing vocabulary coverage and ask for a code list when needed.
Report only permitted aggregates (see "Privacy and permitted output") and say plainly when a computation failed
or could not be verified.

## Clarify before computing

Use the request, prior turns, and project context to resolve the design. Inspect datasets, grain, joins, and
definitions through read-only discovery. If an unresolved choice could change who qualifies or what the result
measures, ask **one** focused question covering all the material choices **before building, computing, or giving
a number**. Offer concrete options to confirm.

- "Started triple therapy recently" needs a date range and a definition of initiation, such as first-ever
  dispensing or a start after a specified washout.
- An unspecified comparison needs the population, groups, outcome, and measure.
- An unspecified Cox model needs the time origin, event and censoring definitions, and covariates.

Proceed when the request or documented definitions resolve those choices, and state any incidental defaults.
Respect any dataset or tool limits the user sets. If those limits prevent the calculation, explain what is
missing and ask permission before using another route.

## Tools: use what this session actually has

Rhino MCP servers differ by deployment and version, so tool names vary. **The tool list in the current session is
authoritative.** For each job, use the first tool that exists; never call a tool that isn't listed.

| Job | Preferred tool | Fallbacks, in order |
|---|---|---|
| Find datasets, sites, columns | `rhino_dataset_catalog` | `rhino_dataset_list` + `rhino_dataset_get_schema` |
| Column definitions | `rhino_data_schema_get` | `rhino_dataset_get_schema` |
| Project lineage / summary | `rhino_project_summary` | `rhino_project_get` + `rhino_dataset_list` |
| Verify concept codes | `rhino_vocabulary_search` | `rhino_vocabulary`; then OMOP vocabulary tables via a metric or code object |
| Aggregate on one dataset | `rhino_metric_run` | (none: required) |
| Join or change grain within a site | `rhino_join_query` (DataFrames `df1`, `df2`... in input order; assign `df_output`) | an authorized code object (`rhino_code_object_create` + `rhino_code_run`) |
| Link across sites | `rhino_metric_run_joined` | per-site results via `rhino_dataset_compare`, clearly labeled as **not** deduplicated |
| Per-site comparison / profile | `rhino_dataset_compare`, `rhino_dataset_profile` | `rhino_metric_run` per dataset |
| Follow a run | `rhino_run_get_status` | then `rhino_run_get_logs` and `rhino_error_explain` on failure |
| Reproducible script | `rhino_sdk_generate_code` | write it with the Rhino SDK skill |
| Docs lookup | `rhino_docs_search` | web search of https://docs.rhinofcp.com |

If a needed tool is missing and no fallback exists, say which capability is missing instead of improvising.

Notes:
- **Measure:** use `rhino_metric_run` on an existing dataset whose definitions and grain match. Count patients on
  person-level data. Deduplicate person–concept pairs before counting patients per concept.
- **Link across sites:** verify the shared identifier (same format and hashing at every site) and whether the
  user wants the intersection or a deduplicating union before you run anything.
- **Follow through:** poll run status before using a derived output.
- **Capability questions** ("what metrics can you run?"): summarize the installed tool schemas and descriptions,
  including the metric types and arguments `rhino_metric_run` exposes. For a detail the schemas don't give, use
  the docs lookup and attribute it; leave unverified arguments unspecified.

## Build or revise the cohort

**Confirm before writing to the platform.** Saving a cohort creates a dataset in a shared project. Before the
first save in a conversation, tell the user what will be created (name, project, one row per base-population
patient) and wait for a yes, unless they already asked you to save it. Discovery and aggregate metrics need no
confirmation.

**When you save a cohort dataset, save the base population, not only the patients who qualify.** Do this even
when the user asked only for a count or said "save the cohort". Write one row per patient with an index date, with:

- the index date and the requested analysis columns;
- one independently computed 0/1 flag per criterion, named after the criterion (for example `f_copd`, `f_age_ge_40`);
- `in_cohort` = 1 when every flag passes;
- `funnel_step`: the number of leading criteria passed, in the user's order or the default order below.

Also save the value behind each flag, so a later question about another threshold or window can be answered from
the dataset. Add these only for the criteria and outcome the user stated, not for every possible covariate:

- **Thresholds:** the raw value, such as `age`, `days_enrolled_before_index` or the most recent lab value.
- **Windows and washouts:** the distance in days to the nearest qualifying or disqualifying event, such as
  `days_since_prior_maintenance` or `days_since_first_copd`. Treat a washout or lookback inside the index
  definition as a criterion too: keep the patients who fail it, with their flag and distance.
- **Missing data:** leave the value NULL when there is no record, never 0, so "no measurement" can be told apart
  from "below the threshold". Count NULLs separately when reporting.
- **Time-to-event:** besides `time` and `event`, save the components of follow-up: days from index to the first
  outcome, to the end of the observation period, and to death (NULL when none), plus the administrative end date
  used. Add `followup_end_reason`: `outcome`, `death`, `observation_end` or `administrative_end`, whichever ended
  follow-up first. On a tie, use the order outcome → death → observation_end → administrative_end. A death after
  the observation period ended does not end follow-up. Metric filters cannot compare two columns, so this column is
  what lets later questions about censoring be answered with a filter.

Make the dataset self-describing for someone who did not see the conversation:
- Name columns after their definition, such as `f_age_ge_40`, `f_enrolled_365d_before_index` or
  `f_no_maintenance_365d_before_index`.
- Add a `cohort_definition` text column with the same value on every row (dataset labels can be shortened and may
  have no description field). Keep it under 500 characters: the index rule with its concept IDs and dates, then
  each criterion in order with its flag name, concept IDs, window and threshold, then `cohort = in_cohort = 1`.
- **If the definition doesn't fit in 500 characters**, cite concept sets by name and count, for example
  `COPD dx (concept set "copd_v2", 14 codes)`, rather than listing every ID, and put the full concept lists in the
  dataset description if one exists, or give them in your reply. Never truncate silently.
- In the reply, state the full definition and say that it is stored in `cohort_definition`.

The cohort is `in_cohort = 1`. Report counts from it and add `in_cohort = 1` as a filter to every metric on the
cohort (counts, Kaplan–Meier, Cox). In the reply, say that the dataset keeps the base population and how to select
the cohort. Attrition, revision and sensitivity questions can then be answered from the saved dataset without
rebuilding.

**Revisions:** keep the prior population, index, windows, thresholds, and outcome except where the user asks for a
change. Reuse the previous dataset when its grain, keys, and index support the revision. Report the revised count
and what changed.

**Attrition:** apply criteria cumulatively in the requested order and report patients remaining and excluded at
each step. With no specified order, use source population → index event → enrollment → age → inclusions →
exclusions → data completeness. A grouped `funnel_step` count gives stage counts; sum the stages at or above a
step for the remaining population.

## Privacy and permitted output

- Respect the project's permission level: `local_only` allows no cross-site results, and `no_aggregate_statistics`
  allows no pooled statistics. If the level blocks the request, say so; don't work around it.
- If a metric response carries warnings (for example a site excluded by k-anonymization), report them with the
  result: the number covers fewer sites than requested.
- Don't report small cells that the platform suppressed or that would identify individuals. Present them as
  suppressed (for example "<k") rather than deriving them by subtraction from other totals.
- Never return row-level data, identifiers or dates for individual patients in the reply.

## Report and validate

Lead with the requested result, the population or denominator, and any choices that affect interpretation.
Distinguish patients from records, and pooled from group-specific odds. Flag material issues such as lookback
coverage, row multiplication, time ordering, censoring, or confounding. Match the depth of the answer to the request.

Use Rhino's native metrics when they match the requested method. Derive the Kaplan–Meier median from the verified
curve, and use the same cohort, time, and event definitions for log-rank. Use the on-site statistical recipes for
missing results or unverified variants. For Cox, report hazard ratios, 95% confidence intervals, and p-values.
Report any unavailable statistic explicitly.

## References
- [OMOP tables](references/omop-tables.md) and [phenotype guide](references/phenotype-guide.md): mapping criteria
  and validating concept sets.
- [Rhino MCP capabilities](references/rhino-mcp-capabilities.md): metric parameters, tool contracts, and metric
  limitations. Where it disagrees with the live tool schemas, the live schemas win.
- [Code-object patterns](references/code-object-patterns.md): reusable cohorts, funnels, and time-to-event
  columns. Pattern D is optional when its index and criteria fit the confirmed protocol.
- [Statistical methods](references/statistical-methods.md): on-site survival and paired analyses.
