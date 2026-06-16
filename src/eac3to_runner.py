import re
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional


class JobController:
    """Controller returned from Eac3toRunner.run to allow cancellation."""

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._cancelled = False

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            if self.proc:
                try:
                    # Try graceful termination first
                    self.proc.terminate()
                    # Wait a short time for graceful shutdown
                    try:
                        self.proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        # Force kill if termination doesn't work
                        self.proc.kill()
                        self.proc.wait()
                except Exception:
                    try:
                        # Last resort force kill
                        self.proc.kill()
                        if hasattr(self.proc, 'wait'):
                            self.proc.wait()
                    except Exception:
                        pass

    @property
    def cancelled(self) -> bool:
        with self._lock:
            return self._cancelled


class Eac3toRunner:
    def __init__(self, eac3to_path: Optional[str] = None, mock: bool = False):
        self.eac3to_path = eac3to_path or "eac3to"
        self.mock = mock

    def run(self, cmd: str, on_stdout: Callable[[str], None], on_stderr: Callable[[str], None], on_exit: Callable[[int], None], log_dir: Optional[str] = None, log_basename: Optional[str] = None, on_progress: Optional[Callable[[int], None]] = None) -> JobController:
        """Run a command and stream stdout/stderr to callbacks.

        Returns a JobController which can be used to cancel the running job.
        If log_dir is provided, stdout and stderr will also be written to a
        timestamped log file named {log_basename}_{timestamp}.log inside that dir.
        """

        lf = None
        if log_dir:
            try:
                p = Path(log_dir)
                p.mkdir(parents=True, exist_ok=True)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                name = (log_basename or "eac3to_log") + f"_{ts}.txt"
                log_file = p / name
                lf = open(log_file, "w", encoding="utf-8")
            except Exception:
                lf = None

        controller = JobController()

        # If the user supplied a custom eac3to path, ensure commands using the
        # literal "eac3to" are rewritten to call the configured executable.
        try:
            if self.eac3to_path and self.eac3to_path != "eac3to":
                # Replace a leading token "eac3to" (case-insensitive) with the
                # quoted full path so paths with spaces work correctly when
                # executed via shell=True. Only replace the first occurrence at
                # the start of the command to avoid changing other arguments.
                import re
                cmd = re.sub(r"^\s*eac3to\b", f'"{self.eac3to_path}"', cmd, flags=re.IGNORECASE)
        except Exception:
            # Don't let path-replacement break normal operation; fall back to
            # whatever command was provided.
            pass

        if self.mock:
            # emit canned output with progress and respect cancellation
            def _mock():
                # Determine what type of command this is and generate appropriate mock output
                print(f"DEBUG: Mock processing command: {cmd}")
                
                if '1)' in cmd or '2)' in cmd:
                    # Individual playlist analysis command
                    mock_lines = [
                        "eac3to 3.30\n",
                        "Running in fast mode\n",
                        "Keeping dialnorm\n",
                        "analyze: 100%\n",
                        "M2TS, 1 video track, 6 audio tracks, 5 subtitle tracks, 2:13:40\n",
                        "1: Chapters, 21 chapters\n",
                        "2: h264/AVC, 1080p24/1.001 (16:9)\n",
                        "3: TrueHD/AC3 (Atmos), English, 7.1 channels, 48kHz\n",
                        "4: E-AC3 EX, Spanish, 7.1 channels, 768kbps, 48kHz\n",
                        "5: E-AC3 EX, French, 7.1 channels, 768kbps, 48kHz\n",
                        "6: AC3, English, 2.0 channels, 192kbps, 48kHz\n",
                        "7: AC3, English, 2.0 channels, 192kbps, 48kHz\n",
                        "8: AC3, English, 2.0 channels, 192kbps, 48kHz\n",
                        "9: Subtitle (PGS), English\n",
                        "10: Subtitle (PGS), Spanish\n",
                        "11: Subtitle (PGS), French\n",
                        "12: Subtitle (PGS), Spanish\n",
                        "13: Subtitle (PGS), French\n",
                        "done\n"
                    ]
                elif 'sample-data' in cmd or 'BDMV' in cmd.upper():
                    # BDMV playlist listing command
                    print("DEBUG: Generating BDMV playlist listing mock output")
                    mock_lines = [
                        "eac3to 3.30\n",
                        "1) 00612.mpls, 00246.m2ts, 2:13:40\n",
                        "   - Chapters, 21 chapters\n",
                        "   - h264/AVC, 1080p24/1.001 (16:9)\n",
                        "   - TrueHD, English, multi-channel, 48kHz\n",
                        "   - E-AC3, Spanish, multi-channel, 48kHz\n",
                        "   - E-AC3, French, multi-channel, 48kHz\n",
                        "   - AC3, English, stereo, 48kHz\n",
                        "   - AC3, English, stereo, 48kHz\n",
                        "   - AC3, English, stereo, 48kHz\n",
                        "\n",
                        "2) 00800.mpls, 00246.m2ts, 2:13:40\n",
                        "   - Chapters, 21 chapters\n",
                        "   - h264/AVC, 1080p24/1.001 (16:9)\n",
                        "   - TrueHD, English, multi-channel, 48kHz\n",
                        "   - E-AC3, Spanish, multi-channel, 48kHz\n",
                        "   - E-AC3, French, multi-channel, 48kHz\n",
                        "   - AC3, English, stereo, 48kHz\n",
                        "   - AC3, English, stereo, 48kHz\n",
                        "   - AC3, English, stereo, 48kHz\n",
                        "\n",
                        "3) 01419.mpls, 0:56:20\n",
                        "[455+461+456+462+457+463+458+464+459+465+460+466+467].m2ts\n",
                        "   - Chapters, 7 chapters\n",
                        "   - h264/AVC, 1080p24/1.001 (16:9)\n",
                        "   - AC3, English, stereo, 48kHz\n"
                    ]
                else:
                    # Legacy mock output for other commands
                    mock_lines = [
                        "eac3to mock start\n",
                        "1) 00001.m2ts (BDMV/STREAMS/00001.m2ts)\n",
                        "    1) Video: AVC/H.264, 1920x1080\n",
                        "    2) Audio: TrueHD, English\n",
                        "    3) Subtitle: PGS, English\n",
                        "25%\n",
                        "50%\n",
                        "75%\n",
                        "done\n"
                    ]
                
                print(f"DEBUG: Mock will emit {len(mock_lines)} lines")
                
                for ln in mock_lines:
                    if controller.cancelled:
                        on_stdout("[mock] cancelled\n")
                        if lf:
                            lf.write("[mock] cancelled\n")
                        on_exit(1)
                        return
                    on_stdout(ln)
                    if lf:
                        lf.write(ln)
                    m = re.search(r"(\d{1,3})%", ln)
                    if m and on_progress:
                        try:
                            on_progress(int(m.group(1)))
                        except Exception:
                            pass
                            
                if lf:
                    lf.flush(); lf.close()
                on_exit(0)

            t = threading.Thread(target=_mock, daemon=True)
            t.start()
            return controller

        proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        controller.proc = proc

        def _read_stream(stream, cb, write_file=False):
            for line in stream:
                if controller.cancelled:
                    break
                cb(line)
                if write_file and lf:
                    try:
                        lf.write(line)
                    except Exception:
                        pass
                if on_progress:
                    m = re.search(r"(\d{1,3})%", line)
                    if m:
                        try:
                            on_progress(int(m.group(1)))
                        except Exception:
                            pass

        t1 = threading.Thread(target=_read_stream, args=(proc.stdout, on_stdout, True), daemon=True)
        t2 = threading.Thread(target=_read_stream, args=(proc.stderr, on_stderr, True), daemon=True)
        t1.start(); t2.start()

        def _wait():
            rc = proc.wait()
            if lf:
                try:
                    lf.flush(); lf.close()
                except Exception:
                    pass
            on_exit(rc)

        tw = threading.Thread(target=_wait, daemon=True)
        tw.start()

        return controller
