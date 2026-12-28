# URIBENCH-002

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`check_config`)
- **Cause**: `objective` is missing or not one of `quality_first`, `balanced`, `low_cost`.
- **Remediation**: Set `objective` to `quality_first` (recommended), `balanced`, or `low_cost`.
