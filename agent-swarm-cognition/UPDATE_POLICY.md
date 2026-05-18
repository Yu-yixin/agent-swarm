# Update Policy

## Update Triggers

- `contract_boundary_change`
- `canonical_baseline_change`
- `reconciliation_state_change`

## Non-Triggers

- raw code diff only
- new file only

## Required Change Questions

- `changed_entity`
- `changed_flow`
- `changed_invariant`
- `changed_artifact_edges`

## Update Method

- Use invalidation-chain style.
- Update the smallest affected note set.
- Prefer changing canonical source pointers over copying new runtime prose.
- Preserve separation between runtime truth and cognition summary.

## Example Invalidation Chain

```text
worker validation
-> artifact trust
-> replay reuse
-> merge readiness
-> final gate
```
