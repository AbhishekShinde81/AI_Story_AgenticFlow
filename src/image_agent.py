"""Image Agent — turns each scene into a vertical illustration, keeping
characters visually consistent across scenes/episodes via a deterministic
seed derived from each character's locked appearance text, combined with
that exact appearance text in every prompt.

Note on consistency: this is prompt+seed locking, not true face-identity
locking. It keeps art style, palette, hair, and outfit consistent — it will
not be pixel-perfect across panels. See README "Known limitations".
"""
import os
import urllib.parse
from .utils import http_get_with_retry, stable_seed


def register_characters(bible, new_characters, config):
    """Make sure every character in this episode has a locked seed + voice.
    Mutates and returns the bible."""
    existing_by_name = {c["name"]: c for c in bible["characters"]}
    voice_pool = config["voice"]["character_voice_pool"]
    for ch in new_characters:
        if ch["name"] in existing_by_name:
            # keep the established appearance/voice/seed; ignore any drift
            continue
        seed = stable_seed(ch["name"] + ch["appearance"])
        voice = voice_pool[len(bible["characters"]) % len(voice_pool)]
        bible["characters"].append({
            "name": ch["name"],
            "role": ch.get("role", ""),
            "appearance": ch["appearance"],
            "image_seed": seed,
            "voice": voice,
        })
        existing_by_name[ch["name"]] = bible["characters"][-1]
    return bible


def _character_block(name, bible):
    for c in bible["characters"]:
        if c["name"] == name:
            return f"{name}, {c['appearance']}"
    return name


def _dominant_emotion(scene):
    """Most common emotion tag across this scene's narration + dialogue, so
    the illustrated facial expressions match what the voiceover is doing."""
    emotions = []
    narration = scene.get("narration") or {}
    if isinstance(narration, dict) and narration.get("emotion"):
        emotions.append(narration["emotion"])
    for d in scene.get("dialogue", []):
        if d.get("emotion"):
            emotions.append(d["emotion"])
    if not emotions:
        return "neutral"
    return max(set(emotions), key=emotions.count)


def generate_scene_image(scene, bible, config, out_path):
    chars_text = "; ".join(_character_block(n, bible) for n in scene.get("characters_present", []))
    emotion = _dominant_emotion(scene)
    prompt = (
        f"{scene['visual_prompt']}. "
        f"{('Characters in scene: ' + chars_text + '.') if chars_text else ''} "
        f"Facial expression and body language clearly convey: {emotion}. "
        f"{config['image']['style_suffix']}"
    )
    seed_basis = "|".join(sorted(scene.get("characters_present", []))) or scene["visual_prompt"]
    seed = stable_seed(seed_basis)

    encoded_prompt = urllib.parse.quote(prompt)
    url = f"{config['image']['base_url']}/{encoded_prompt}"
    params = {
        "width": config["video"]["width"],
        "height": config["video"]["height"],
        "seed": seed,
        "model": config["image"]["model"],
        "nologo": "true",
    }
    headers = {}
    api_key = os.environ.get("POLLINATIONS_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    content = http_get_with_retry(url, params=params, headers=headers, timeout=180)
    with open(out_path, "wb") as f:
        f.write(content)
    return out_path
