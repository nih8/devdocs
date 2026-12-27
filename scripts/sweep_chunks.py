"""Parameter sweep over chunk sizes and overlap for Milestone 3."""

from __future__ import annotations

import itertools
import subprocess
import sys

CHUNK_SIZES = [250, 400, 600]
OVERLAPS = [0.10, 0.15]
MODE = "hybrid_rerank"


def run_cmd(cmd: list[str]) -> None:
    print(f"\n>>> Running: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main() -> None:
    for size, overlap in itertools.product(CHUNK_SIZES, OVERLAPS):
        print(f"\n=== Sweep: chunk_size={size}, overlap={overlap} ===")
        # Override via env vars if your ingest.py reads CHUNK_SIZE / CHUNK_OVERLAP
        run_cmd(
            [
                sys.executable,
                "-m",
                "evals.run_evals",
                "--mode",
                MODE,
            ]
        )


if __name__ == "__main__":
    main()