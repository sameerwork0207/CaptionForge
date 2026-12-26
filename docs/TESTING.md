# CaptionForge — Testing

Historical verification results and the defect log are in [VERIFICATION_RESULTS.md](VERIFICATION_RESULTS.md). The
plan and acceptance criteria are in [VERIFICATION_PLAN.md](VERIFICATION_PLAN.md).

## Running

Follow the [native setup](../README.md#native-installation), including `npm ci`, before browser tests.
The commands below use PowerShell. Use the activation command for your shell on macOS and Linux.
Run `python -m pytest --collect-only -q` in `backend` for the current inventory.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-e2e.txt  # includes dev dependencies and Playwright

pytest -m "not model and not e2e"           # unit, property, contract, mocked-model API
pytest -m "model and not e2e"   # real faster-whisper pipeline
pytest -m e2e                   # real uvicorn + production Next.js + Chrome
pytest                          # everything

# optional: genuine human-speech browser workflows (A2/B2) need LibriSpeech files + manifest.json
$env:LIBRISPEECH_DIR = "C:\path\to\librispeech_sample"; pytest tests/test_e2e_scenarios.py

# real-model accuracy evaluation (WER/CER, noise, speed, RTF, peak memory)
python -m eval.evaluate --model base --librispeech $env:LIBRISPEECH_DIR --long

cd ..\frontend
npm ci; npm test; npm run typecheck; npm run lint; npm run build; npm audit
```

Set `E2E_SCREENSHOT_DIR=<dir>` to keep browser screenshots. The browser tests need Chrome or Edge, which
Playwright drives through its `chrome`/`msedge` channel, so no browser download is needed.

## Hosted beta

Run `python -m pytest tests/test_beta.py` from the backend virtual environment for invite, cookie,
rate, quota, resource, isolation and cleanup checks. The real hosted browser test needs OpenSSL,
Playwright and a static beta build. In Bash, from the repository root with both dependency sets installed, run

```sh
(cd frontend && NEXT_PUBLIC_CAPTIONFORGE_MODE=beta npm run build)
cd backend
CF_TEST_WEB="$PWD/../frontend/out" python -m pytest tests/test_beta_browser.py
```

The test uses a temporary TLS certificate and ephemeral loopback port. The manual model workflow
also exercises the private Compose stack with a real model and an ephemeral invitation.
The public beta site is never required for these tests.

## Inventory: what is real and what is mocked

| File | Cases | Kind | Speech model | Notes |
|---|---|---|---|---|
| test_captions.py | 23 | unit | – | segmentation rules, edit validation |
| test_segmentation_properties.py | 304 | property (seeded random) | – | 300 random streams incl. NaN/negative/backwards timings; 5 invariants |
| test_subtitles.py | 15 | unit | – | timestamps, escaping, in-repo strict parser |
| test_exports_independent.py | 66 | unit | – | **third-party `srt` and `webvtt-py` parsers** |
| test_media.py | 30 | unit | – | **real FFmpeg/ffprobe**; missing FFmpeg / timeout / exit codes simulated |
| test_config_utils.py | 23 | unit | real `ModelManager` error path | config validation, filename sanitising |
| test_jobs.py | 10 | unit | stub pipeline | queue, FIFO, cancel, retention, recovery |
| test_api.py | 38 | integration | **MOCKED** (`FakeWhisper`) | real HTTP stack, FFmpeg, segmentation, export, jobs |
| test_components_extra.py | 55 | integration | **MOCKED** where a model is needed | 12 formats/rates, size and duration boundaries, malformed requests, hostile filenames, odd model output, concurrent edits, corrupt records, graceful shutdown, CORS |
| test_frontend_contract.py | 7 | contract | – | `frontend/lib/api.ts` interfaces vs backend OpenAPI and live responses |
| test_golden_exports.py | 10 | regression | mocked | byte-for-byte subtitle exports |
| test_phase0_compat.py | 26 | regression | mocked | cue IDs, revisions and saved jobs |
| test_model_pipeline.py | 12 | integration | **REAL** | accuracy on fixtures, silence, long clip, cancel, CUDA retry |
| test_e2e_server.py | 1 | E2E | **REAL** | real uvicorn over TCP, including restart |
| test_e2e_browser.py | 1 | E2E | **REAL** | original browser journey |
| test_e2e_scenarios.py | 29 | E2E | **REAL** | scenarios A–L, network/console assertions, a11y, mobile, resilience |
| frontend `lib/captions.test.ts` | 8 | unit | – | time parse/format, validation, VTT, duration and filename helpers |

`FakeWhisper` (in `tests/conftest.py`) replaces only `WhisperModel.transcribe`. Everything around it runs for
real.

## Fixtures

- `tests/fixtures/speech_en.wav`: 12.2 s of synthetic English speech (Windows SAPI) with a known script.
- Everything else is generated with FFmpeg at test time:
  - formats: mp3, m4a, aac, flac, ogg, opus, mp4, webm, mkv and mov;
  - sample rates and channels: 8 kHz, 48 kHz stereo;
  - video variants: video without audio, video with a silent audio track;
  - edge cases: silence, a pure tone, a 0.3 s clip, 44 s and 2 min clips, exact-size and exact-duration
    boundary files, an empty file, random bytes, a text file named `.wav`, a truncated mp4, and a WAV with an
    unknown codec tag.
- Human speech (optional, not committed): LibriSpeech dev-clean sample (CC BY 4.0), as described in
  VERIFICATION_RESULTS §7.

## Real-model acceptance criteria

- WER ≤ 20 % on the synthetic fixture.
- WER ≤ 15 % for the human-speech browser workflows.
- Language detected as `en`.
- Cues are valid, ordered and non-overlapping, and lie inside the media duration.
- No cue inside long silences.
- Silence and a pure tone produce zero cues.
- Very short clips complete without error.
