"""Voice Agent — text-to-speech for narration and dialogue, with emotional
delivery. Every line carries an "emotion" tag from the Story Agent. We turn
that into two real signals, not just a label:

  1. A natural-language style instruction sent to the TTS model
     (qwen-tts-instruct, via Pollinations' OpenAI-compatible speech
     endpoint) — the same mechanism OpenAI's own expressive TTS models use
     to control delivery (e.g. instructions="speak in a fearful, shaky tone").
  2. A small tempo nudge applied afterward with ffmpeg (faster for fear/
     excitement, slower for sadness/heartbreak) — pacing is itself an
     emotional cue, on top of whatever the model's tone already gives us.

If the emotion-instructed call fails for any reason (model unavailable,
transient error, voice/model mismatch), we fall back to plain neutral TTS
so the pipeline never hard-stops over a missing inflection — you'll just
get a flatter line instead of a broken run. Worth spot-checking real output
once this is live, since this hasn't been verified against a live API call.
"""
import os
import subprocess
import urllib.parse
import requests

SPEECH_URL = "https://gen.pollinations.ai/v1/audio/speech"
PLAIN_TTS_URL_BASE = "https://gen.pollinations.ai/audio"

EMOTION_INSTRUCTIONS = {
    "happy": "Speak in a warm, happy, upbeat tone, like smiling while you talk.",
    "excited": "Speak in an energetic, fast-paced, excited tone, full of enthusiasm.",
    "sad": "Speak slowly in a soft, heavy, sorrowful tone, like fighting back tears.",
    "heartbroken": "Speak quietly in a devastated, trembling tone, like holding back tears.",
    "afraid": "Speak in a nervous, shaky, fearful tone, slightly breathless.",
    "anxious": "Speak in a hesitant, worried tone, like thinking out loud nervously.",
    "angry": "Speak in a sharp, tense, clipped tone, frustrated and firm.",
    "hopeful": "Speak in a gentle, sincere, hopeful tone.",
    "loving": "Speak in a warm, tender, affectionate tone.",
    "calm": "Speak in a calm, steady, neutral tone.",
    "neutral": "Speak in a natural, conversational tone.",
}

# Pacing nudge applied on top of the model's own delivery. Kept small and
# within ffmpeg atempo's safe single-pass range (0.5-2.0) so it stays
# natural rather than sounding sped-up/slowed-down artificially.
EMOTION_TEMPO = {
    "happy": 1.04, "excited": 1.10, "afraid": 1.08, "anxious": 1.05,
    "angry": 1.03, "sad": 0.92, "heartbroken": 0.88, "hopeful": 1.0,
    "loving": 0.97, "calm": 1.0, "neutral": 1.0,
}


def _headers(json_request=True):
    api_key = os.environ.get("POLLINATIONS_API_KEY")
    h = {"Content-Type": "application/json"} if json_request else {}
    if api_key:
        h["Authorization"] = f"Bearer {api_key}"
    return h


def _synth_expressive(text, voice, emotion, raw_path):
    instruction = EMOTION_INSTRUCTIONS.get(emotion, EMOTION_INSTRUCTIONS["neutral"])
    body = {"model": "qwen-tts-instruct", "input": text, "voice": voice, "instructions": instruction}
    resp = requests.post(SPEECH_URL, headers=_headers(), json=body, timeout=120)
    resp.raise_for_status()
    with open(raw_path, "wb") as f:
        f.write(resp.content)


def _synth_plain_fallback(text, voice, raw_path):
    url = f"{PLAIN_TTS_URL_BASE}/{urllib.parse.quote(text)}"
    resp = requests.get(url, params={"voice": voice}, headers=_headers(json_request=False), timeout=120)
    resp.raise_for_status()
    with open(raw_path, "wb") as f:
        f.write(resp.content)


def _apply_tempo(raw_path, out_path, emotion):
    tempo = EMOTION_TEMPO.get(emotion, 1.0)
    if abs(tempo - 1.0) < 0.01:
        os.replace(raw_path, out_path)
        return
    subprocess.run(
        ["ffmpeg", "-y", "-i", raw_path, "-filter:a", f"atempo={tempo}", out_path],
        check=True, capture_output=True,
    )
    os.remove(raw_path)


def _synth(text, voice, emotion, out_path):
    raw_path = out_path + ".raw.mp3"
    try:
        _synth_expressive(text, voice, emotion, raw_path)
    except Exception as e:  # noqa: BLE001
        print(f"[voice_agent] WARNING: expressive TTS failed ({e}); falling back to plain voice for this line.")
        _synth_plain_fallback(text, voice, raw_path)
    _apply_tempo(raw_path, out_path, emotion)
    return out_path


def voice_for_character(name, bible):
    for c in bible["characters"]:
        if c["name"] == name:
            return c["voice"]
    return "alloy"


def build_scene_lines(scene, bible, config, workdir, scene_idx):
    """Returns an ordered list of {"speaker", "text", "emotion", "path"} for
    this scene: narration first (if any), then each dialogue line in order."""
    lines = []
    narration = scene.get("narration") or {}
    narration_text = narration.get("text", "") if isinstance(narration, dict) else (narration or "")
    narration_emotion = narration.get("emotion", "neutral") if isinstance(narration, dict) else "neutral"

    if narration_text:
        path = os.path.join(workdir, f"s{scene_idx:02d}_narr.mp3")
        _synth(narration_text, config["voice"]["narrator_voice"], narration_emotion, path)
        lines.append({"speaker": "Narrator", "text": narration_text, "emotion": narration_emotion, "path": path})

    for i, d in enumerate(scene.get("dialogue", [])):
        voice = voice_for_character(d["character"], bible)
        emotion = d.get("emotion", "neutral")
        path = os.path.join(workdir, f"s{scene_idx:02d}_d{i:02d}.mp3")
        _synth(d["line"], voice, emotion, path)
        lines.append({"speaker": d["character"], "text": d["line"], "emotion": emotion, "path": path})
    return lines
