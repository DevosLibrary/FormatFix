#!/usr/bin/env python3
"""Rendert ein Story-Skript (JSON) zu einem TikTok-Video 1080x1920.

- Gelbe Wort-fuer-Wort-Captions (Stil wie die Vorlagen), ohne Stimme.
- Szenen ohne "clip" werden als Platzhalter (Animatic) mit Szenen-Prompt gerendert.
- Szenen mit "clip": "pfad/zum/clip.mp4" werden zugeschnitten und auf Szenenlaenge gebracht.
- Exportiert zusaetzlich .srt (fuer CapCut) und .ass.

Nutzung:
  python3 render.py skripte/01_die_zahl.json            -> out/01_die_zahl.mp4
  python3 render.py skripte/01_die_zahl.json --words 2  -> 2 Woerter pro Einblendung
  python3 render.py skripte/01_die_zahl.json --speed 1.1 -> 10 % schneller
"""
import argparse, json, os, re, shutil, subprocess, tempfile

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")


def ffmpeg():
    """ffmpeg aus dem System, sonst das mitinstallierte aus imageio-ffmpeg."""
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def word_duration(word, speed):
    d = 0.26 + 0.034 * len(re.sub(r"\W", "", word))
    if word.endswith((".", "!", "?", ":")):
        d += 0.38
    elif word.endswith((",", ";")):
        d += 0.18
    return d / speed


def build_timeline(scenes, words_per_caption, speed):
    caps, scene_times, t = [], [], 0.0
    for s in scenes:
        start = t
        words = s["text"].split()
        for i in range(0, len(words), words_per_caption):
            chunk = words[i:i + words_per_caption]
            d = sum(word_duration(w, speed) for w in chunk)
            caps.append((t, t + d, " ".join(chunk)))
            t += d
        t += 0.15 / speed  # kurze Atempause zwischen Szenen
        scene_times.append((start, t))
    return caps, scene_times


def ts_ass(x):
    h, x = divmod(x, 3600); m, x = divmod(x, 60)
    return f"{int(h)}:{int(m):02d}:{x:05.2f}"


def ts_srt(x):
    ms = int(round(x * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def clean(txt):
    return txt.replace("{", "(").replace("}", ")").replace("\n", " ")


def write_ass(path, caps, scenes, scene_times, placeholders):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Poppins ExtraBold,138,&H0000F2FF,&H000000FF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,10,4,2,50,50,470,1
Style: Info,Poppins ExtraBold,40,&H00C8C8C8,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,8,90,90,220,1
Style: Num,Poppins ExtraBold,64,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,8,90,90,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    pop = r"{\fscx78\fscy78\t(0,90,\fscx106\fscy106)\t(90,170,\fscx100\fscy100)}"
    for a, b, txt in caps:
        ev.append(f"Dialogue: 2,{ts_ass(a)},{ts_ass(b)},Cap,,0,0,0,,{pop}{clean(txt)}")
    for i, ((a, b), s) in enumerate(zip(scene_times, scenes)):
        if placeholders[i]:
            ev.append(f"Dialogue: 0,{ts_ass(a)},{ts_ass(b)},Num,,0,0,0,,SZENE {i + 1}")
            ev.append(f"Dialogue: 0,{ts_ass(a)},{ts_ass(b)},Info,,0,0,0,,{clean(s.get('prompt', ''))}")
    open(path, "w", encoding="utf-8").write(head + "\n".join(ev) + "\n")


def write_srt(path, caps):
    with open(path, "w", encoding="utf-8") as f:
        for i, (a, b, txt) in enumerate(caps, 1):
            f.write(f"{i}\n{ts_srt(a)} --> {ts_srt(b)}\n{txt}\n\n")


def run(cmd, cwd=None):
    subprocess.run(cmd, check=True, cwd=cwd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("--words", type=int, default=1, help="Woerter pro Einblendung (Vorlage: 1)")
    ap.add_argument("--speed", type=float, default=None)
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--clips", help="Ordner mit 01.mp4, 02.mp4, ... statt der Clips aus dem Skript")
    a = ap.parse_args()

    data = json.load(open(a.script, encoding="utf-8"))
    scenes = data["scenes"]
    a.speed = a.speed or data.get("tempo", 1.0)
    base = os.path.splitext(os.path.basename(a.script))[0]
    a.out = os.path.abspath(a.out)
    os.makedirs(a.out, exist_ok=True)
    script_dir = os.path.dirname(os.path.abspath(a.script))

    caps, scene_times = build_timeline(scenes, a.words, a.speed)
    total = scene_times[-1][1] + 0.6
    if a.clips:
        for i, s in enumerate(scenes, 1):
            s["clip"] = os.path.join(os.path.abspath(a.clips), f"{i:02d}.mp4")
    clips = [os.path.join(script_dir, s["clip"]) if s.get("clip") else None for s in scenes]
    placeholders = [c is None or not os.path.exists(c) for c in clips]

    ass = os.path.join(a.out, base + ".ass")
    write_ass(ass, caps, scenes, scene_times, placeholders)
    write_srt(os.path.join(a.out, base + ".srt"), caps)

    with tempfile.TemporaryDirectory() as tmp:
        segs = []
        palette = ["0x141a33", "0x1d1433", "0x14302a", "0x33201a", "0x1a2633"]
        for i, ((st, en), clip) in enumerate(zip(scene_times, clips)):
            dur = (en - st) + (0.6 if i == len(scenes) - 1 else 0)
            seg = os.path.join(tmp, f"s{i:03d}.mp4")
            vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1"
            if not placeholders[i]:
                run([ffmpeg(), "-v", "error", "-y", "-stream_loop", "-1", "-i", clip, "-t", f"{dur:.3f}",
                     "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", seg])
            else:
                run([ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i",
                     f"color=c={palette[i % len(palette)]}:s={W}x{H}:r={FPS}:d={dur:.3f}",
                     "-vf", "vignette=PI/4", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", seg])
            segs.append(seg)
        lst = os.path.join(tmp, "list.txt")
        open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
        joined = os.path.join(tmp, "joined.mp4")
        run([ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
        out = os.path.join(a.out, base + ".mp4")
        part = os.path.join(a.out, "_teil_" + base + ".mp4")
        # relative Pfade: der Doppelpunkt in "C:" wuerde den Filter zerlegen
        fd = os.path.relpath(FONT_DIR, a.out).replace(os.sep, "/")
        run([ffmpeg(), "-v", "error", "-y", "-i", joined, "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
             "-vf", f"ass='{base}.ass':fontsdir='{fd}'", "-t", f"{total:.3f}", "-shortest",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", part], cwd=a.out)
        os.replace(part, out)
    n_ph = sum(placeholders)
    print(f"{out}  ({total:.1f}s, {len(caps)} Captions, {n_ph}/{len(scenes)} Szenen als Platzhalter)")


if __name__ == "__main__":
    main()
