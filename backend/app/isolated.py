"""Run hosted inference in a disposable process with a wall-clock deadline."""
import logging
import multiprocessing
import os
import signal
import time

from app.errors import CaptionForgeError, JobCancelledError
from app.pipeline import run_pipeline
from app.services.transcription import ModelManager


def _worker(pipe, source, directory, settings, language):
    if os.name == "posix":
        os.setsid()
    # Native libraries may include media metadata in diagnostics.
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), 2)
    try:
        manager = ModelManager(settings.whisper_model, settings.whisper_device,
                               settings.whisper_compute_type, download_root=str(settings.model_dir) if settings.model_dir else None)
        result = run_pipeline(source, directory, settings, manager, language=language,
                              on_stage=lambda value: pipe.send(("stage", value)),
                              on_progress=lambda value: pipe.send(("progress", value)))
        pipe.send(("result", result))
    except CaptionForgeError as exc:
        pipe.send(("error", (exc.code, exc.message)))
    finally:
        pipe.close()


def isolated_pipeline(source, directory, settings, model_manager, *, language,
                      on_stage, on_progress, should_cancel):
    ctx = multiprocessing.get_context("spawn")
    reader, writer = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_worker, args=(writer, source, directory, settings, language))
    deadline = time.monotonic() + settings.processing_timeout
    proc.start()
    writer.close()
    try:
        while True:
            if should_cancel():
                raise JobCancelledError("Cancelled")
            if time.monotonic() >= deadline:
                raise CaptionForgeError("Processing timed out. Try a shorter recording.",
                                        code="processing_timeout")
            if not reader.poll(0.2):
                if proc.is_alive():
                    continue
                raise CaptionForgeError("The processing worker stopped.", code="worker_exit")
            try:
                event, value = reader.recv()
            except EOFError:
                raise CaptionForgeError("The processing worker stopped.", code="worker_exit")
            if event == "result":
                return value
            if event == "error":
                raise CaptionForgeError(value[1], code=value[0])
            if event == "stage":
                on_stage(value)
            else:
                on_progress(value)
    finally:
        reader.close()
        if os.name == "posix":
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass  # The process may still be starting, before setsid().
        if proc.is_alive():
            proc.kill()
        proc.join()
        proc.close()
