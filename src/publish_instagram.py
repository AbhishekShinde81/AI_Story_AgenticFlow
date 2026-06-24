"""Publish Agent — Instagram Graph API content publishing, two-step
container flow: create container from a public video_url, poll until
Meta finishes processing it, then publish.
"""
import os
import time
import requests

GRAPH_BASE = "https://graph.facebook.com/v21.0"


def publish_reel(video_url, caption, max_wait_sec=300, poll_every_sec=10):
    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_ACCESS_TOKEN"]

    create_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": token,
        },
        timeout=60,
    )
    create_resp.raise_for_status()
    container_id = create_resp.json()["id"]

    waited = 0
    while waited < max_wait_sec:
        status_resp = requests.get(
            f"{GRAPH_BASE}/{container_id}",
            params={"fields": "status_code", "access_token": token},
            timeout=30,
        )
        status_resp.raise_for_status()
        status = status_resp.json().get("status_code")
        if status == "FINISHED":
            break
        if status == "ERROR":
            raise RuntimeError(f"Instagram failed to process the video container {container_id}")
        time.sleep(poll_every_sec)
        waited += poll_every_sec
    else:
        raise TimeoutError(f"Container {container_id} did not finish processing within {max_wait_sec}s")

    publish_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={"creation_id": container_id, "access_token": token},
        timeout=60,
    )
    publish_resp.raise_for_status()
    return publish_resp.json()  # {"id": "<published media id>"}
