"""Run from backend with python -m eval.beta_benchmark PATH_TO_FLAC_DIRECTORY."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.config import load_settings
from app.pipeline import run_pipeline
from app.services.audio import probe_media
from app.services.transcription import ModelManager
from eval.evaluate import peak_memory_mb


def measure(source):
    cfg = load_settings({"CAPTIONFORGE_MODE": "beta", "BETA_ORIGIN": "https://localhost",
                         "BETA_DB": str(source.parent / "unused.sqlite")})
    manager = ModelManager("base", "cpu", "int8")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / source.name
        shutil.copyfile(source, path)
        start = time.monotonic()
        result = run_pipeline(str(path), tmp, cfg, manager)
        print(json.dumps(dict(seconds=result.duration, processing=round(time.monotonic()-start, 2),
                              peak_mib=round(peak_memory_mb() or 0, 1), cues=len(result.captions))))


def main(directory):
    files = sorted(directory.glob("*.flac"))
    if not files:
        raise SystemExit("Provide a directory containing speech FLAC files")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        listing = root / "list.txt"
        listing.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in files))
        for duration in (30, 90, 299):
            path = root / f"speech-{duration}.m4a"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0",
                            "-i", str(listing), "-t", str(duration), "-c:a", "aac",
                            "-b:a", "96k", str(path)], check=True)
            assert probe_media(str(path)).duration >= duration - 1
            start = time.monotonic()
            subprocess.run([sys.executable, "-m", "eval.beta_benchmark", "--measure", str(path)],
                           env={**os.environ, "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "1"},
                           check=True)
            print(f"Wall time including process startup {time.monotonic()-start:.2f}s", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--measure":
        measure(Path(sys.argv[2]))
    else:
        main(Path(sys.argv[1]))
