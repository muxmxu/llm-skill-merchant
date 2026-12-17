"""Build an offline comparison next to a listening pack's manifest and WAVs.

Python 3.11+. Run: python3 <skill-directory>/scripts/render.py PACK/comparison.toml
The TOML specifies presentation and experiment notes. The manifest is authoritative
for scenes and provenance. The output is a sibling index.html or compare.html.
"""
import argparse
from array import array
import hashlib
import json
from pathlib import Path
import sys
import os
import tempfile
import tomllib
from urllib.parse import quote
import wave


def inspect_wav(path, record, bins=1024):
    """Peak envelope of both channels for display only. Playback uses the original."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if record.get("sha256") and record["sha256"].lower() != digest:
        raise ValueError(f"SHA-256 differs from manifest: {path}")
    with wave.open(str(path), "rb") as wav:
        channels, width, rate, frames = wav.getparams()[:4]
        if width != 2 or channels != 2 or not frames:
            raise ValueError(f"Expected nonempty stereo 16-bit PCM: {path}")
        for key, value in (("sample_rate", rate), ("frames", frames), ("channels", channels),
                           ("sample_width_bytes", width)):
            if key in record and record[key] != value:
                raise ValueError(f"{key} differs from manifest: {path}")
        pcm = array("h", wav.readframes(frames))
        if len(pcm) != frames * channels:
            raise ValueError(f"Truncated audio: {path}")
    if sys.byteorder != "little":
        pcm.byteswap()
    size = min(bins, frames)
    peaks = []
    for i in range(size):
        chunk = pcm[channels * (i * frames // size):channels * ((i + 1) * frames // size)]
        peaks.append(round(max(max(chunk), -min(chunk)) * 255 / 32768))
    return dict(peaks=peaks, frames=frames, rate=rate, sha256=digest)


def build(config_path, output_name="index.html"):
    if output_name not in ("index.html", "compare.html"):
        raise ValueError("Invalid output name")
    if config_path.is_symlink():
        raise ValueError("Configuration must not be a symlink")
    pack = config_path.resolve().parent
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    manifest_path = (pack / "manifest.json").resolve()
    if not manifest_path.is_relative_to(pack):
        raise ValueError("Manifest escapes pack")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    config.setdefault("comparisons", [])
    config.setdefault("sections", [])
    ids = [item["id"] for item in config["conditions"]]
    if len(ids) < 2 or len(set(ids)) != len(ids):
        raise ValueError("Specify at least two distinct condition IDs")
    scenes = []
    seen_scenes = set()
    seen_paths = set()
    for raw in manifest["scenes"]:
        scene_id = raw.get("sample_id") or raw.get("sid") or raw["dir"]
        if scene_id in seen_scenes:
            raise ValueError(f"Duplicate scene: {scene_id}")
        seen_scenes.add(scene_id)
        files = raw.get("tracks") or raw["files"]
        if set(files) != set(ids):
            raise ValueError(f"Scene conditions do not match configuration: {scene_id}")
        tracks = []
        for key in ids:
            if key not in files:
                raise ValueError(f"Missing track {key} in scene {len(scenes) + 1}")
            source = files[key]
            record = {"sha256": source} if isinstance(source, str) else source
            # Render jobs can record absolute server paths. Resolve only the local
            # scene directory and WAV basename, never a server path or source_file.
            remote = Path(record.get("file") or record.get("path") or f"{key}.wav")
            if not remote.is_absolute() and ".." in remote.parts:
                raise ValueError("Invalid audio path")
            folder = raw.get("dir", remote.parent.name)
            folder_path = Path(folder)
            if folder_path.is_absolute() or ".." in folder_path.parts:
                raise ValueError("Invalid scene directory")
            path = (pack / folder_path / remote.name).resolve()
            if not path.is_relative_to(pack) or path.suffix.lower() != ".wav":
                raise ValueError(f"Invalid audio path: {path}")
            if path in seen_paths:
                raise ValueError(f"Duplicate audio path: {path}")
            seen_paths.add(path)
            rel = path.relative_to(pack).as_posix()
            tracks.append(dict(src=quote(rel), source=record.get("source_file") or
                               record.get("source_path") or record.get("source") or rel,
                               **inspect_wav(path, record)))
        speakers = raw.get("speakers", {})
        names = [speakers.get("target"), *speakers.get("non_target", [])]
        scenes.append(dict(sample=raw.get("sample_id") or raw.get("sid") or raw["dir"],
                           speakers=[name for name in names if name], r=raw.get("r"),
                           tracks=tracks))
    if not scenes:
        raise ValueError("No scenes")
    data = dict(config=config, scenes=scenes, arms=manifest.get("arms", {}),
                base_hash=manifest.get("frozen_bss_sha256"))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    template = Path(__file__).with_name("template.html").read_text(encoding="utf-8")
    if template.count("{{DATA}}") != 1:
        raise ValueError("Expected one data slot")
    output = pack / output_name
    if output.is_symlink() or (output.exists() and
            (not output.is_file() or
             not output.read_text(encoding="utf-8").startswith("<!doctype html>\n<!-- research-listening:generated -->\n"))):
        raise ValueError(f"Refusing to overwrite another page: {output}")
    fd, temp = tempfile.mkstemp(prefix=".listening-", dir=pack)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(template.replace("{{DATA}}", payload))
        os.replace(temp, output)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    print(f"{output} ({len(scenes)} scenes × {len(ids)} conditions)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", choices=("index.html", "compare.html"), default="index.html")
    args = parser.parse_args()
    build(args.config, args.output)
