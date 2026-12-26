# CaptionForge

[![CI](https://github.com/sameerwork0207/CaptionForge/actions/workflows/ci.yml/badge.svg)](https://github.com/sameerwork0207/CaptionForge/actions/workflows/ci.yml)
[![Dependency audits](https://github.com/sameerwork0207/CaptionForge/actions/workflows/audit.yml/badge.svg)](https://github.com/sameerwork0207/CaptionForge/actions/workflows/audit.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)
![Next.js 15](https://img.shields.io/badge/Next.js-15-black)
[![MIT license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Turn a recording into editable, timed subtitles on your own computer. CaptionForge uses
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) to recognize speech locally.
No account, API key or external transcription service is required.

- Upload audio or video, choose a language or use automatic detection, and track progress.
- Preview captions, jump to a cue, change its timing or text, and insert or remove cues.
- Save revisions, reopen a job from its URL and download SRT or WebVTT.

[Watch the 30-second walkthrough (MP4)](docs/media/demo.mp4) recorded with the included synthetic speech fixture.

| Select a recording | Review and edit |
| --- | --- |
| ![Upload form with file and language controls](docs/media/upload.png) | ![Four timed captions and the SRT and WebVTT export controls](docs/media/editor.png) |

## Invite-only hosted beta

The default installation below runs on your computer. For a small hosted trial, follow the
[deployment and privacy checklist](docs/HOSTED_BETA.md). The separate beta stack sends media to the
operator's server, requires an invitation and uses HTTPS. Its starting limits are 50 MiB, five
minutes and three accepted jobs per invitation per UTC day. Results expire within 24 hours
and disappear on restart. **Never expose the local API publicly.**

## Quick start with Docker Compose

Install Docker with Compose v2 and Linux containers. On Windows, macOS or Linux, run

```sh
git clone https://github.com/sameerwork0207/CaptionForge.git
cd CaptionForge
docker compose up --build --wait
```

Open [CaptionForge](http://localhost:3000) and try [speech_en.wav](backend/tests/fixtures/speech_en.wav).
The first job downloads the base model from Hugging Face. Once cached, transcription can run offline.
[API health](http://localhost:8000/api/health) reports FFmpeg availability and model state. A cold model loads on demand.

Both ports bind to loopback. Keep them private because the API has no authentication.
Use `docker compose logs` to diagnose startup and `docker compose down` to stop.
Named volumes retain models and results across container recreation. Delete sensitive jobs from the editor.
This Compose setup targets a browser on the same computer and CPU inference.

## Native installation

Use Python 3.11, Node.js 24 with npm, and FFmpeg with ffprobe on PATH. The frontend test runner uses
Node's TypeScript support. Clone the repository as above and skip the Compose command.

**Installing FFmpeg**
- **Windows:** `winget install Gyan.FFmpeg`, then open a new terminal so `PATH` is updated.
- **macOS:** `brew install ffmpeg`
- **Debian/Ubuntu:** `sudo apt install ffmpeg`

FFmpeg must be on `PATH`. `GET /api/health` reports `"ffmpeg": true|false`. If it is missing, uploads are
rejected with HTTP 503 (`ffmpeg_unavailable`) and the UI shows a banner.

### API

In one terminal, from the repository root, create a virtual environment with `cd backend` and
`python -m venv .venv` (use `python3.11` or `py -3.11` as needed).
Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash or Zsh.

```sh
python -m pip install --upgrade pip setuptools
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use one worker. Visit the [interactive API documentation](http://localhost:8000/docs).
The default cache is under `~/.cache/huggingface`. Set `WHISPER_MODEL_DIR` to choose another location.

### Web interface

In a second terminal from the repository root, run

```sh
cd frontend
npm ci
npm run build
npm start -- -H 127.0.0.1
```

For development, use `npm run dev -- -H 127.0.0.1` after installing dependencies.
`NEXT_PUBLIC_API_BASE_URL` is baked in at build time, so rebuild after changing it. The frontend's origin must
be listed in the backend's `CORS_ORIGINS` (the default allows `http://localhost:3000`).

## Using it

1. Open http://localhost:3000 and drop or select a file. Optionally choose the spoken language; the default is
   automatic detection.
2. The file is validated twice. The browser checks the extension and size. The server then checks the real
   content with ffprobe, the presence of an audio track, and the duration.
3. Watch the progress: queued → extracting audio → recognising speech (percentage of audio processed) → building
   captions.
4. Review the captions next to a preview of your media with the captions overlaid. You can edit text and times,
   insert or delete captions, and jump playback to any caption. Click **Save changes**.
5. Download **.srt** or **.vtt**. Unsaved edits are saved first.
6. Optionally delete the job from the server with **Delete from server**. Otherwise it is removed automatically
   after `JOB_RETENTION_HOURS`.

Reloading the page keeps your job, because the job id is in the URL. The media preview is only available in the
tab that uploaded the file, because the server deletes uploads after processing.

## Configuration

All settings are environment variables. They can also go in `backend/.env`. See
[`backend/.env.example`](backend/.env.example) for the full list.

| Variable | Default | Meaning |
|---|---|---|
| `WHISPER_MODEL` | `base` | `tiny` (fastest, least accurate), `base`, `small`, `medium`, `large-v3` (slowest, most accurate), or a local path |
| `WHISPER_DEVICE` | `cpu` | `cpu`, `cuda`, or `auto` (try CUDA, fall back to CPU) |
| `WHISPER_COMPUTE_TYPE` | `int8` on CPU | e.g. `float16` on GPU |
| `MAX_UPLOAD_MB` | 500 | upload size limit |
| `MAX_DURATION_SECONDS` | 10800 | media length limit (3 h) |
| `JOB_RETENTION_HOURS` | 24 | finished results are deleted after this; `0` keeps them forever |
| `MAX_QUEUED_JOBS` | 20 | pending + processing jobs accepted at once |
| `CAPTION_*` | 42 chars, 2 lines, 17 cps, 1–7 s, 0.6 s pause | segmentation rules |
| `CORS_ORIGINS` | localhost:3000 | allowed frontend origins |

**Choosing a model:** larger models are more accurate but slower and need more RAM. On the development
machine (i7-13700HX, CPU, `base`, int8), a 12 s clip took 1.3 s and a 2-minute clip took 29 s. Those clips were
synthetic speech; other hardware and real recordings will differ.

**GPU:** `WHISPER_DEVICE=cuda` requires the NVIDIA CUDA 12 runtime libraries (cuBLAS, cuDNN 9) that CTranslate2
uses. If they are missing, jobs fail with a clear `model_unavailable` message. `auto` silently uses the CPU
instead. GPU inference was **not** verified, because those libraries are absent on the development machine.

## Supported input

- **Extensions:** `.wav .mp3 .m4a .aac .flac .ogg .opus` (audio) and `.mp4 .mov .mkv .webm` (video).
- The extension is only a first filter. The file must actually be decodable media with at least one audio
  stream. Only the **first** audio stream is transcribed.
- **Rejected with clear errors:** empty files (`empty_file`), non-media or corrupt files (`corrupt_media`),
  video without audio (`no_audio_stream`), audio in a codec FFmpeg cannot decode (`unsupported_codec`), oversize files (`file_too_large`, 413), media that is too long
  (`media_too_long`), and unsupported extensions (`unsupported_format`, 415).
- A successful job can return zero captions if no speech is detected.

## API

| Method & path | Purpose | Notes |
|---|---|---|
| `GET /api/health` | liveness, FFmpeg + model state | |
| `GET /api/config` | formats, limits, languages | used by the UI |
| `POST /api/transcribe` | multipart `file` (+ optional `language`) | **202** `{job_id, status}`; 413/415/422/503 on errors |
| `GET /api/status/{id}` | `status`, `stage`, `progress` 0–1, `queue_position`, `error` | poll about every 1 s |
| `GET /api/result/{id}` | status + `segments`, `transcript`, `srt_content`, `language`, `duration` | result fields are null until `done` |
| `PUT /api/result/{id}/segments` | save cues with optional `id` and request-level `base_revision` | 409 before completion or on stale revision, 422 for invalid timing |
| `GET /api/download/{id}?format=srt\|vtt` | subtitle file as an attachment | 409 before done |
| `DELETE /api/jobs/{id}` | delete a job, or cancel it if processing | 204 |

Job status values: `pending` → `processing` → `done` | `error`. Application error responses have the shape
`{"detail": "<human message>", "code": "<machine code>"}`. Failed jobs carry `error: {code, message}`.

## Storage and cleanup

- Uploads go to `backend/uploads/<job_id>/` and are **deleted as soon as the job finishes, fails or is
  cancelled**.
- Results go to `backend/outputs/<job_id>/` (`job.json`, `captions.srt`, `captions.vtt`). They are kept for
  `JOB_RETENTION_HOURS` after finishing, are swept at startup and periodically, and can be deleted at any time
  through `DELETE /api/jobs/{id}`.
- Finished jobs survive a server restart. Jobs that were queued or processing during a restart are marked
  `error` / `interrupted` and must be uploaded again.

## Architecture

The Next.js and React interface sends media to FastAPI. A single worker uses FFmpeg to extract mono
audio, runs Whisper locally and groups word timestamps into cues. The editor saves changes to disk.
See the [architecture guide](docs/ARCHITECTURE.md) for job recovery and component boundaries.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and checks, [testing](docs/TESTING.md) for real-model
and browser scenarios, and the [changelog](CHANGELOG.md) for changes.
Follow the [code of conduct](CODE_OF_CONDUCT.md) and [report security issues privately](SECURITY.md).

## Troubleshooting

| Symptom | Fix |
|---|---|
| UI banner "Cannot reach the CaptionForge server" | Start the backend; check `NEXT_PUBLIC_API_BASE_URL` and rebuild the frontend. |
| Browser console shows a CORS error | Add the frontend URL to `CORS_ORIGINS` and restart the backend. |
| `ffmpeg_unavailable` / health shows `ffmpeg: false` | Install FFmpeg and open a new terminal so `PATH` is updated. |
| Job error `model_unavailable` | The first run needs internet access to download the model; check `WHISPER_MODEL`; on GPU use `WHISPER_DEVICE=cpu` or `auto`. |
| `DLL load failed ... Application Control policy has blocked this file` (Windows) | Windows Smart App Control blocked a newly downloaded native wheel. `requirements.txt` pins `av==12.3.0` for this reason; allow the file or use a version your policy accepts. |
| Progress stays at 0 % for a while | Recognition reports progress per decoded segment (about every 30 s of audio); the first job also loads the model. |
| Captions are wrong | Use a larger `WHISPER_MODEL` and/or set the language explicitly, then fix the remaining errors in the editor. |

## Known limitations

The complete list is in [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md). The most important points:

- Transcription quality depends on the model and the audio. With `base`: 0 % WER on a synthetic English speech
  fixture, and 9.0 % WER / 4.3 % CER on a human read-English sample (one speaker, clean audio; see
  [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)). WER rises sharply with background noise. Accents,
  spontaneous/conversational speech, multiple speakers, music and non-English languages have **not** been
  measured against reference transcripts.
- Word timestamps are Whisper estimates, not forced alignment; expect occasional offsets of a few hundred
  milliseconds.
- There is no speaker diarization; captions do not mark speaker changes.
- Jobs run one at a time in a single server process. There is no horizontal scaling and no resume after a
  restart.
- There is no authentication. Anyone who can reach the API can upload files and read, edit or delete any job
  whose id they know. Run it locally or behind your own auth.
- Cancellation takes effect at the next decoded segment, not instantly; FFmpeg extraction itself cannot be
  interrupted.


## License

CaptionForge is available under the [MIT License](LICENSE). Dependencies, downloaded model weights
and [FFmpeg builds](https://ffmpeg.org/legal.html) retain their own terms. Review those terms before
redistributing a bundled installation or container image.
