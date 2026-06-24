"""Shared helpers used by every agent in the pipeline."""
import os
import time
import json
import hashlib
import yaml
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config():
    with open(os.path.join(ROOT, "config.yaml"), "r") as f:
        return yaml.safe_load(f)


def load_character_bible(config):
    path = os.path.join(ROOT, config["character_bible_path"])
    if not os.path.exists(path):
        return {"series_name": "Almost Us", "characters": []}
    with open(path, "r") as f:
        return json.load(f)


def save_character_bible(config, bible):
    path = os.path.join(ROOT, config["character_bible_path"])
    with open(path, "w") as f:
        json.dump(bible, f, indent=2)


def append_episode_log(config, episode_meta):
    path = os.path.join(ROOT, config["episode_log_path"])
    log = []
    if os.path.exists(path):
        with open(path, "r") as f:
            log = json.load(f)
    log.append(episode_meta)
    with open(path, "w") as f:
        json.dump(log, f, indent=2)


def stable_seed(text: str) -> int:
    """Deterministic seed from a string, so the same character/style
    reproduces consistently across calls."""
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(h[:8], 16) % 2_000_000_000


def http_get_with_retry(url, params=None, headers=None, timeout=120, retries=3, expect_json=False):
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout)
            resp.raise_for_status()
            return resp.json() if expect_json else resp.content
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed after {retries} attempts: {last_err}")


def http_post_with_retry(url, json_body=None, headers=None, timeout=120, retries=3):
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.post(url, json=json_body, headers=headers, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"POST {url} failed after {retries} attempts: {last_err}")
