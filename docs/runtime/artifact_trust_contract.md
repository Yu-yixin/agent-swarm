# Artifact Trust Contract

## Scope

This contract defines how Failure Recovery v1 classifies worker artifacts for replay.

Trust is evaluated from structured runtime state only. Logs and stdout are not part of the trust model.

## Artifact Registry

Every replay-visible artifact must have an entry in `artifact_lineage.yaml`.

Each artifact entry must contain:

```yaml
artifact_id:
producer_worker:
producer_commit:
upstream_dependencies:
trust_state:
creation_timestamp:
replay_compatible:
path:
source_run_id:
```

`artifact_id` format:

```text
<worker_id>:<artifact_name>
```

`upstream_dependencies` is a list of:

```yaml
- worker_id:
  artifact:
```

## Allowed Trust States

```text
TRUSTED
UNTRUSTED
INVALIDATED
```

State meanings:

| Trust state | Meaning |
| --- | --- |
| `TRUSTED` | Safe to reuse in replay |
| `UNTRUSTED` | Produced by a failed or invalid worker outcome; replay must reject it |
| `INVALIDATED` | Was previously trusted, but an upstream change or rerun removed replay eligibility |

## Trust Transitions

Allowed transitions:

```text
null -> TRUSTED
null -> UNTRUSTED
TRUSTED -> INVALIDATED
UNTRUSTED -> INVALIDATED
```

Forbidden transitions:

```text
UNTRUSTED -> TRUSTED in the same run
INVALIDATED -> TRUSTED in the same run
```

## Trust Assignment Rules

An artifact is `TRUSTED` only if all are true:

```text
- producer worker finished in `SUCCESS_TRUSTED`
- artifact file was collected into the artifact bus successfully
- every declared upstream dependency resolved to a trusted artifact
- `replay_compatible=true`
```

An artifact is `UNTRUSTED` if any are true:

```text
- producer worker finished in `FAILED_UNTRUSTED`
- artifact collection failed
- artifact validation failed
- declared upstream artifacts were not trusted
```

An artifact is `INVALIDATED` if:

```text
- the source run artifact was trusted
- replay planning determined that the producer or any upstream dependency must rerun
```

## Replay Consumption Rules

Replay may only consume artifacts whose lineage entry satisfies:

```text
trust_state == TRUSTED
replay_compatible == true
```

Replay must reject:

```text
- missing lineage entries
- untrusted artifacts
- invalidated artifacts
- artifacts whose producer worker is not `SUCCESS_TRUSTED`
```
