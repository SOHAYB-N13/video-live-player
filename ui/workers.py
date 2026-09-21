"""Background workers, so nothing blocking ever runs on the GUI thread.

The requirement that the interface must never freeze is not satisfiable by discipline alone:
probing a URL, importing a playlist and loading a subtitle file are all network or disk
operations that can take seconds, and a single call on the GUI thread freezes the window.

This module provides the two primitives the application needs:

* :class:`Worker` — a :class:`QRunnable` that runs a callable on Qt's global thread pool and
  reports its result through signals.  Results are delivered on the GUI thread because the
  signals belong to a :class:`QObject` that lives there, so the callbacks are safe to use
  directly from widget code.
* :class:`TaskRunner` — a thin façade that keeps references to running workers (a
  ``QRunnable`` that is garbage collected mid-flight crashes the pool) and offers a
  fire-and-forget API.

Qt's own thread pool is used rather than :mod:`threading` because it already handles sizing,
reuse and shutdown ordering, and because its signals marshal back to the GUI thread for free.
"""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

__all__ = ["Worker", "WorkerSignals", "TaskRunner"]

logger = logging.getLogger(__name__)


class WorkerSignals(QObject):
    """Signals emitted by a :class:`Worker`.

    Kept as a separate object because ``QRunnable`` is not a ``QObject`` and therefore cannot
    own signals itself.  All four signals are delivered on the thread that created the
    signals object — the GUI thread — which is what makes the callbacks safe.
    """

    #: Emitted with the callable's return value.
    finished = Signal(object)
    #: Emitted with ``(exception_type, exception, formatted_traceback)``.
    failed = Signal(object, object, str)
    #: Emitted with a 0-100 progress value, when the task reports progress.
    progress = Signal(int)
    #: Emitted with a human readable status line.
    status = Signal(str)


class Worker(QRunnable):
    """Runs one callable on the Qt thread pool.

    Parameters
    ----------
    function:
        The work to perform.  Called with ``*args`` and ``**kwargs``.
    name:
        Used in log messages so a failure can be traced to a feature.
    """

    def __init__(
        self,
        function: Callable[..., Any],
        *args: Any,
        name: str = "task",
        **kwargs: Any,
    ) -> None:
        super().__init__()
        self._function = function
        self._args = args
        self._kwargs = kwargs
        self._name = name
        self.signals = WorkerSignals()
        # The pool must not delete the runnable while a signal is still queued.
        self.setAutoDelete(True)
        self._cancelled = False

    @property
    def name(self) -> str:
        """The task's name, for logging."""
        return self._name

    def cancel(self) -> None:
        """Request cancellation.

        Cooperative: the task checks :attr:`is_cancelled` at safe points.  A task that has not
        opted in simply runs to completion, which is why nothing here relies on cancellation
        for correctness.
        """
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        """Whether cancellation has been requested."""
        return self._cancelled

    @Slot()
    def run(self) -> None:
        """Execute the callable and report the outcome.

        Every exception is caught and forwarded through :attr:`WorkerSignals.failed`.  An
        unhandled exception inside a ``QRunnable`` would terminate the process on some
        platforms, so catching broadly here is not laziness — it is the difference between a
        recoverable error and a crash.
        """
        if self._cancelled:
            return
        try:
            result = self._function(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001 - reported through the failed signal
            detail = "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )
            logger.error("background task %r failed: %s", self._name, exc)
            logger.debug("traceback for %r:\n%s", self._name, detail)
            try:
                self.signals.failed.emit(type(exc), exc, detail)
            except RuntimeError:
                # The receiver was destroyed while the task was running; nothing to report to.
                pass
            return

        if self._cancelled:
            return
        try:
            self.signals.finished.emit(result)
        except RuntimeError:
            pass


class TaskRunner:
    """Submits background work and keeps the workers alive until they finish.

    Parameters
    ----------
    max_threads:
        Upper bound on concurrent tasks.  Deliberately small: these are I/O bound operations
        and flooding the pool would only make the slowest one slower.
    """

    def __init__(self, *, max_threads: int = 4, parent: QObject | None = None) -> None:
        self._pool = QThreadPool(parent)
        self._pool.setMaxThreadCount(max(1, max_threads))
        self._active: list[Worker] = []
        self._cancelled = False

    @property
    def active_count(self) -> int:
        """How many tasks are currently tracked as running."""
        return len(self._active)

    def submit(
        self,
        function: Callable[..., Any],
        *args: Any,
        name: str = "task",
        on_result: Callable[[Any], None] | None = None,
        on_error: Callable[[BaseException], None] | None = None,
        on_finished: Callable[[], None] | None = None,
        **kwargs: Any,
    ) -> Worker:
        """Run *function* in the background.

        Parameters
        ----------
        on_result:
            Called on the GUI thread with the return value, when the task succeeds.
        on_error:
            Called on the GUI thread with the exception, when the task fails.  Without it the
            error is logged and swallowed, which is the right default for a non-critical task.
        on_finished:
            Called on the GUI thread in both cases, for cleaning up a busy indicator.
        """
        if self._cancelled:
            raise RuntimeError("this TaskRunner has been shut down")

        worker = Worker(function, *args, name=name, **kwargs)
        self._active.append(worker)

        if on_result is not None:
            worker.signals.finished.connect(on_result)
        if on_error is not None:
            worker.signals.failed.connect(
                lambda _type, exc, _detail: on_error(exc)
            )
        else:
            worker.signals.failed.connect(
                lambda _type, exc, detail: logger.error(
                    "unhandled background failure in %r: %s", name, exc
                )
            )

        def _cleanup(*_args: object) -> None:
            try:
                self._active.remove(worker)
            except ValueError:
                pass
            if on_finished is not None:
                on_finished()

        worker.signals.finished.connect(_cleanup)
        worker.signals.failed.connect(lambda *_: _cleanup())

        self._pool.start(worker)
        return worker

    def cancel_all(self) -> None:
        """Ask every tracked worker to stop, without waiting for them."""
        for worker in list(self._active):
            worker.cancel()
        self._pool.clear()

    def shutdown(self, timeout_ms: int = 3000) -> bool:
        """Stop accepting work and wait for the running tasks to finish.

        Called during application shutdown.  Returns whether everything finished in time; a
        ``False`` result means a task is still running and the process is about to exit with
        it, which is acceptable for I/O tasks but worth logging.
        """
        self._cancelled = True
        self.cancel_all()
        finished = self._pool.waitForDone(timeout_ms)
        if not finished:
            logger.warning("background tasks did not finish within %d ms", timeout_ms)
        self._active.clear()
        return finished
