"""The simulation service's shared workers."""

import os
import signal
import sys
from collections.abc import Iterator
from concurrent.futures import Executor, ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass(frozen=True)
class Workers:
    executor: Executor
    size: int


@contextmanager
def pool() -> Iterator[Workers | None]:
    size = os.process_cpu_count() or 1
    if size == 1:
        yield None
        return
    # Check after importing the model. A native extension can turn the lock
    # back on even in a free-threaded build.
    executor: Executor
    if sys._is_gil_enabled():
        # The service handles Ctrl-C and closes the pool itself.
        executor = ProcessPoolExecutor(max_workers=size, initializer=_ignore_interrupt)
    else:
        executor = ThreadPoolExecutor(max_workers=size)
    with executor:
        yield Workers(executor, size)


def _ignore_interrupt() -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
