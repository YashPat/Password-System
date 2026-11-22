"""
Run the recovery computation in a separate process.

The recovery loop keeps Python busy, so running it in a thread of the UI's own
process leaves the UI only brief turns and makes it lag by seconds. A child
process has its own interpreter, so the UI stays responsive and stopping is
instant (the process is terminated).

This uses subprocess rather than multiprocessing: multiprocessing needs a
real sys.stderr, which Textual replaces while the app runs. The recovery keys go
to the child over stdin, never on its command line, so they can't be seen in
`ps`.
"""
import json
import os
import selectors
import subprocess
import sys
from typing import Callable, Dict

from password_recovery import (
    ComputationCancelled,
    ProgressCallback,
    compute_from_keys,
)

# How often the parent checks for output and for a stop request
_POLL_SECONDS = 0.1


def compute_password(
    keys: Dict,
    on_progress: ProgressCallback,
    should_stop: Callable[[], bool],
) -> str:
    """
    Compute the password for the recovery keys in a child process. Blocks.

    Args:
        keys: Parsed recovery keys (any supported version)
        on_progress: Called with (done, total, elapsed_seconds) in this process
        should_stop: Polled regularly; returning True stops the computation

    Returns:
        The password, identical to compute_from_keys(keys)

    Raises:
        ComputationCancelled: If should_stop returned True
        RuntimeError: If the child process ended without a result
    """
    process = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        cwd=os.path.dirname(os.path.abspath(__file__)),
    )
    try:
        process.stdin.write(json.dumps(keys))
        process.stdin.close()

        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            if should_stop():
                raise ComputationCancelled()
            if not selector.select(_POLL_SECONDS):
                continue
            line = process.stdout.readline()
            if not line:
                raise RuntimeError("recovery process ended without a result")
            message = json.loads(line)
            if message["type"] == "progress":
                on_progress(message["done"], message["total"], message["elapsed"])
            else:
                return message["password"]
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=5)
        process.stdout.close()


def _child_main() -> None:
    """Child side: read keys from stdin, compute, report progress as JSON lines."""
    keys = json.loads(sys.stdin.read())

    def send(message: dict) -> None:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    def report(done: int, total: int, elapsed: float) -> None:
        send({"type": "progress", "done": done, "total": total, "elapsed": elapsed})

    send({"type": "done", "password": compute_from_keys(keys, on_progress=report)})


if __name__ == "__main__":
    _child_main()
