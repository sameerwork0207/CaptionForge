"""Hosted API regression tests use the real HTTP middleware and temporary SQLite."""
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.beta import COOKIE, Store
from app.config import ConfigError, load_settings
from app.main import create_app
from app.pipeline import run_pipeline
from tests.conftest import FakeModelManager, FakeWhisper, upload, wait_for

ORIGIN = "https://beta.example.test"


@pytest.fixture
def config(tmp_path):
    return load_settings({"CAPTIONFORGE_MODE": "beta", "BETA_ORIGIN": ORIGIN,
                          "BETA_DB": str(tmp_path / "store.sqlite"),
                          "BETA_SCRATCH": str(tmp_path / "scratch")})


def client(config, model=None):
    # Inject only the inference boundary for lightweight tests.
    app = create_app(config, FakeModelManager(model), pipeline=lambda *a, **kw: run_pipeline(*a, **kw))
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


def sign_in(c):
    owner, code = c.app.state.store.issue(1)
    r = c.post("/api/beta/login", json={"code": code})
    assert r.status_code == 204, r.text
    cookie = r.headers["set-cookie"].lower()
    assert all(s in cookie for s in ("secure", "httponly", "samesite=strict", "path=/"))
    return owner, code


@pytest.mark.parametrize("env", [{"CAPTIONFORGE_MODE": "hosted"}, {"BETA_ORIGIN": ORIGIN},
                                {"CAPTIONFORGE_MODE": "beta"}, {"CAPTIONFORGE_MODE": "beta",
                                 "BETA_ORIGIN": "http://example.com", "BETA_DB": "/tmp/db"}])
def test_requires_explicit_secure_config(env):
    with pytest.raises(ConfigError):
        load_settings(env)


@pytest.mark.parametrize("hours", ["0", "25", "nan", "inf"])
def test_retention_cannot_be_disabled(tmp_path, hours):
    with pytest.raises(ConfigError):
        load_settings({"CAPTIONFORGE_MODE": "beta", "BETA_ORIGIN": ORIGIN,
                       "BETA_DB": str(tmp_path / "db"), "JOB_RETENTION_HOURS": hours})


def test_every_route_private_by_default(config):
    with client(config) as c:
        assert c.get("/api/health").status_code == 200
        c.cookies.set(COOKIE, "invalid")
        for method, path in [("GET", "config"), ("POST", "transcribe"), ("GET", "status/x"),
                             ("GET", "result/x"), ("PUT", "result/x/segments"), ("GET", "download/x"),
                             ("DELETE", "jobs/x"), ("POST", "beta/feedback"), ("GET", "beta/session")]:
            assert c.request(method, "/api/" + path).status_code == 401
        assert c.get("/openapi.json").status_code == 401
        assert c.post("/api/beta/login", headers={"origin": "https://other.test"}).status_code == 403
        sign_in(c)
        assert c.post("/api/transcribe", headers={"origin": "null"}).status_code == 403
        assert c.post("/api/transcribe", content=iter([b"chunk"])).status_code == 411
        assert c.get("/api/config").headers["cache-control"] == "no-store"


def test_revocation_rotation_expiry_and_logout(config, caplog):
    with client(config) as c:
        store = c.app.state.store
        owner, code = sign_in(c)
        previous = c.cookies[COOKIE]
        assert c.post("/api/beta/login", json={"code": code}).status_code == 204
        assert store.owner(previous) is None
        with store.connection() as db:
            db.execute("UPDATE sessions SET expires=0")
        assert c.get("/api/config").status_code == 401
        assert c.post("/api/beta/login", json={"code": code}).status_code == 204
        assert store.revoke(owner)
        assert c.get("/api/config").status_code == 401
        assert c.post("/api/beta/login", json={"code": code}).status_code == 401
        expired = store.issue(-1)[1]
        assert c.post("/api/beta/login", json={"code": expired}).status_code == 401
        sign_in(c)
        assert c.post("/api/beta/logout", json={}).status_code == 204
        assert c.get("/api/config").status_code == 401
        for secret in (previous, code, expired):
            assert secret not in caplog.text and secret.encode() not in config.beta_db.read_bytes()


def test_two_testers_cannot_share_resources(config, media, caplog):
    with client(config) as c:
        _, code = sign_in(c)
        jid = upload(c, media.speech_wav, name="private-person.wav").json()["job_id"]
        result = wait_for(c, jid)
        assert result["status"] == "done"
        assert "owner" not in result
        assert not list(config.upload_dir.iterdir())
        sign_in(c)
        for method, suffix in [("GET", f"status/{jid}"), ("GET", f"result/{jid}"),
                               ("PUT", f"result/{jid}/segments"), ("GET", f"download/{jid}?format=srt"),
                               ("GET", f"download/{jid}?format=vtt"), ("DELETE", f"jobs/{jid}")]:
            assert c.request(method, "/api/" + suffix, json={"segments": []}).status_code == 404
        assert c.post("/api/beta/login", json={"code": code}).status_code == 204
        assert c.get(f"/api/download/{jid}").status_code == 200
        assert "private-person" not in caplog.text and result["transcript"] not in caplog.text
        assert c.delete(f"/api/jobs/{jid}").status_code == 204
        assert not list(config.output_dir.iterdir())


