"""Keep CPU-only Transformers imports and device probes out of the ZeroGPU parent."""

import atexit
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Timer


class CPUWorker:
    """One persistent worker, called serially under Ranker's CPU lock."""

    def __init__(self, timeout=100):
        self.process = None
        self.timeout = timeout
        atexit.register(self.close)

    def close(self):
        p, self.process = self.process, None
        if p is not None:
            p.stdin.close()
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdout.close()

    def __call__(self, query, labels, device):
        if device != "cpu":
            raise ValueError("Only CPU inference is supported by this worker")
        if self.process is None or self.process.poll() is not None:
            self.close()
            self.process = subprocess.Popen(
                [sys.executable, "-u", "-m", "genie.cpu_search"],
                cwd=Path(__file__).resolve().parents[1],
                env={
                    **os.environ,
                    "CUDA_VISIBLE_DEVICES": "",
                    "OMP_NUM_THREADS": "2",
                    "TOKENIZERS_PARALLELISM": "false",
                },
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                encoding="utf8",
            )
        p = self.process
        # A stalled download must not hold the CPU lock forever.
        timer = Timer(self.timeout, p.kill)
        timer.daemon = True
        timer.start()
        try:
            p.stdin.write(json.dumps([query, labels]) + "\n")
            p.stdin.flush()
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("CPU worker exited")
            values = json.loads(line)
            if values is None:
                raise RuntimeError("CPU inference failed")
            return values
        except Exception:
            self.close()
            raise
        finally:
            timer.cancel()


def serve():
    # Reserve stdout for numeric scores. No input is interpreted as code.
    output = sys.stdout
    with redirect_stdout(sys.stderr):
        from .discovery import embed

        for line in sys.stdin:
            try:
                query, labels = json.loads(line)
                result = json.dumps(embed(query, labels, "cpu"), allow_nan=False)
            except Exception as exc:
                print("CPU inference unavailable", type(exc).__name__, file=sys.stderr)
                result = "null"
            print(result, file=output, flush=True)


if __name__ == "__main__":
    serve()
