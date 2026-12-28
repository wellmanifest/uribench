# URIBENCH-003

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`check_config`)
- **Cause**: `grants_execution_authority` is not `false` or `authority` is not one of `observation_only_no_execution_grant` or `recommendation_only_not_execution_grant`.
- **Remediation**: Keep benchmark policy strictly read-only (`"grants_execution_authority": false` and a read-only `authority` value).
