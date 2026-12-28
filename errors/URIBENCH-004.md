# URIBENCH-004

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`check_config`)
- **Cause**: `fail_closed_halt_classes` is not a list or omits `environment_or_tool_unevaluable`.
- **Remediation**: Declare `fail_closed_halt_classes` as a JSON list containing `"environment_or_tool_unevaluable"`.
