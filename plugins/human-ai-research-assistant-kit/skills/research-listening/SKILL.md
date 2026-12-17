---
name: research-listening
description: Create an offline comparison listening page for research audio from a configured listening pack.
---

# Research listening

Find and read `<project-listening-contract>` when the consuming project defines one; that contract supplies project-specific conventions and locations. Prepare a local pack of matched scenes and corresponding stereo 16-bit PCM WAV files. Condition switching preserves elapsed time in seconds; check that files are temporally aligned if the comparison depends on alignment. Preserve the original audio. A personal comparison page is not by itself a formal listening test or a scoring protocol; follow the project contract and the human's instructions for any formal assessment.

Keep the pack, configuration, manifest and generated page local by default. They may contain audio, identifying information and provenance. Do not publish or transmit them without authorization. Fill provenance explicitly from verified information; do not infer it or place private facts in reusable examples.

Python 3.11 or later is required. Copy `examples/comparison.toml` into the pack and adapt it. Required `title`, `question`, and `conditions` identify the comparison. Each condition needs a unique `id`, `label`, and `note`; use optional `description` and `facts` for its differences. Use `common` for shared settings, `comparisons` entries with `title` and `body` for interpretation, and `sections` entries with `title` and an `items` string array for experiment details. `context`, `caption`, `selection`, `format`, and `provenance` describe context, scene selection, audio, and sources. The example shows the complete minimal configuration; empty arrays are acceptable. At least two conditions are required.

The sibling `manifest.json` has a `scenes` array. Each scene identifies its local directory with `dir`, optionally `sample_id` or `sid`, and maps every condition ID to a track via `tracks` or `files`. A track is a record with `file` or `path`, or a SHA-256 string for the conventional `<condition-id>.wav` filename. Legacy absolute paths are treated as provenance only: the renderer locates the basename under the scene directory. Optional track `sha256`, `sample_rate`, `frames`, `channels`, and `sample_width_bytes` are verified. Optional track `source_file`, `source_path`, or `source`, manifest `arms` keyed by condition with `checkpoint` and `checkpoint_sha256`, and `frozen_bss_sha256` are displayed when provided. Record only information appropriate for the local audience.

Run `python3 <skill-directory>/scripts/render.py PACK/comparison.toml`. This writes `index.html`; `--output compare.html` selects the alternative. Existing non-generated pages are protected. Open the output locally and check playback, condition switching, waveform seeking, looping, scene navigation, and experiment details. WAV files remain in the pack and are referenced locally. For a synthetic example, run `python3 <skill-directory>/examples/make_fixture.py NEW_PACK` and render its configuration.
