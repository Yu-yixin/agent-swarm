from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shlex
import subprocess
from typing import Sequence


@dataclass(slots=True)
class CommandResult:
    command: str
    return_code: int
    stdout: str
    stderr: str


def shell_join(parts: Sequence[str | Path]) -> str:
    return shlex.join([str(part) for part in parts])


def run_command(parts: Sequence[str | Path], cwd: Path | None = None) -> CommandResult:
    completed = subprocess.run(
        [str(part) for part in parts],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return CommandResult(
        command=shell_join(parts),
        return_code=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def run_shell(command: str, cwd: Path | None = None) -> CommandResult:
    completed = subprocess.run(
        ["bash", "-lc", command],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return CommandResult(
        command=command,
        return_code=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )
