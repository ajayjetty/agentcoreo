"""API keys: an environment variable wins; otherwise the macOS keychain. Keys are never written to the database."""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Optional

SERVICE = "agentcoreo"
ENV = {"anthropic": "AGENTCOREO_ANTHROPIC_API_KEY", "openai_compat": "AGENTCOREO_OPENAI_API_KEY",
       "slack": "AGENTCOREO_SLACK_WEBHOOK", "telegram": "AGENTCOREO_TELEGRAM_TOKEN"}


def get_key(provider: str) -> Optional[str]:
    env = ENV.get(provider)
    if env and os.environ.get(env):
        return os.environ[env]
    if sys.platform != "darwin":
        return None
    done = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICE, "-a", provider, "-w"], capture_output=True, text=True
    )
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def has_key(provider: str) -> bool:
    return bool(get_key(provider))


def save_key(provider: str, key: str) -> None:
    if sys.platform != "darwin":
        raise RuntimeError("Saving keys needs the macOS keychain. Set %s instead." % ENV.get(provider, "an env var"))
    done = subprocess.run(
        ["security", "add-generic-password", "-U", "-s", SERVICE, "-a", provider, "-w", key],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        raise RuntimeError("The keychain refused the key: %s" % done.stderr.strip())
