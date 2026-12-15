# Diagnosing rhino-health errors

Process: (1) identify the exception class and the failing SDK call from the traceback, (2) match a row below,
(3) confirm against `sdk_reference.md` / `metrics_reference.md`, (4) look for a second error the first one hid,
(5) return the full corrected script with each fix commented.

Always ask for (or check) the SDK version first: many errors are version mismatches (`version.md`).

| Symptom | Likely cause | Fix |
|---|---|---|
| `ImportError: cannot import name 'FilterVariable' from 'rhino_health.lib.metrics'` (also `FilterBetweenRange`) | Not exported from `lib.metrics` | `from rhino_health.lib.metrics.filter_variable import FilterVariable, FilterBetweenRange` |
| `ModuleNotFoundError: rhino_health.metrics` / `rhino_health.endpoints` | Guessed import path | Use `rhino_health.lib.metrics` / `rhino_health.lib.endpoints.<x>.<x>_dataclass` (patterns.md §15) |
| `ImportError` for a class listed in the docs | Installed SDK is older than the docs | Upgrade (`version.md`) |
| `AttributeError: EQUALS` on `FilterType` | Wrong member name | `FilterType.EQUAL` (patterns.md §5 lists all members) |
| `ValidationError ... data_filters.0 Input should be a valid dictionary or instance of DataFilter` | A `FilterVariable` was passed in `data_filters` | Pass dicts with `filter_column`/`filter_value`/`filter_type`, or move the filter into `variable=FilterVariable(...)` (patterns.md §5) |
| `ValidationError ... FilterBetweenRange lower Field required` | Used `min=`/`max=` | `FilterBetweenRange(lower={...}, upper={...})` |
| `ValidationError ... group_by.groupings.0 Input should be a valid string` | Groupings given as dicts | `group_by={"groupings": ["Col"]}` |
| `ValidationError ... Field required` on a metric | Wrong parameter name for that metric | Look up the class in `metrics_reference.md` (e.g. `TTest` needs `numeric_variable` + `categorical_variable`) |
| `ValidationError ... Input should be a valid string` on a `*_uid(s)` field | A Dataset/Project object or a UUID object was passed | Pass `str(obj.uid)` |
| `TypeError` / `AttributeError` calling `aggregate_dataset_metric` | `List[Dataset]` instead of `List[str]` | `[str(d.uid) for d in datasets]` |
| `ValidationError` on `input_dataset_uids` for `CodeObjectRunInput` | Flat list | Double-nest: `[[uid1, uid2]]` |
| `ValidationError` on `input_dataset_uids` for `DataHarmonizationRunInput` | Double-nested by mistake | Single list: `[uid1, uid2]` |
| `AttributeError: 'NoneType' object has no attribute 'uid'` | A `get_*_by_name()` lookup found nothing | Add a None check; verify the name, the project and the environment |
| `NotAuthenticatedError` / HTTP 401 | Expired session, wrong password, or MFA required | Log in again; add `otp_code=` if MFA is on |
| HTTP 401 with correct credentials | Logged in to the wrong environment (default is production) | Pass `rhino_api_url=ApiEnvironment.<ENV>` (patterns.md §1) |
| `IndexError` / `TypeError` on `output_dataset_uids` | Treated as a flat list | `.root[w].root[o].root[d]` (patterns.md §10) |
| `AttributeError` / `TypeError` on `schema_fields` | `SchemaFields` is a RootModel | `.root` for the list, `.field_names` for names |
| Run fails: "Output 0 is not a DataFrame" | GC container wrote no output | Write at least one DataFrame to `/output/0/dataset.csv` |
| `INTERNAL_ERROR` when registering a dataset | Usually a file path or mount problem on the Rhino Client, not a parameter error | Check the path exists under `/rhino_data/` on the client |
| `wait_for_completion` times out | Default timeout (500 s) too short | Raise `timeout_seconds`; the run keeps going on the platform |
| Pooled metric covers fewer sites than expected, no error | A dataset failed k-anonymization and was dropped | Check `response.warnings`; widen groups or drop filters |
| `KeyError` or `None` inside metric output | Column name doesn't match the schema (case-sensitive) | Compare with `dataset` schema / `schema.schema_fields.field_names` |
| `ValidationError` on an enum field of a *response* (e.g. a status) | Backend added a value the installed SDK doesn't know | Upgrade the SDK; meanwhile use the raw API (patterns.md §14) |
| Enum prints as `CodeRunStatus.COMPLETED` | Printing the enum object | Use `.value` |
| `RateLimitException` | Too many calls in a loop | Back off and retry; batch work into fewer calls |

## Errors that often appear together
- **Old example code:** wrong import path, `EQUALS`, and FilterVariable-in-data_filters usually come as a set.
  Fix all three in one pass.
- **Chained lookups without checks:** one missing resource surfaces as a NoneType error several lines later.
  Add a None check after every lookup.
- **Wrong execution method:** single UID passed to `aggregate_dataset_metric`, or a list to `get_dataset_metric`.

## Response format
1. **What went wrong:** the exception and the line that raised it, quoted from the traceback.
2. **Why:** the SDK behavior behind it.
3. **Corrected code:** the complete script, with a short comment on each changed line.
