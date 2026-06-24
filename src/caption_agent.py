"""Caption Agent — transcribes the final mixed voice track with Groq's free
Whisper endpoint to get word-level timestamps, then writes an .ass subtitle
file with short, punchy caption chunks (the standard "karaoke" Reels look).
Falls back to even-split timing if the API call fails, so the pipeline never
hard-stops on a transcription hiccup.
"""
import os
import requests


def transcribe_words(audio_path, config):
    api_key = os.environ["GROQ_API_KEY"]
    headers = {"Authorization": f"Bearer {api_key}"}
    with open(audio_path, "rb") as f:
        files = {"file": (os.path.basename(audio_path), f, "audio/mpeg")}
        data = {
            "model": config["whisper"]["model"],
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
        }
        resp = requests.post(config["whisper"]["base_url"], headers=headers, files=files, data=data, timeout=180)
    resp.raise_for_status()
    payload = resp.json()
    return payload.get("words", [])


def _chunk_words(words, chunk_size=4):
    for i in range(0, len(words), chunk_size):
        yield words[i:i + chunk_size]


def _fmt_ts(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:01d}:{m:02d}:{s:05.2f}"


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial Black,68,&H00FFFFFF,&H0000FFFF,&H00101010,&H00000000,1,0,0,0,100,100,0,0,1,4,2,2,60,60,260,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def build_ass(words, out_path, video_width, video_height, chunk_size=4):
    lines = [ASS_HEADER.format(w=video_width, h=video_height)]
    for chunk in _chunk_words(words, chunk_size):
        if not chunk:
            continue
        start = chunk[0]["start"]
        end = chunk[-1]["end"]
        text = " ".join(w["word"].strip() for w in chunk).upper()
        lines.append(
            f"Dialogue: 0,{_fmt_ts(start)},{_fmt_ts(end)},Caption,,0,0,0,,{text}\n"
        )
    with open(out_path, "w") as f:
        f.writelines(lines)
    return out_path


def build_fallback_ass(total_duration, full_text, out_path, video_width, video_height):
    """Used only if Whisper transcription fails — evenly spaced captions
    so the video still has captions, just less precisely timed."""
    words = full_text.split()
    if not words:
        words = [""]
    per_word = total_duration / len(words)
    fake_words = []
    t = 0.0
    for w in words:
        fake_words.append({"word": w, "start": t, "end": t + per_word})
        t += per_word
    return build_ass(fake_words, out_path, video_width, video_height)
