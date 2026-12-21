"""Build a second copy with undefined-behavior checks and libstdc++ assertions."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FLAGS = "-std=c++20 -O1 -g -Wall -Wextra -Werror -pedantic -D_GLIBCXX_ASSERTIONS -fsanitize=undefined,float-cast-overflow -fno-sanitize-recover=all"


def main():
    # Avoid replacing the optimized binaries in the caller's checkout.
    with tempfile.TemporaryDirectory(prefix="freeze-native-") as temp:
        folder = Path(temp)
        # Verifier and chart tests read the published aggregates. Never use
        # the caller's .so files, build directory or local input cache.
        for pattern in ("Makefile", "verify*.py", "*.html", "*.sha256"):
            for source in ROOT.glob(pattern):
                shutil.copyfile(source, folder / source.name)
        for source in ("src", "tests", "scripts", "results", "docs", "examples"):
            shutil.copytree(
                ROOT / source,
                folder / source,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        # A caller's checkout on PYTHONPATH could satisfy missing imports
        # in the staged copy or load a previously built native library.
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        subprocess.run(
            ["make", f"CXXFLAGS={FLAGS}", "test"],
            cwd=folder,
            env={
                **env,
                "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1",
                "OPENBLAS_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
            },
            check=True,
        )


if __name__ == "__main__":
    main()