def test_reject_invalid_and_oversized_before_quota(config, media):
    with client(replace(config, max_upload_mb=1, max_duration_seconds=5)) as c:
        sign_in(c)
        assert c.post("/api/transcribe", files={"file": ("x.wav", bytes(1048577))}).status_code == 413
        assert c.post("/api/transcribe", content=bytes(2097153)).status_code == 413
        assert upload(c, media.speech_wav).json()["code"] == "media_too_long"
        assert upload(c, media.text_as_wav).status_code == 422
        assert not list(config.upload_dir.iterdir())
        with c.app.state.store.connection() as db:
            assert db.execute("SELECT count(*) FROM quota").fetchone()[0] == 0


def test_quota_survives_restart_and_deletion(config, media):
    with client(config) as c:
        _, code = sign_in(c)
        for _ in range(3):
            jid = upload(c, media.speech_wav).json()["job_id"]
            wait_for(c, jid)
            assert c.delete(f"/api/jobs/{jid}").status_code == 204
    with client(config) as c:
        c.post("/api/beta/login", json={"code": code})
        assert upload(c, media.speech_wav).json()["code"] == "daily_limit"
        with c.app.state.store.connection() as db:
            db.execute("UPDATE quota SET day=day-1")
        assert upload(c, media.speech_wav).status_code == 202


def test_rate_limits(config):
    with client(replace(config, request_rate=1, login_rate=1)) as c:
        sign_in(c)
        assert c.get("/api/config").status_code == 200
        assert c.get("/api/config").status_code == 429
        assert c.post("/api/beta/login", json={"code": "bad"}).status_code == 429


def test_feedback_cleanup_and_anonymity(config):
    with client(config) as c:
        owner, _ = sign_in(c)
        data = dict(accuracy=3, usability=5, bugs="layout", wishes="more languages")
        assert c.post("/api/beta/feedback", json=data).status_code == 204
        assert c.post("/api/beta/feedback", json={**data, "accuracy": 6}).status_code == 422
        with Store(config.beta_db).connection() as db:
            assert owner not in str(db.execute("SELECT * FROM feedback").fetchall())
            db.execute("UPDATE feedback SET expires=0")
        c.app.state.store.cleanup()
        with Store(config.beta_db).connection() as db:
            assert not db.execute("SELECT * FROM feedback").fetchall()


def test_failure_expiry_and_restart_cleanup(config, media):
    with client(config, FakeWhisper(error=RuntimeError("secret text"))) as c:
        sign_in(c)
        jid = upload(c, media.speech_wav).json()["job_id"]
        assert wait_for(c, jid)["status"] == "error"
        jobs = c.app.state.jobs
        for _ in range(100):
            if not jobs.upload_dir(jid).exists():
                break
            time.sleep(.01)
        assert not jobs.upload_dir(jid).exists()
        jobs._update(jid, created_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
        assert c.get(f"/api/status/{jid}").status_code == 404
        assert not jobs.output_dir(jid).exists()
        for folder in (jobs.upload_dir(jid), jobs.output_dir(jid)):
            folder.mkdir()
            (folder / "partial").write_text("orphan")
    with client(config):
        assert not list(config.output_dir.iterdir()) and not list(config.upload_dir.iterdir())


def test_hard_deadline_stops_worker(config, media):
    app = create_app(replace(config, processing_timeout=0.001))
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        sign_in(c)
        jid = upload(c, media.speech_wav).json()["job_id"]
        assert wait_for(c, jid)["error"]["code"] == "processing_timeout"


def test_concurrent_quota_claims(config):
    from concurrent.futures import ThreadPoolExecutor
    from app.errors import CaptionForgeError

    store = Store(config.beta_db)
    owner, _ = store.issue(1)

    def attempt(_):
        try:
            store.claim(owner, 3)
            return True
        except CaptionForgeError as exc:
            assert exc.code == "daily_limit"
            return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(attempt, range(12))) == 3


def test_retry_temporary_cleanup_failure(config, monkeypatch):
    import shutil
    with client(config) as c:
        jobs = c.app.state.jobs
        directory = jobs.upload_dir(jobs.new_job_id())
        directory.mkdir()
        with monkeypatch.context() as patch:
            def unavailable(*args):
                raise PermissionError()
            patch.setattr(shutil, "rmtree", unavailable)
            jobs.remove_upload(directory)
            assert directory.exists()
        jobs.sweep_beta()
        assert not directory.exists()
