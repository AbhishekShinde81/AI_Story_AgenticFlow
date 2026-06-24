"""Music Agent — picks a background track matching the episode's mood from
your local royalty-free library (assets/music/). You supply the actual MP3s
once (see assets/music/README.md); this just maps mood -> filename and
verifies the file exists before handing it to the video builder.
"""
import os


def pick_track(mood, config, root_dir):
    mood_map = config["music"]["mood_map"]
    filename = mood_map.get(mood, config["music"]["default_track"])
    path = os.path.join(root_dir, config["music"]["library_dir"], filename)
    if not os.path.exists(path):
        fallback = os.path.join(root_dir, config["music"]["library_dir"], config["music"]["default_track"])
        if os.path.exists(fallback):
            return fallback
        raise FileNotFoundError(
            f"No music track found for mood '{mood}' and no default track at {fallback}. "
            f"Add royalty-free MP3s to assets/music/ — see assets/music/README.md"
        )
    return path
