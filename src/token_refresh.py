"""Token Agent — Meta's long-lived tokens last 60 days. We refresh on every
run (refreshing early is harmless and keeps this fully unattended), then
write the new token back into the repo's GitHub Actions secret so next
run picks it up automatically. This is the one piece of real "magic" that
makes the whole thing zero-touch long-term.
"""
import os
import base64
import requests
from nacl import encoding, public

GRAPH_BASE = "https://graph.facebook.com/v21.0"


def refresh_long_lived_token():
    app_id = os.environ["FB_APP_ID"]
    app_secret = os.environ["FB_APP_SECRET"]
    current_token = os.environ["IG_ACCESS_TOKEN"]

    resp = requests.get(
        f"{GRAPH_BASE}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": current_token,
        },
        timeout=30,
    )
    resp.raise_for_status()
    new_token = resp.json()["access_token"]
    os.environ["IG_ACCESS_TOKEN"] = new_token  # use it for the rest of this run
    return new_token


def _encrypt_secret(public_key_b64: str, secret_value: str) -> str:
    public_key = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    sealed_box = public.SealedBox(public_key)
    encrypted = sealed_box.encrypt(secret_value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("utf-8")


def save_token_to_github_secret(new_token: str):
    """Best-effort: if this fails, the run still completes and publishes —
    it just means next run's refresh starts from a slightly older token,
    which is fine as long as it's still within its 60-day validity."""
    try:
        repo = os.environ["GITHUB_REPOSITORY"]
        gh_token = os.environ["GH_PAT"]
        headers = {"Authorization": f"token {gh_token}", "Accept": "application/vnd.github+json"}

        key_resp = requests.get(
            f"https://api.github.com/repos/{repo}/actions/secrets/public-key",
            headers=headers, timeout=30,
        )
        key_resp.raise_for_status()
        key_data = key_resp.json()

        encrypted_value = _encrypt_secret(key_data["key"], new_token)
        requests.put(
            f"https://api.github.com/repos/{repo}/actions/secrets/IG_ACCESS_TOKEN",
            headers=headers, timeout=30,
            json={"encrypted_value": encrypted_value, "key_id": key_data["key_id"]},
        )
    except Exception as e:  # noqa: BLE001
        print(f"[token_agent] WARNING: could not persist refreshed token to GitHub Secrets: {e}")
