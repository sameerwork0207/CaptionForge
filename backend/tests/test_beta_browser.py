"""Exercise secure cookies over real loopback TLS with the exported beta frontend."""
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from starlette.staticfiles import StaticFiles

from app.config import load_settings
from app.main import create_app
from tests.conftest import SPEECH_WAV
from tests.e2e_support import launch_browser
from tests.validators import validate_srt, validate_vtt

pytestmark = [pytest.mark.model, pytest.mark.e2e]


def test_hosted_beta_journey(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    web = os.environ.get("CF_TEST_WEB")
    if not web:
        pytest.skip("Build the hosted UI and set CF_TEST_WEB to its export directory")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    openssl = shutil.which("openssl") or "C:/Program Files/Git/usr/bin/openssl.exe"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=localhost", "-keyout", str(key), "-out", str(cert)],
                   check=True, capture_output=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"https://127.0.0.1:{sock.getsockname()[1]}"
        settings = load_settings({"CAPTIONFORGE_MODE": "beta", "BETA_ORIGIN": origin,
                                  "BETA_SCRATCH": str(tmp_path / "scratch"),
                                  "BETA_DB": str(tmp_path / "state.sqlite")})
        api = create_app(settings)
        static = StaticFiles(directory=web, html=True)

        async def site(scope, receive, send):
            target = static if scope["type"] == "http" and not scope["path"].startswith("/api/") else api
            await target(scope, receive, send)

        server = uvicorn.Server(uvicorn.Config(site, ssl_keyfile=str(key), ssl_certfile=str(cert),
                                                access_log=False, ws="none", log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.1)
            assert server.started
            _, code = api.state.store.issue(1)
            with playwright.sync_playwright() as pw:
                browser = launch_browser(pw)
                page = browser.new_page(ignore_https_errors=True)
                page.goto(origin)
                page.get_by_label("Invite code").fill(code)
                page.get_by_role("button", name="Enter beta").click()
                page.get_by_test_id("file-input").set_input_files(str(SPEECH_WAV))
                page.get_by_role("button", name="Generate captions").click()
                first = page.get_by_label("Caption 1 text")
                first.wait_for(timeout=180_000)
                first.fill("Hosted caption check")
                page.get_by_role("button", name="Save changes").click()
                playwright.expect(page.get_by_test_id("save-state")).to_contain_text("Saved at")
                for fmt, parser in (("srt", validate_srt), ("vtt", validate_vtt)):
                    with page.expect_download() as download:
                        page.get_by_role("button", name=f"Download .{fmt}").click()
                    output = tmp_path / f"test.{fmt}"
                    download.value.save_as(output)
                    assert parser(output.read_text(encoding="utf8"))[0][2] == "Hosted caption check"
                page.get_by_text("Share feedback").click()
                page.get_by_label("Ease of use").select_option("4")
                page.get_by_label("Caption accuracy").select_option("5")
                page.get_by_role("button", name="Send feedback").click()
                page.get_by_text("Thank you.", exact=False).wait_for()
                page.get_by_role("button", name="Sign out").click()
                page.get_by_label("Invite code").wait_for()
                assert page.request.get(origin + "/api/config").status == 401
                browser.close()
        finally:
            server.should_exit = True
            thread.join(15)
