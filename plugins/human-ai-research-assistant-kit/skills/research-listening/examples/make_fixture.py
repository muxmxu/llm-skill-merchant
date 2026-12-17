"""Generate a synthetic demonstration pack in a new directory."""
import json
import math
from pathlib import Path
import shutil
import struct
import sys
import wave

pack = Path(sys.argv[1])
pack.mkdir(parents=True, exist_ok=False)
shutil.copyfile(Path(__file__).with_name('comparison.toml'), pack / 'comparison.toml')
scenes = []
for index in range(2):
    directory = f'scene-{index + 1}'
    (pack / directory).mkdir()
    tracks = {}
    for condition, offset in [('reference', 0), ('variant', 35)]:
        name = condition + '.wav'
        with wave.open(str(pack / directory / name), 'wb') as wav:
            wav.setparams((2, 2, 16000, 16000, 'NONE', 'not compressed'))
            for n in range(16000):
                value = int(4000 * math.sin(2 * math.pi * (220 + index * 80 + offset) * n / 16000))
                wav.writeframesraw(struct.pack('<hh', value, value))
        tracks[condition] = {'file': name}
    scenes.append({'dir': directory, 'sample_id': directory, 'tracks': tracks})
(pack / 'manifest.json').write_text(json.dumps({'scenes': scenes}, indent=2), encoding='utf-8')
