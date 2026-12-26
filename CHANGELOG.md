# Changelog

## Unreleased

- Add an optional invite-only beta with expiring sessions, revocation, per-tester job ownership, quotas and feedback.
- Bound hosted uploads, CPU inference and retention. Keep hosted jobs separate from local storage.
- Add an HTTPS Compose deployment, a CPU benchmark and hosted security and browser tests.

## 1.0.0 (2026-12-26)

This is the first tagged distribution of CaptionForge. The OpenAPI metadata and private frontend package retain their pre-existing component version 1.1.0.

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
