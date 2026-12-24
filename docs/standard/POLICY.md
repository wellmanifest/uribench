# Wellmanifest UriBench Standard Policy (`wellmanifest/uribench@0.2.0`)

The key words `MUST`, `MUST NOT`, `REQUIRED`, and `SHOULD` are normative.

## Rules

1. **`URIBENCH-QUAL-001` (Quality First, Cost Secondary)**:
   - Autonomous strategy ranking MUST prioritize: (a) behavioral correctness (`fixed`), (b) structural integrity (`complexity_smuggled=false`, `ruff_delta <= 0`), and (c) highest empirical quality score tier.
   - Monetary cost (`cost_usd`) MUST serve strictly as a secondary tie-breaker among quality-equivalent solutions.
   - Execution speed (`agent_s`) MUST NOT override quality (`speed-first` objectives are forbidden).

2. **`URIBENCH-ANOM-002` (9-Class Deterministic Anomaly Taxonomy & Fail-Closed Halt)**:
   - Strategy selection MUST classify failures deterministically using zero-LLM heuristics across the 9 anomaly classes (`complexity_hotspot`, `complexity_smuggling`, `scope_creep_drift`, `lint_or_style_regression`, `missing_test_or_unreproduced`, `behavioral_test_regression`, `contract_or_schema_drift`, `duplicate_or_coupling_bloat`, `environment_or_tool_unevaluable`).
   - `environment_or_tool_unevaluable` MUST fail closed (`fail_closed_halt: true`, `recommended_action: halt_and_remediate_env`).

3. **`URIBENCH-SSOT-003` (Immutable Evidence Archive & Authority Boundary)**:
   - Source-of-truth evidence MUST be preserved as immutable JSON records under repository `runs/`. SQLite indexes MUST remain atomically rebuildable with `PRAGMA integrity_check`.
   - All `uribench://` routes, HTTP responses, and exported SSOT snapshots MUST carry `observation_only_no_execution_grant` or `recommendation_only_not_execution_grant` and `grants_execution_authority: false`.
   - Service URLs, when configured, MUST bind strictly to loopback (`127.0.0.1` or `::1`).
   - Storage and lock paths MUST NOT target `/tmp`, `~/.local/state`, or `~/.local/share`.

4. **`URIBENCH-EXEC-004` (Autonomous Executor Integration Contract)**:
   - Autonomous executors (`koru`, `willman`, `uritask`) MAY query the UriBench HTTP/URI SSOT before dispatching a coding candidate and record verified outcomes back via `uribench.execution-record/v1`.
   - Executors MUST NOT treat UriBench recommendations as replacement for `governance-check.sh`, test suites, or independent Validator PR approval.

5. **`URIBENCH-CONT-005` (Isolated Continuous Execution)**:
   - Continuous benchmark cycles MUST execute each arm in an isolated detached worktree removed on completion, enforce host load guardrails (`hostguard`), and hold an exclusive non-blocking lock under `.subactor/recovery/`.

6. **`URIBENCH-BIND-006` (Benchmark Binding)**:
   - An execution record MAY be used as evidence for a hypothesis only with a `wellmanifest.uribench/benchmark-binding/v1` binding. A record without one stays readable and MUST be reported as `unbound`.
   - The binding pins the record digest, scope, source revision, URG gap and its revision digest (which states the hypothesis), cases, context, environment and harness. Any difference from the conditions that the caller expects makes the record `stale_or_foreign`.
   - The model that answered MUST be the model that was requested, and its installed digest MUST be known. A label returned by a runtime without proof of what answered MUST be recorded as `null`. Cold load and warm time MUST be recorded separately; an unknown time is `null`, not zero.
   - The verifier MUST differ from the producer and MUST be accepted by the caller. The checker compares names; it cannot prove that a verifier is genuine or independent in fact.
   - A missing metric is unknown and MUST NOT be treated as zero or as a pass.
   - Only runs with equal conditions MAY be compared. Eligible runs are ordered by quality, then cost. Text, audio and transcript cases are different cases and need different case digests.
   - An eligible result grants no authority.
