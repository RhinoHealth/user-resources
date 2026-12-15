# OMOP CDM tables for cohort work

Use this to map each study criterion to a table, plan joins, and explain OMOP to users. Based on OMOP CDM v5.4; actual registered tables and columns vary by deployment, so always confirm with `rhino_dataset_list` and `rhino_dataset_get_schema`.

## Contents

1. Where each kind of criterion lives
2. Clinical tables
3. Derived tables
4. Vocabulary tables
5. Join keys and grain
6. Key concepts to explain to users

## 1. Where each kind of criterion lives

| Criterion | Table | Concept column | Date column |
|---|---|---|---|
| Age, sex | `person` | `gender_concept_id` | `birth_datetime` for exact age; `year_of_birth` (+ month/day) otherwise |
| Enrollment, lookback, follow-up | `observation_period` | — | `observation_period_start_date`, `observation_period_end_date` |
| Diagnosis | `condition_occurrence` | `condition_concept_id` | `condition_start_date` |
| Medication dispensing or administration | `drug_exposure` | `drug_concept_id` | `drug_exposure_start_date` (+ `days_supply`) |
| Procedure | `procedure_occurrence` | `procedure_concept_id` | `procedure_date` |
| Lab result, vital sign | `measurement` | `measurement_concept_id` | `measurement_date`; value in `value_as_number` |
| Smoking, history, other facts | `observation` | `observation_concept_id` | `observation_date` |
| Care setting (inpatient, ED, outpatient) | `visit_occurrence` | `visit_concept_id` | `visit_start_date`, `visit_end_date` |
| Device | `device_exposure` | `device_concept_id` | `device_exposure_start_date` |
| Death | `death` | `cause_concept_id` | `death_date` |
| Insurance enrollment (claims) | `payer_plan_period` | — | `payer_plan_period_start_date`, `_end_date` |
| Continuous drug use | `drug_era` | `drug_concept_id` (ingredient) | `drug_era_start_date`, `drug_era_end_date` |
| Continuous condition span | `condition_era` | `condition_concept_id` | `condition_era_start_date`, `_end_date` |
| Cost | `cost` | — | linked via event IDs |

## 2. Clinical tables

| Table | One row per | Notes |
|---|---|---|
| `person` | Person | Base population for the funnel. Standard gender concepts are typically 8507 (male) and 8532 (female); confirm with `value_counts`. |
| `observation_period` | Continuous span when the person's data is captured | A person can have several. The span containing the index date defines lookback and follow-up. |
| `visit_occurrence` | Encounter | `visit_concept_id` gives setting. Common standard values: inpatient 9201, outpatient 9202, emergency room 9203; confirm which occur with `value_counts` before relying on them. |
| `condition_occurrence` | Diagnosis record | `condition_source_value` holds the original code (e.g. ICD-10-CM). `condition_type_concept_id` gives provenance (claim, EHR problem list). |
| `drug_exposure` | Dispensing, prescription, or administration | Dispensed products are clinical or branded drugs, below ingredients in the hierarchy. `days_supply` and `quantity` support adherence and dose work. |
| `procedure_occurrence` | Procedure | |
| `measurement` | Lab or vital | `value_as_number`, `unit_concept_id`, `range_low`, `range_high`. Check units before comparing values. |
| `observation` | Clinical fact not fitting elsewhere | Some condition-like concepts live here (family history, "management" concepts). |
| `death` | Person who died | Often incomplete in claims. |

## 3. Derived tables

`drug_era` and `condition_era` collapse records into continuous spans (by ingredient for drugs, with a standard gap). Use them for persistence and treatment-pattern questions if registered. They are derived, so check how they were built if precision matters.

## 4. Vocabulary tables

| Table | Use |
|---|---|
| `concept` | One row per concept: `concept_id`, `concept_name`, `domain_id`, `vocabulary_id`, `concept_class_id`, `standard_concept` (`S` = standard), `concept_code` (e.g. the ICD-10 code) |
| `concept_ancestor` | Every ancestor → descendant pair, including self. Used to expand a concept to all descendants. |
| `concept_relationship` | Pairwise links. `'Maps to'` connects source codes (ICD-10-CM, NDC) to standard concepts. |
| `concept_synonym` | Alternative names; helps name searches. |

Vocabulary tables contain no patient data. If they are registered, phenotyping can be checked fully in-platform. If not, the user must supply expanded concept lists.

## 5. Join keys and grain

| Join | Key |
|---|---|
| Any clinical table ↔ `person` | `person_id` |
| Event ↔ its visit | `visit_occurrence_id` |
| Event concept ↔ `concept` | `<domain>_concept_id` = `concept_id` |
| Concept ↔ descendants | `concept_ancestor.ancestor_concept_id` → `descendant_concept_id` |
| Source code ↔ standard | `concept_relationship` (`concept_id_1` source, `concept_id_2` standard, `relationship_id = 'Maps to'`) |
| Event ↔ enrollment span | `person_id` and event date between observation period start and end |

**Grain rules:**
- Clinical event tables are event grain: many rows per person.
- Joining two event tables on `person_id` alone multiplies rows (many-to-many). Reduce each side to the needed grain first (e.g. first qualifying date per person), then join.
- Cohort and analysis datasets should be person grain: one row per person.
- Always state the output grain of a derived dataset.

## 6. Key concepts to explain to users

- **Standard vs source codes.** Claims arrive as ICD-10-CM, NDC, CPT. OMOP maps them to standard concepts (SNOMED for conditions, RxNorm for drugs) in `*_concept_id`. The original stays in `*_source_value`. Analyses use the standard columns.
- **Descendants.** Vocabularies are hierarchies, and records are usually coded at specific child concepts. A concept set should include the parent and all descendants unless there is a reason not to.
- **Code list vs concept set vs cohort.** A code list (epidemiology term) is the set of codes defining a variable. A concept set is the same as standard concept IDs with descendant and exclusion flags. A cohort is the people meeting a rule built from concept sets, with an index date.
- **Drugs.** Drug classes and ingredients sit above dispensed products; drug concept sets always need descendant expansion.
- **Claims specifics.** Enrollment (`observation_period`) defines what can be observed. A single diagnosis may be a rule-out code, so two records on different dates are often required. Data before October 2015 may be ICD-9-CM coded.
