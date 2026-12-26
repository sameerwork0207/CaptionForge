# Invite-only CaptionForge beta

Use this deployment for a supervised trial with 5–10 people. The regular Compose file and native setup remain single-user local tools with no authentication. **Never publish their ports.** The beta has its own Compose project, database and scratch directories. Do not combine the two Compose files.

## Deployment choice and budget

Provider pages checked on 26 December 2026. Prices exclude tax, domain registration, optional backups and regional or commitment differences. Check the renewal quote before ordering.

| Linux VM | Advertised monthly price | CPU, RAM and storage | Usage constraints |
| --- | --- | --- | --- |
| [OVHcloud US VPS-1](https://us.ovhcloud.com/vps/cheap-vps/) | From US$4.54 | 2 vCores, 4 GB, 40 GB NVMe | 500 Mbps, unlimited traffic in the US. The Asia-Pacific VPS-1 allowance is 1 TB/month, then 10 Mbps. Weekly backup included. |
| [OVHcloud US VPS-2](https://us.ovhcloud.com/vps/cheap-vps/) | From US$8.50 | 4 vCores, 8 GB, 75 GB NVMe | 1 Gbps, same regional traffic caveat. More room for image builds. |
| [AWS Lightsail Linux with IPv4](https://aws.amazon.com/lightsail/pricing/) | US$24 | 2 vCPUs, 4 GB, 80 GB SSD | 4 TB stated transfer allowance with regional differences, burstable CPU and metered overages. |

Start with VPS-1 if the test group accepts its region and backup policy. This is the lowest advertised option in this comparison. Budget US$5–10/month plus a domain. These are self-managed VMs with no per-request function timer. Caddy limits header reads to 10 seconds, body reads to 120 seconds and upstream response headers to 210 seconds. The API returns a job ID before inference, and clients poll for progress. Avoid a CDN or load balancer with smaller request limits. A 50 MiB upload needs roughly 3.5 Mbps of sustained upstream bandwidth. At ten fully active testers the cap is 30 jobs, 150 minutes of input and about 1.46 GiB of uploads per UTC day. No hosted performance or availability guarantee is implied.

### Measured CPU baseline

Windows, Intel Core i7-13700HX, Python 3.11, cached faster-whisper base, CPU int8, beam 5, OMP_NUM_THREADS=2. Each measurement used a fresh process and a different length of concatenated human read-English speech from [LibriSpeech dev-clean via Hugging Face](https://huggingface.co/datasets/hf-internal-testing/librispeech_asr_dummy), encoded as 96 kbps AAC. One run per duration. The source audio is external to the repository.

| Media | Pipeline | Including Python startup | Peak worker working set | Cues |
| --- | --- | --- | --- | --- |
| 30 s | 10.53 s | 10.89 s | 331 MiB | 8 |
| 90 s | 14.00 s | 14.34 s | 334 MiB | 21 |
| 299 s | 52.33 s | 52.70 s | 498 MiB | 81 |

Run `python -m eval.beta_benchmark /path/to/flac-directory` from the activated backend environment with at least five minutes of FLAC speech. The measurement excludes model download, browser upload, queue time, FFmpeg child memory and the web/API services. A laptop thread setting does not reproduce a shared VPS. Benchmark the chosen host before inviting testers. Build images sequentially if memory is tight. Do not increase worker count.

## Private rehearsal

Use a Linux x86-64 machine with Docker Engine, Compose v2, Git, curl and at least 4 GB RAM. Commands use Bash. Start on loopback and keep the firewall closed.

```sh
git clone --branch beta/invite-only-hosting https://github.com/sameerwork0207/CaptionForge.git
cd CaptionForge
umask 077
cp .beta.env.example .beta.env
beta() { docker compose --env-file .beta.env -f compose.beta.yaml "$@"; }
beta config --quiet
beta --profile setup run --rm --build prepare
beta build backend
beta build web
beta up -d --wait
beta ps
beta exec -T web cat /data/caddy/pki/authorities/local/root.crt > beta-local.crt
curl --cacert beta-local.crt https://localhost/api/health
curl --cacert beta-local.crt -s -o /dev/null -w '%{http_code}\n' https://localhost/api/config
```

Expect healthy services, FFmpeg available and HTTP 401 from the last command. Caddy creates a local CA for localhost. For manual browser testing trust only its public root in an isolated test profile. Keep the CA private key inside the protected volume. Model preparation alone has outbound access to download weights. The runtime backend has an internal network, offline model loading, no host port and a read-only root filesystem.

### Operator commands

Run these from the same shell. Invitations are reusable bearer credentials until expiry or revocation. Use one per tester. Generate them in a private interactive terminal, never in CI logs, recorded terminals or a URL. Send the invite privately and keep the separate revoke ID in a password manager. There is no recovery of an existing plaintext code.

```sh
beta exec backend python -m app.beta issue --hours 168
beta exec backend python -m app.beta stats
beta exec backend python -m app.beta feedback
beta exec backend python -m app.beta revoke REPLACE_WITH_REVOKE_ID
```

Check revocation by refreshing an existing session. A new login rotates the previous session for that invite. Cookies are Secure, HttpOnly, SameSite=Strict and host-only. Sessions last at most eight hours and end with the invite. Every protected request checks SQLite. A revoked tester loses access on the next request. Previously downloaded files and already running work cannot be recalled. Keep the operator terminal private when reading feedback.

### Limits and storage

- Defaults in [the template](../.beta.env.example) allow 50 MiB, 300 seconds, three accepted jobs per invitation per UTC day and four jobs total including one active job. Rejected media does not consume quota. A validated submission reserves quota immediately before persistence. Cancellations and processing failures do not refund it. Changing the upload size also requires changing the proxy body limit to match plus 1 MiB.
- Two concurrent upload handlers, six upload attempts/minute per invite, ten login attempts/minute across the instance, 150 protected requests/minute per invite and three feedback submissions/minute per invite. Rate windows reset on restart. A shared login limit can temporarily block legitimate sign-ins. Use a private VPN or an upstream IP limiter for a higher-risk audience.
- The hosted entrypoint requires explicit beta mode, an HTTPS origin and an absolute database path. The proxy serves the static UI and API on one origin. Mutations require the exact Origin header. Keep Caddy as the only ingress. Never use additional ASGI workers, replicas or shared scratch paths.
- Each hosted job uses a fresh inference process with a 600-second default deadline. FFmpeg has a separate timeout. Linux process-group termination stops descendants on cancellation or timeout. The backend has a 1.8 CPU, 2400 MiB and 128-process limit. The proxy has a 256 MiB limit.
- Media, scratch audio and results use a 640 MiB tmpfs under /tmp. Source media is removed after extraction, WAV after inference and the entire job workspace on failure or cancellation. Result metadata, including the filename, is removed on deletion, restart or expiry. The 30-second sweeper uses creation time and reserves a minute before the 24-hour maximum. Check cleanup errors promptly. Host failures can delay physical deletion. Disable host swap, crash dumps and snapshots of running memory.
- The private volume holds a permission-restricted SQLite database. Only digests of high-entropy credentials are stored. Expired credentials and prior-day quotas are swept. Aggregate accepted jobs persist. Feedback includes ratings and optional free text with no invite ID, and expires after seven days. No media or transcripts belong in feedback. Exclude private volumes from backups or disable provider backups before onboarding. Confirm the provider's actual retention and logging policies.
- `beta exec backend python -m app.beta stats` gives accepted reservations, active invitations, distinct invitations used today and recent feedback count. These are operational counters, not verified people or successful exports. No tracking scripts or public metrics endpoint are used.

## Approval checklist

- [ ] Obtain explicit approval for provider, region, cost, domain and public exposure. No public rollout is required for rehearsal.
- [ ] Patch the host, require SSH keys, restrict SSH by source, protect Docker access and confirm backup exclusions. Keep ports 3000 and 8000 closed. Confirm available memory and disk with `free -h` and `df -h`.
- [ ] Test with two temporary invitations. Verify one cannot download or delete the other's job. Try invalid media, three successful jobs, a fourth refusal, explicit deletion, logout, revocation and a restart. Check both export formats and the feedback screen.
- [ ] After approval only, point DNS at the VM, set BETA_HOST to the lowercase hostname and BETA_BIND to the approved interface address. Allow inbound TCP 80 and 443 for Caddy's certificate issuance and HTTPS. Run `beta up -d --build --wait`. Verify the public certificate without disabling validation, HTTP redirection and unauthenticated HTTP 401 for /api/config.
- [ ] Start with two testers. Watch a full five-minute job, latency, disk, errors and memory. Expand to ten only after the queue drains reliably. Share the processing and retention notice before inviting anyone.

## Monitoring and shutdown

Use `beta ps`, `docker stats --no-stream`, `beta logs --tail=50 backend` and `beta exec backend df -h /tmp /data/private`. Alert on unhealthy services, failed cleanup, OOM kills, repeated timeouts, or storage above 80%. The health endpoint checks liveness and installed tools. Model loading happens per job, so verify the cached model with a test recording after every update. Caddy request logging is disabled. Do not enable request-body logging, public debug pages or third-party analytics.

Stop ingress immediately with `beta stop web`. Stop the stack with `beta down`. This discards media and results and retains the database, model cache and certificates. Revoke unused invites and review data retention at trial end. To roll back, rebuild the last reviewed beta commit in a private environment and recheck authentication before reopening ingress. Never substitute the unauthenticated local stack.
