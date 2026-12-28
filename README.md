# wellmanifest/uribench

Normative Wellmanifest domain pack for a **continuous, quality-first empirical benchmark Single Source of Truth (SSOT)** guiding autonomous coding executors (`koru`, `willman`, `uritask`).

## Boundary & Authority

- **Read-only / advisory**: every `uribench://` query, policy snapshot (`wellmanifest.uribench/policy-snapshot/v1`), and recommendation response MUST carry `authority: "observation_only_no_execution_grant"` or `"recommendation_only_not_execution_grant"` and `grants_execution_authority: false`.
- **Quality First, Cost Secondary**: correctness (`fixed`), zero structural regressions (`complexity_smuggled=false`, `ruff_delta <= 0`), and highest quality tier MUST take precedence over cost; wall-clock speed NEVER overrides quality.
- **No implicit mutation or merge**: benchmark recommendations NEVER grant lease, write, execution, or Validator approval authority.

## Repository Contents

- [`docs/README.md`](docs/README.md) — documentation index
- [`errors/README.md`](errors/README.md) — error catalog and runbooks (`URIBENCH-001` .. `URIBENCH-007`)
- [`docs/standard/POLICY.md`](docs/standard/POLICY.md) — normative rules (`URIBENCH-QUAL-001` .. `URIBENCH-BIND-006`)
- [`models/uribench-policy.schema.json`](models/uribench-policy.schema.json) — configuration schema `wellmanifest.uribench/policy/v1`
- [`models/uribench-execution-record.schema.json`](models/uribench-execution-record.schema.json) — verified execution record schema `uribench.execution-record/v1`
- [`models/uribench-benchmark-binding.schema.json`](models/uribench-benchmark-binding.schema.json) — binding of one record to its question, conditions, models and verifier
- [`standard/benchmark_binding.py`](standard/benchmark_binding.py) — assesses and ranks bound records; [example comparison](examples/benchmark-comparison.json)
- [`standard/uribench_check.py`](standard/uribench_check.py) — dependency-free S1 conformance checker
- [`examples/uribench-policy.json`](examples/uribench-policy.json) — canonical passing policy declaration
- [`tests/test_uribench_check.py`](tests/test_uribench_check.py) — positive and negative conformance tests

## Conformance CLI

```sh
python3 standard/uribench_check.py examples/uribench-policy.json
python3 standard/benchmark_binding.py examples/benchmark-comparison.json
python3 -m pytest tests -q
```
