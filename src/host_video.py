"""Host Agent — Instagram's Graph API needs a publicly fetchable video_url
(it does not accept raw file uploads for Reels). We piggyback on the same
GitHub repo that's already running the pipeline: push the rendered mp4 as a
GitHub Release asset (public repos serve these over plain HTTPS, no auth),
hand that URL to the publish step, then delete the release afterwards to
keep the repo tidy.

Requires GH_PAT (a Personal Access Token with `repo` scope) and
GITHUB_REPOSITORY (set automatically by GitHub Actions as "owner/repo").
"""
import os
import time
import requests

API_BASE = "https://api.github.com"


def _headers():
    token = os.environ["GH_PAT"]
    return {"Authorization": f"token {token}", "Accept": "application/vnd.github+json"}


def upload_video(video_path, title="episode"):
    repo = os.environ["GITHUB_REPOSITORY"]  # "owner/repo"
    tag = f"episode-{int(time.time())}"

    resp = requests.post(
        f"{API_BASE}/repos/{repo}/releases",
        headers=_headers(),
        json={"tag_name": tag, "name": title, "body": "auto-generated, safe to delete", "draft": False, "prerelease": False},
        timeout=60,
    )
    resp.raise_for_status()
    release = resp.json()
    upload_url = release["upload_url"].split("{")[0]
    release_id = release["id"]

    filename = os.path.basename(video_path)
    with open(video_path, "rb") as f:
        asset_resp = requests.post(
            f"{upload_url}?name={filename}",
            headers={**_headers(), "Content-Type": "video/mp4"},
            data=f,
            timeout=600,
        )
    asset_resp.raise_for_status()
    asset = asset_resp.json()
    return {
        "video_url": asset["browser_download_url"],
        "release_id": release_id,
        "tag": tag,
    }


def delete_release(release_id):
    repo = os.environ["GITHUB_REPOSITORY"]
    requests.delete(f"{API_BASE}/repos/{repo}/releases/{release_id}", headers=_headers(), timeout=30)
