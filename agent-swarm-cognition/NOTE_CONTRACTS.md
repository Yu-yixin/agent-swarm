# Note Contracts

## Required Fields

- `node_kind`
- `status`
- `canonical_sources`
- `runtime_role`
- `reads`
- `writes`
- `depends_on`
- `invariants`
- `impact_if_changed`
- `unknowns`

## Status Values

- `current`
  - current release truth
- `historical`
  - still useful for reference, but not current truth
- `foundation`
  - still present in code, but not the current release path
- `superseded`
  - explicitly downgraded by reconciliation

## Rules

- One note must have one primary subject.
- Every factual claim must point back to canonical runtime repo sources.
- `unknowns` records only unverified questions.
- `unknowns` must not become brainstorming.
- Notes must stay concise and structural.

## Forbidden Patterns

- long log copy
- benchmark dump
- duplicated release summary
- semantic memory language
- AI philosophy
- unsupported claims
