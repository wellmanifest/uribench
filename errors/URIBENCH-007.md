# URIBENCH-007

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`_check_continuous`)
- **Cause**: `continuous` is not a JSON object, `isolated_worktrees` is not `true`, or `max_tickets_per_cycle` is not an integer in `1..10`.
- **Remediation**: Set `"continuous": {"isolated_worktrees": true, "max_tickets_per_cycle": <1..10>}`.
