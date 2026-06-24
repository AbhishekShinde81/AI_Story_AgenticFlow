"""Video Builder — turns (scene images + per-scene voice lines + music) into
one finished vertical mp4 with ducked background music and burned-in
captions. Pure ffmpeg/ffprobe via subprocess; no extra video libraries
needed (ffmpeg ships preinstalled on GitHub Actions ubuntu runners).
"""
import os
import subprocess

SR = 44100
CH = "stereo"


def _run(cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def get_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def _make_silence(duration, out_path):
    _run([
        "ffmpeg", "-y", "-f", "lavfi", "-t", str(duration),
        "-i", f"anullsrc=r={SR}:cl={CH}",
        "-ar", str(SR), "-ac", "2", "-b:a", "192k", out_path,
    ])


def _concat_audio(paths, out_path, workdir):
    list_path = os.path.join(workdir, f"_alist_{os.path.basename(out_path)}.txt")
    with open(list_path, "w") as f:
        for p in paths:
            f.write(f"file '{os.path.abspath(p)}'\n")
    _run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
        "-ar", str(SR), "-ac", "2", "-b:a", "192k", out_path,
    ])
    return out_path


def _build_scene_clip(image_path, duration, out_path, config):
    w, h, fps = config["video"]["width"], config["video"]["height"], config["video"]["fps"]
    total_frames = max(int(duration * fps), 1)
    vf = (
        f"scale={w*2}:{h*2},"
        f"zoompan=z='min(zoom+0.0006,1.12)':d={total_frames}:s={w}x{h}:fps={fps},"
        f"format=yuv420p"
    )
    _run([
        "ffmpeg", "-y", "-loop", "1", "-i", image_path,
        "-vf", vf, "-t", str(duration), "-r", str(fps), "-an",
        "-pix_fmt", "yuv420p", out_path,
    ])
    return out_path


def _concat_video(paths, out_path, workdir):
    list_path = os.path.join(workdir, "_vlist.txt")
    with open(list_path, "w") as f:
        for p in paths:
            f.write(f"file '{os.path.abspath(p)}'\n")
    try:
        _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path, "-c", "copy", out_path])
    except subprocess.CalledProcessError:
        # fall back to re-encoding if stream copy concat fails for any reason
        _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
              "-c:v", "libx264", "-preset", "medium", "-crf", "20", out_path])
    return out_path


def build_episode(scenes_with_lines, config, workdir, scene_padding_sec):
    """scenes_with_lines: list of {"scene": scene_dict, "image_path": str,
    "lines": [{"path": str, ...}, ...]}
    Returns: (visual_video_path, full_voice_audio_path, total_duration)
    """
    scene_video_paths = []
    scene_audio_segments = []  # used to build the full voice track (no padding)
    full_audio_pieces = []     # used to build the full timeline (with padding gaps)

    silence_pad_path = os.path.join(workdir, "pad.mp3")
    _make_silence(scene_padding_sec, silence_pad_path)
    silence_gap_path = os.path.join(workdir, "gap.mp3")
    _make_silence(0.25, silence_gap_path)

    for i, item in enumerate(scenes_with_lines):
        line_paths = [ln["path"] for ln in item["lines"]] or [silence_gap_path]
        interleaved = []
        for j, lp in enumerate(line_paths):
            interleaved.append(lp)
            if j != len(line_paths) - 1:
                interleaved.append(silence_gap_path)
        scene_audio_path = os.path.join(workdir, f"scene_audio_{i:02d}.mp3")
        _concat_audio(interleaved, scene_audio_path, workdir)
        scene_duration = get_duration(scene_audio_path)

        scene_video_path = os.path.join(workdir, f"scene_video_{i:02d}.mp4")
        _build_scene_clip(item["image_path"], scene_duration + scene_padding_sec, scene_video_path, config)
        scene_video_paths.append(scene_video_path)

        scene_audio_segments.append(scene_audio_path)
        full_audio_pieces.append(scene_audio_path)
        full_audio_pieces.append(silence_pad_path)

    visual_path = os.path.join(workdir, "visual.mp4")
    _concat_video(scene_video_paths, visual_path, workdir)

    full_voice_path = os.path.join(workdir, "full_voice.mp3")
    _concat_audio(full_audio_pieces, full_voice_path, workdir)

    total_duration = get_duration(full_voice_path)
    return visual_path, full_voice_path, total_duration


def mix_with_music(voice_path, music_path, total_duration, config, workdir):
    looped_music = os.path.join(workdir, "music_fitted.mp3")
    _run([
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", music_path,
        "-t", str(total_duration), "-ar", str(SR), "-ac", "2", "-b:a", "192k", looped_music,
    ])
    music_db = config["music"]["music_volume_db"]
    out_path = os.path.join(workdir, "final_audio.aac")
    filter_complex = (
        f"[1:a]volume={music_db}dB[music];"
        f"[music][0:a]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=300[ducked];"
        f"[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )
    _run([
        "ffmpeg", "-y", "-i", voice_path, "-i", looped_music,
        "-filter_complex", filter_complex, "-map", "[aout]",
        "-c:a", "aac", "-b:a", "192k", out_path,
    ])
    return out_path


def burn_captions_and_mux(visual_path, audio_path, ass_path, out_path):
    filter_complex = f"[0:v]ass={ass_path}[v]"
    _run([
        "ffmpeg", "-y", "-i", visual_path, "-i", audio_path,
        "-filter_complex", filter_complex, "-map", "[v]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-shortest", out_path,
    ])
    return out_path
