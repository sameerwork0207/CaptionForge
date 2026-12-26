# Security policy

Report a suspected vulnerability through [GitHub private vulnerability reporting](https://github.com/sameerwork0207/CaptionForge/security/advisories/new). Include the commit, operating system, affected component, impact and minimal steps with synthetic data. Keep details out of public issues and discussions. Do not attach private recordings, tokens or raw production logs.

The maintainer reviews reports against the default branch, coordinates fixes privately and publishes guidance when a fix is ready. No older release line currently receives backports.

## Deployment boundary

The default CaptionForge installation is a single-user local application. Its API has no authentication. Anyone with access can submit jobs and anyone who knows a job ID can retrieve, edit or delete it. CORS does not enforce access control. Keep both ports on loopback. Avoid untrusted media and keep FFmpeg and dependencies patched.

Results contain filenames and transcripts in plain text. URLs and logs can contain job IDs. Use dedicated upload and output directories, protect backups and remove jobs when finished. Cleanup is best effort. Multipart parsing can consume temporary disk space before the file limit is enforced. Set request and storage limits at a trusted gateway if deploying outside a workstation.

The [hosted beta](docs/HOSTED_BETA.md) uses a separate entrypoint, strict same-origin sessions, per-invite access checks and volatile job storage. Report access-control or data-retention issues privately. Treat invitations as credentials and revoke compromised ones immediately. Do not expose the backend directly.

Model downloads contact Hugging Face. Review model provenance and licensing before changing the configured model.
