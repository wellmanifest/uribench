# URIBENCH-005

- **Severity**: error
- **Emitter**: `standard/uribench_check.py` (`_check_service_url`)
- **Cause**: `service_url` uses a non-HTTP(S) scheme, lacks a host, or binds to a non-loopback address.
- **Remediation**: Omit `service_url` or bind it strictly to `localhost` or a loopback IP address (`127.0.0.1`, `::1`).
