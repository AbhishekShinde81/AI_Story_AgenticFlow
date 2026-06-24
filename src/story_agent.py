"""Story Agent — writes the episode: hook, characters, scenes, dialogue,
narration, mood and IG caption. Reuses recurring characters from the bible
about 60% of the time to build series/binge potential; introduces a fresh
mini-story the rest of the time so the page doesn't feel repetitive.
"""
import os
import json
import random
from .utils import http_post_with_retry

SYSTEM_PROMPT = """You write short, highly relatable relationship-drama scripts \
for a faceless illustrated Instagram Reels series, optimized for virality.

Rules:
- Hook viewers in the first line: a relatable conflict, secret, or twist.
- Keep it specific and emotionally real (texting habits, jealousy, miscommunication,
  small gestures, growth, breakups, reconciliation) — never generic platitudes.
- 5 to 8 scenes total. Each scene is short: 1-3 spoken lines (narration and/or
  dialogue combined), enough for about 6-10 seconds of audio.
- Total spoken content should run about 45-70 seconds when read aloud.
- End on an emotional payoff, a twist, or a comment-bait question — something
  that makes people want to share it or argue about who was right.
- Tag EVERY narration line and EVERY spoken line with the single emotion it
  should be performed in, chosen from exactly this vocabulary: happy, excited,
  sad, heartbroken, afraid, anxious, angry, hopeful, loving, calm, neutral.
  Choose the emotion the beat actually calls for (fear during a confrontation,
  heartbreak on a breakup line, happiness during reconciliation) — vary it
  scene to scene, don't default everything to "neutral" or "calm".
- Output ONLY valid JSON, no markdown fences, no commentary, matching exactly
  this schema:

{
  "title": "string, short and punchy",
  "hook": "string, the exact on-screen text for the first 2 seconds",
  "mood": "one of: romantic, tense, heartbreak, funny, hopeful",
  "caption": "Instagram caption with 3-5 relevant hashtags, under 150 words",
  "characters": [
    {"name": "string", "role": "string e.g. 'the boyfriend'",
     "appearance": "detailed visual description: age range, hair, build, \
clothing style, art-style notes — specific enough to redraw consistently"}
  ],
  "scenes": [
    {"scene_number": 1,
     "setting": "short visual description of location/time of day",
     "visual_prompt": "detailed illustration prompt for this scene's background and action, no character names, describe what's happening visually",
     "characters_present": ["Name1"],
     "narration": {"text": "string, empty string if no narration in this scene",
                   "emotion": "one of: happy, excited, sad, heartbroken, afraid, anxious, angry, hopeful, loving, calm, neutral"},
     "dialogue": [{"character": "Name1", "line": "string",
                   "emotion": "one of: happy, excited, sad, heartbroken, afraid, anxious, angry, hopeful, loving, calm, neutral"}]
    }
  ]
}
"""


def _build_user_prompt(bible):
    existing = bible.get("characters", [])
    reuse = bool(existing) and random.random() < 0.6
    if reuse:
        cast = random.sample(existing, k=min(2, len(existing)))
        names = ", ".join(c["name"] for c in cast)
        cast_desc = "\n".join(f"- {c['name']} ({c['role']}): {c['appearance']}" for c in cast)
        return (
            f"Continue the series '{bible.get('series_name', 'Almost Us')}'. "
            f"Write a NEW standalone episode (not a direct sequel scene-for-scene, "
            f"a new relatable moment) featuring these existing characters: {names}.\n"
            f"Their established appearance (keep consistent, do not change it):\n{cast_desc}\n"
            f"You may still return them in the 'characters' array with the SAME appearance text."
        )
    return (
        f"Start a brand new relatable relationship micro-story for the series "
        f"'{bible.get('series_name', 'Almost Us')}'. Invent 1-2 new characters."
    )


def generate_episode(config, bible):
    api_key = os.environ["GROQ_API_KEY"]
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    body = {
        "model": config["llm"]["model"],
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(bible)},
        ],
        "temperature": 0.9,
        "response_format": {"type": "json_object"},
    }
    result = http_post_with_retry(config["llm"]["base_url"], json_body=body, headers=headers)
    raw = result["choices"][0]["message"]["content"]
    return _safe_parse(raw)


def _safe_parse(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end != -1:
            return json.loads(raw[start:end + 1])
        raise
