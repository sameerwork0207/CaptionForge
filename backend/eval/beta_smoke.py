"""CI-only smoke test for a disposable loopback Compose project. Run from repo root."""
import os
import subprocess
import time
from pathlib import Path

import httpx


def main():
    if os.getenv("BETA_HOST") != "localhost" or os.getenv("BETA_BIND") != "127.0.0.1":
        raise SystemExit("This check requires the localhost test configuration.")
    command = ["docker", "compose", "-f", "compose.beta.yaml", "exec", "-T", "backend",
               "python", "-m", "app.beta"]
    output = subprocess.check_output([*command, "issue", "--hours", "1"], text=True)
    owner, code = (line.split()[-1] for line in output.splitlines())
    origin = "https://localhost"
    try:
        # Caddy generates a temporary local CA in the disposable CI environment.
        with httpx.Client(base_url=origin, headers={"Origin": origin}, verify=False,
                          trust_env=False, timeout=90) as c:
            assert c.get("/api/config").status_code == 401
            c.post("/api/beta/login", json={"code": code}).raise_for_status()
            with Path("backend/tests/fixtures/speech_en.wav").open("rb") as sample:
                r = c.post("/api/transcribe", files={"file": ("speech.wav", sample)})
            r.raise_for_status()
            job = r.json()["job_id"]
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                state = c.get(f"/api/status/{job}").raise_for_status().json()
                if state["status"] == "done":
                    break
                if state["status"] == "error":
                    raise RuntimeError(state["error"]["code"])
                time.sleep(1)
            else:
                raise TimeoutError("No result within three minutes")
            for fmt in ("srt", "vtt"):
                export = c.get(f"/api/download/{job}?format={fmt}").raise_for_status()
                assert "lazy dog" in export.text
            c.delete(f"/api/jobs/{job}").raise_for_status()
    finally:
        subprocess.run([*command, "revoke", owner], check=True)


if __name__ == "__main__":
    main()
