# Contributing

## Scope

This repository is in a release-freeze posture for v1. Contributions should prioritize stability, reproducibility, and documentation accuracy.

## Before You Change Code

1. Read `GOVERNANCE.md`.
2. Keep the git tree clean.
3. Avoid feature expansion unless maintainers explicitly reopen scope.

## Contribution Priorities

- bug fixes
- validation hardening
- documentation corrections
- reproducibility improvements
- governance clarity

## Avoid During v1 Freeze

- major new features
- large refactors
- runtime architecture rewrites
- ontology expansion
- experimental merges

## Validation

Run the relevant subset of:

```bash
bash agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

If you change onboarding or CLI behavior, also run the quick-start commands from `QUICKSTART.md`.

## Pull Request Notes

Please include:

- what changed
- why it changed
- validation you ran
- any known limitations or follow-up work

