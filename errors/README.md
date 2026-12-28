# URIBench Error Catalog

Consumer-facing index of finding codes emitted by `standard/uribench_check.py`.

## Error Codes

| Code | Meaning | Runbook |
|---|---|---|
| `URIBENCH-001` | Policy document is not a JSON object or has invalid `schema` | [`URIBENCH-001.md`](URIBENCH-001.md) |
| `URIBENCH-002` | `objective` is missing or outside `quality_first`, `balanced`, `low_cost` | [`URIBENCH-002.md`](URIBENCH-002.md) |
| `URIBENCH-003` | Policy grants execution authority or uses a non-read-only `authority` value | [`URIBENCH-003.md`](URIBENCH-003.md) |
| `URIBENCH-004` | `fail_closed_halt_classes` is missing `environment_or_tool_unevaluable` | [`URIBENCH-004.md`](URIBENCH-004.md) |
| `URIBENCH-005` | `service_url` is malformed or does not bind strictly to loopback | [`URIBENCH-005.md`](URIBENCH-005.md) |
| `URIBENCH-006` | `runs_dir` or `lock_path` is absolute or under `/tmp`, `.local/state`, or `.local/share` | [`URIBENCH-006.md`](URIBENCH-006.md) |
| `URIBENCH-007` | `continuous` block is malformed, disables `isolated_worktrees`, or sets invalid `max_tickets_per_cycle` | [`URIBENCH-007.md`](URIBENCH-007.md) |

## See Also

- Overview: [`README.md`](../README.md)
- Policy specification: [`docs/standard/POLICY.md`](../docs/standard/POLICY.md)
