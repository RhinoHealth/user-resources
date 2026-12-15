# Phenotype guide

How to help the user define each phenotype explicitly, check it against the data, and lock it. The researcher owns the definition; your job is to prompt for the right information, check it, and explain what you find.

## Contents

1. List the phenotypes the study needs
2. The phenotype template (send this to the user)
3. When the user has no code list
4. Checking a concept set against the data
5. Rule decisions and defaults
6. Sanity check (1c)
7. Presenting results
8. Pitfalls

## 1. List the phenotypes the study needs

From the Phase 0 intake, list every concept-based ingredient, not only the disease:

| Role | Example question it answers |
|---|---|
| Entry | Who enters the cohort, and on what date? |
| Exclusion | Who must be removed (e.g. a competing diagnosis)? |
| Supporting evidence | Is a confirming drug or procedure required? |
| Exposure | Which treatment or characteristic defines the groups? |
| Outcome | What event are we following? |
| Covariates | What do we adjust for or describe in Table 1? |

Confirm the list: "To answer this, we need definitions for: <entry>, <exclusion>, <exposure>, <outcome>. Anything to add or remove?"

## 2. The phenotype template

Send this to the user for each phenotype. Pre-fill anything you already know and mark it.

```
PHENOTYPE: <name>
Role:                  entry | exclusion | supporting evidence | exposure | outcome | covariate
Clinical description:  <one or two sentences: what this means and how it shows up in the data>
Codes:                 <OMOP concept IDs, or source codes (ICD-10-CM, NDC, CPT) — paste your list>
Include descendants:   yes / no   (default: yes)
Codes to exclude:      <any concepts to remove from the set>
Where it's recorded:   <diagnosis | medication | procedure | lab | observation | visit>  (I can work this out)
Rule:                  <e.g. at least 2 records on different dates within 365 days>
Time window:           <relative to index, e.g. any time before index; within 30 days after>
Care setting:          <any | inpatient | ED | outpatient>
Source of definition:  <your team's standard list, published paper, OHDSI library, new>
```

Tips to give the user:
- "A one-sentence clinical description helps me check whether the codes match what you mean."
- "Source codes like ICD-10 are fine; I'll check how they map in this data."
- "If you're unsure about a field, leave it blank and I'll propose a default."

## 3. When the user has no code list

In order:
1. **Search the project.** If `concept` is registered, run a concept-search code object by name (and synonyms the user suggests). If an OMOP vocabulary is loaded as a Rhino vocabulary, `rhino_vocabulary_search` works for flat name search.
2. **Search the data.** `value_counts` on the relevant concept column shows what is actually recorded; a concept-label code object (see `code-object-patterns.md`) adds names.
3. **Web search**, only if a web search tool is available in this session: OHDSI Phenotype Library, published code lists.
4. **Ask the user to look it up:** "I can't verify concept IDs for this here. Could you look it up in ATHENA (athena.ohdsi.org) or the OHDSI Phenotype Library and paste the concept IDs?"

Never fill a gap with concept IDs from memory. Present any candidate list as a draft for the user to review.

## 4. Checking a concept set against the data

Use the concept-check pattern in `code-object-patterns.md`. It reads the event table plus `concept` and `concept_ancestor`, expands the set, and writes one row per matching record or patient with a readable concept label.

Then:

| Question | Metric on the output |
|---|---|
| Patients per concept in the set | `value_counts` on `concept_label`, person-grain output, `match_type = in_set` |
| Records per concept | same on record-grain output |
| Related concepts missing from the set | `value_counts` on `concept_label`, `match_type = name_match_not_in_set` |
| How the user's source codes map | `value_counts` on `concept_label`, `match_type = source_code_match` |

Review with the user:
- **Dominant concepts:** expected, or a coding artifact?
- **Name matches not in the set:** recommend add / leave out / your call, with a reason. Some are clearly wrong ("family history of …").
- **Source code mapping:** if the user's ICD-10 codes land outside the set, the set is incomplete.
- **Concepts with no records** are harmless; they just don't occur here.
- **Suppression:** a concept missing from results may have fewer than 5 patients.

If vocabulary tables are not registered, skip expansion and mapping; check the user's expanded list directly with `value_counts` on the concept column filtered by `in`.

## 5. Rule decisions and defaults

Ask a short group at a time. Record answers in spec section 1.

| Decision | Ask | Default (claims, chronic condition) |
|---|---|---|
| Records required | "Should one record be enough, or two on different dates to reduce false positives?" | 2 on distinct dates within 365 days |
| Care-setting shortcut | "Should one record during a hospital stay or ER visit count on its own?" | Yes, after confirming which visit concepts occur |
| Index date | "Should the start date be the first record, or the date the rule is met?" | First qualifying record |
| Supporting evidence | "Should we also require a related medication or procedure?" | No; offer as a stricter variant |
| Exclusions | "Who should be excluded, and over what window?" | Ask; propose clinically obvious ones |
| Incident vs prevalent | "Newly diagnosed only? How long with no prior records?" | Prevalent; if incident, 365 days washout |
| Prior observation | "How much enrollment before the start date?" | 365 days |
| Age | "Age range at the start date?" | From intake |

Outcome phenotypes also need: the window after index, whether repeat events count, and the minimum gap between events.

## 6. Sanity check (1c)

Purpose: does the rule find the right people? (Feasibility asks whether there are enough.)

Build a candidates dataset (see `code-object-patterns.md`) with the chosen rule and two or three variant flags, then:

| Check | Call | Look for |
|---|---|---|
| Rule sensitivity | `sum` of each variant flag | How much stricter rules shrink the count; a big drop from 1 to 2 records suggests many one-off codes |
| Entry drivers | `value_counts` on the index concept label | Which concepts trigger entry |
| Calendar trend | `count` grouped by index year | Jumps suggest coding changes (ICD-9 → ICD-10, October 2015) or data artifacts |
| Age and sex | `count` grouped by age group and sex | A pattern plausible for the condition |
| Exclusion impact | `count` where entry = 1 and exclusion flag fails | How many are removed |

Prevalence needs a denominator. If the extract was selected on the condition, prevalence against it is meaningless.

Summarize in plain language, let the user adjust or lock the definition, and mark it `[confirmed]`.

## 7. Presenting results

Concept set review:

| Concept ID | Name | Vocabulary | Descendants | Patients | Source |
|---|---|---|---|---|---|
| <id> | <name> | <vocab> | yes | <n> | user list |

Then a separate list of name matches not in the set, each with a recommendation and reason.

Rule comparison:

| Rule | Patients | vs. 1 record |
|---|---|---|
| Any 1 record | <n> | — |
| 2 records within 365 days | <n> | <%> |
| 2 records or 1 inpatient/ED | <n> | <%> |

## 8. Pitfalls

- Parent concept without descendants misses most records.
- Filtering on `*_source_value` instead of `*_concept_id` mixes vocabularies; use source codes only to check mapping.
- Drug ingredients and classes rarely appear in `drug_exposure` directly; expand to descendants.
- Some condition-like concepts live in `observation`; check `domain_id`.
- Record counts reported as patients.
- Joining event tables on `person_id` without reducing grain inflates counts.
