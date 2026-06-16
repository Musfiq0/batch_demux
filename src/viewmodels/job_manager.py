import threading
from typing import Callable, List, Optional
from src.eac3to_runner import Eac3toRunner


class JobManager:
    def __init__(self, eac3to_path: str = None, mock: bool = False):
        self.runner = Eac3toRunner(eac3to_path, mock=mock)

    def run_job(self, command: str, on_stdout: Callable[[str], None], on_stderr: Callable[[str], None], on_exit: Callable[[int], None], dry_run: bool = False, log_dir: Optional[str] = None, log_basename: Optional[str] = None, on_progress: Optional[Callable[[int], None]] = None):
        """Run a job and return a JobController.

        The underlying runner creates worker threads for IO and returns a
        controller immediately so the caller can cancel or monitor progress.
        """
        if dry_run:
            on_stdout(f"DRY-RUN: {command}\n")
            on_exit(0)
            return None

        # Call runner.run directly; it returns a JobController immediately.
        controller = self.runner.run(command, on_stdout, on_stderr, on_exit, log_dir=log_dir, log_basename=log_basename, on_progress=on_progress)
        return controller
