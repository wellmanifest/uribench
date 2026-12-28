# URIBENCH-001

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`check_config`)
- **Cause**: The policy document is not a JSON object, or `schema` is not `wellmanifest.uribench/policy/v1`.
- **Remediation**: Pass a valid JSON object declaring `"schema": "wellmanifest.uribench/policy/v1"`. Compare against [`examples/uribench-policy.json`](../examples/uribench-policy.json).
