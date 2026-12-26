"""Fail closed even if deployment environment variables were dropped."""
from app.main import app

if not app.state.settings.beta_origin:
    raise RuntimeError("Hosted entrypoint requires CAPTIONFORGE_MODE=beta")
