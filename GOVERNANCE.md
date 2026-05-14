# Engineering Governance

This document is the single source of truth for repository bootstrap and engineering start conditions in this project.

## Repository Bootstrap Contract

A directory without git governance is NOT considered an engineering project.

Before any implementation work begins, the agent must verify repository state.

Required command:

```bash
git rev-parse --is-inside-work-tree
```

If `git rev-parse --is-inside-work-tree` fails:

1. initialize git repository
2. add safe `.gitignore`
3. create baseline branch
4. create initial baseline commit
5. verify clean git status

Feature implementation is forbidden before bootstrap completes.

No git
=
No engineering governance

Engineering implementation officially begins ONLY after:

- git initialized
- baseline branch created
- baseline commit frozen
- clean status verified

## Required Bootstrap Sequence

### Step 1 - Verify Repository State

Required command:

```bash
git rev-parse --is-inside-work-tree
```

If the command fails:

```text
repository_initialized = false
```

### Step 2 - Initialize Repository

Required command:

```bash
git init
```

Validation:

```text
.git directory exists: yes
git rev-parse succeeds: yes
```

### Step 3 - Add Safe `.gitignore`

Minimum required ignores:

```text
.venv/
venv/
__pycache__/
.pytest_cache/
.ruff_cache/
.mypy_cache/
node_modules/
dist/
build/
tmp/
logs/
*.log
.env
.env.*
*.key
*.pem
.DS_Store
```

The governance layer explicitly forbids tracking:

- secrets
- credentials
- cache directories
- runtime garbage
- temporary outputs
- large generated artifacts

Validation:

```text
runtime/cache artifacts ignored: yes
secret files ignored: yes
```

### Step 4 - Create Baseline Branch

Required pattern:

```bash
git checkout -b feature/<project-name>-baseline
```

Examples:

```text
feature/swarm-orchestration-v1-baseline
feature/factor-engine-baseline
```

Validation:

```text
current branch != main/master: yes
baseline branch exists: yes
```

Hard fail conditions:

```text
feature work directly on main/master
missing baseline branch
```

### Step 5 - Create Initial Baseline Commit

Allowed staged content:

```text
source
tests
docs
deterministic config
governance files
```

Forbidden staged content:

```text
runtime outputs
logs
cache files
temporary artifacts
secrets
large generated data
```

Required commit message:

```text
feat(repo): initialize project baseline
```

Validation:

```text
baseline commit exists: yes
git log count >= 1: yes
```

### Step 6 - Verify Clean State

Required command:

```bash
git status --short --untracked-files=all
```

Must be empty.

Validation:

```text
git status clean: yes
```

Hard fail conditions:

```text
dirty tree after bootstrap
tracked secrets
tracked runtime garbage
unexpected untracked files
```

## Repository Bootstrap Principles

| Git Concept | Governance Meaning             |
| ----------- | ------------------------------ |
| branch      | worker identity                |
| commit      | deterministic state transition |
| worktree    | isolated execution environment |
| diff        | state delta                    |
| clean tree  | governance invariant           |
| freeze/tag  | replay checkpoint              |

## Enforcement

Bootstrap is mandatory before feature work.

- Feature work on `main` or `master` is forbidden.
- Baseline branch creation is mandatory before implementation.
- Baseline commit creation is mandatory before implementation.
- A clean git status is mandatory before implementation.

If unrelated files appear in `git diff`, stop and report them before continuing.
