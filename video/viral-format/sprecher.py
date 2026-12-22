"""Erzeugt voice.wav und timing.json aus skript.txt (Piper-Stimme Thorsten, lokal).
Aufruf: python3 sprecher.py <Stimmen-Ordner> <Ausgabe-Ordner>"""
import sys, re, json, numpy as np, soundfile as sf
from piper import PiperVoice, SynthesisConfig
from pathlib import Path
v, out = Path(sys.argv[1]), Path(sys.argv[2])
stimme = PiperVoice.load(str(next(v.glob('*.onnx'))), config_path=str(next(v.glob('*.onnx.json'))))
opt = SynthesisConfig(length_scale=.9, noise_scale=.6, noise_w_scale=.75)
sr = stimme.config.sample_rate
audio, caps, cues, scenes, t = [], [], {}, [], 0.0
for line in (Path(__file__).parent/'skript.txt').read_text('utf8').splitlines():
    if not line.strip() or line[0] == '#': continue
    scene, *chunks = [c.strip() for c in line.split('|')]
    parsed = []
    for c in chunks:
        m = re.match(r'@(\w+) (.*)', c); cue = None
        if m: cue, c = m.groups()
        say, _, show = c.partition('=')
        parsed.append((cue, say, (show or say).upper()))
    a = np.concatenate([c.audio_float_array for c in stimme.synthesize(' '.join(p[1] for p in parsed), opt)]).astype('float32')
    loud = np.where(np.abs(a) > .012)[0]; a = a[max(0, loud[0]-300):loud[-1]+1200]
    if not scenes or scenes[-1]['id'] != scene: scenes.append({'id': scene, 'start': round(t, 3)})
    w = [len(p[1]) + (5 if p[1][-1] in ',:' else 0) for p in parsed]
    d, pos = len(a)/sr, 0
    for (cue, _, show), n in zip(parsed, w):
        s = t + d*pos/sum(w); pos += n
        caps.append({'t': round(s, 3), 'text': show})
        if cue: cues[cue] = round(s, 3)
    audio += [a, np.zeros(int(sr*.13), 'float32')]; t += d + .13
audio.append(np.zeros(int(sr*1.2), 'float32')); t += 1.2
a = np.concatenate(audio); sf.write(out/'voice.wav', a/np.abs(a).max()*.9, sr)
h = int(sr/30); env = [float(np.sqrt((a[i:i+h]**2).mean())) for i in range(0, len(a), h)]
m = np.percentile(env, 95)
json.dump({'dauer': round(t, 3), 'scenes': scenes, 'caps': caps, 'cues': cues,
           'mund': [round(min(1, e/m), 2) for e in env]}, open(out/'timing.json', 'w'), ensure_ascii=False)
print(round(t, 1), scenes)
