# Current Runtime Baseline

Primary subject: the current released runtime baseline for `agent-swarm`.

- `node_kind`: `baseline`
- `status`: `current`

## Canonical Sources

- [README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)
- [reports/runtime/parallel_execution_v1_release_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md)
- [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## Runtime Role

This note identifies which runtime release is current truth and which release documents are historical, superseded, or foundation-only references.

## Reads

- release status declared in [README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)
- canonical closeout in [reports/runtime/parallel_execution_v1_release_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md)
- release index in [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- reconciliation state in [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## Writes

- none in the runtime repository

## Depends On

- canonical release closeout remaining unique
- reconciliation documents correctly downgrading older closeouts
- repository README continuing to point at the same canonical release sources

## Invariants

- there must be one current released runtime baseline
- canonical release truth must not be inferred from superseded closeouts
- reconciliation state overrides contradictory historical closeout status

## Impact If Changed

- baseline changes require review of ontology status labels
- baseline changes require review of current flow and entity notes that reference release truth
- reconciliation changes may downgrade or promote source status without changing runtime code

## Unknowns

- Whether a future runtime release will preserve the same canonical source pattern of `README + release closeout + release index + reconciliation`.
