# Changelog

## Unreleased

### Added

- Local Docker Compose setup with health checks and persistent model and result volumes.
- Automated tests, build checks, dependency audits and weekly Dependabot updates.
- A recorded captioning walkthrough, contribution guidance and private reporting instructions.

### Changed

- Restrict FFmpeg input to local media containers and bound decoded audio when duration metadata is missing.
- Omit original filenames from queue and acceptance logs.
- Update dependency security requirements.

## Earlier development

Before the first tagged release, CaptionForge introduced local Whisper transcription, browser editing, SRT and WebVTT downloads, persistent jobs, stable cue IDs and revision-aware saves. See the [commit history](https://github.com/sameerwork0207/CaptionForge/commits/main/) for details.
