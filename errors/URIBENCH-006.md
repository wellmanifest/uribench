# URIBENCH-006

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`_check_storage_paths`)
- **Cause**: `runs_dir` or `lock_path` is absolute or contains `/tmp`, `.local/state`, or `.local/share`.
- **Remediation**: Use repository-relative storage paths outside `/tmp` and `~/.local/{state,share}`.
