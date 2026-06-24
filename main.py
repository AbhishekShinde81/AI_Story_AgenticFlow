"""Main Orchestrator — runs the whole agentic flow for one episode:

  story_agent -> image_agent -> voice_agent -> caption_agent (after assembly)
  -> music_agent -> video_builder -> host_video -> token_refresh
  -> publish_instagram -> persist character_bible + episode_log

Run with: python main.py
Required env vars (see README "Setup" for how to obtain each):
  GROQ_API_KEY, POLLINATIONS_API_KEY,
  FB_APP_ID, FB_APP_SECRET, IG_ACCESS_TOKEN, IG_USER_ID,
  GH_PAT, GITHUB_REPOSITORY (the last one is auto-set by GitHub Actions)
"""
import os
import sys
import shutil
import tempfile
import traceback

from src.utils import load_config, load_character_bible, save_character_bible, append_episode_log
from src import story_agent, image_agent, voice_agent, caption_agent, music_agent, video_builder
from src import host_video, token_refresh, publish_instagram

ROOT = os.path.dirname(os.path.abspath(__file__))


def run_one_episode(config, bible):
    workdir = tempfile.mkdtemp(prefix="episode_")
    print(f"[main] working directory: {workdir}")

    print("[main] 1/7 story_agent: writing episode...")
    episode = story_agent.generate_episode(config, bible)
    print(f"[main] title: {episode['title']} | mood: {episode['mood']}")

    bible = image_agent.register_characters(bible, episode["characters"], config)

    print("[main] 2/7 image_agent + voice_agent: rendering scenes...")
    scenes_with_lines = []
    for idx, scene in enumerate(episode["scenes"]):
        image_path = os.path.join(workdir, f"scene_{idx:02d}.jpg")
        image_agent.generate_scene_image(scene, bible, config, image_path)
        lines = voice_agent.build_scene_lines(scene, bible, config, workdir, idx)
        scenes_with_lines.append({"scene": scene, "image_path": image_path, "lines": lines})

    print("[main] 3/7 video_builder: assembling visual + voice timeline...")
    visual_path, full_voice_path, total_duration = video_builder.build_episode(
        scenes_with_lines, config, workdir, config["video"]["scene_padding_sec"]
    )

    print("[main] 4/7 music_agent: selecting + mixing background music...")
    music_path = music_agent.pick_track(episode["mood"], config, ROOT)
    final_audio_path = video_builder.mix_with_music(full_voice_path, music_path, total_duration, config, workdir)

    print("[main] 5/7 caption_agent: transcribing for karaoke captions...")
    ass_path = os.path.join(workdir, "captions.ass")
    try:
        words = caption_agent.transcribe_words(full_voice_path, config)
        if not words:
            raise ValueError("empty transcription")
        caption_agent.build_ass(words, ass_path, config["video"]["width"], config["video"]["height"])
    except Exception as e:  # noqa: BLE001
        print(f"[main] WARNING: Whisper captioning failed ({e}); using fallback even-split captions.")
        full_text = " ".join(
            ln["text"] for item in scenes_with_lines for ln in item["lines"]
        )
        caption_agent.build_fallback_ass(total_duration, full_text, ass_path, config["video"]["width"], config["video"]["height"])

    print("[main] 6/7 video_builder: burning captions + final mux...")
    final_video_path = os.path.join(workdir, "final.mp4")
    video_builder.burn_captions_and_mux(visual_path, final_audio_path, ass_path, final_video_path)

    print("[main] 7/7 host_video + publish_instagram: uploading + publishing...")
    hosted = host_video.upload_video(final_video_path, title=episode["title"])
    try:
        new_token = token_refresh.refresh_long_lived_token()
        token_refresh.save_token_to_github_secret(new_token)
        publish_result = publish_instagram.publish_reel(hosted["video_url"], episode["caption"])
        print(f"[main] published! media id: {publish_result.get('id')}")
        status = "published"
    finally:
        host_video.delete_release(hosted["release_id"])

    append_episode_log(config, {
        "title": episode["title"],
        "mood": episode["mood"],
        "characters": [c["name"] for c in episode["characters"]],
        "status": status,
    })

    shutil.rmtree(workdir, ignore_errors=True)
    return bible


def main():
    config = load_config()
    bible = load_character_bible(config)
    count = config["posting"]["daily_video_count"]

    for i in range(count):
        print(f"\n===== Episode {i + 1}/{count} =====")
        try:
            bible = run_one_episode(config, bible)
            save_character_bible(config, bible)  # persist after every success
        except Exception:  # noqa: BLE001
            print("[main] ERROR during episode generation/publishing:")
            traceback.print_exc()
            # don't let one failed episode block the rest of the run
            continue


if __name__ == "__main__":
    sys.exit(main())
