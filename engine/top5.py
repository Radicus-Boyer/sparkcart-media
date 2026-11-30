"""TOP 5 MOMENTS preset (Nov 29, 2026): 1080x1920 countdown videos built from real clips.

usage:  python3 engine/top5.py episodes/top5/<episode>.json [--sheet] [--out DIR]

Layout (top to bottom): big title, ranked list (a line fills in when its clip starts), FACECAM zone (with the chat in its
corner when the source has one), GAMEPLAY zone, clip credit. A blurred copy of the clip fills the background.
Order is #1 first (best clip + reaction in the opening seconds), then 2..5. Every clip cut plays the user's cut sound
(Z:/claudeprojects/sound effects for claude/blurr audio for clip cuts.m4a, boosted: the file is very quiet).

Episode JSON ("preset": "top5"):
  title ("TOP 5 HARDEST\\nJYNXZI GD VERIFICATIONS"), file, slug, accent, voice ("narrator" = user's Chatterbox, default voice)
  entries: [{ "label": "Clutterfunk", "clip": "t5-j1.mp4", "start": 0, "len": 14,
              "face": [x, y, w, h], "game": [x, y, w, h], "chat": [x, y, w, h] | null     (fractions of the source frame)
              "credit": "Jynxzi", "vol": 1.0 }]
  end: { "say": "Which one is your favorite?", "big": "YOUR PICK?", "clip": asset, "start": s, "len": 5, "game": [...], "face": [...] }
"""
import argparse, hashlib, json, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art
from art import rgb
import tts

D = os.path.dirname(os.path.abspath(__file__)) + "/"
ROOT = os.path.dirname(D.rstrip("/")) + "/"
WORK, OUT = ROOT + "build/work/top5/", ROOT + "build/out/"
W, H, FPS, SR = 1080, 1920, 30, 44100
FONT, TITLE_FONT = "Lilita.ttf", "LuckiestGuy.ttf"
MF = D + "modern/fonts/"
SFX_FILE = r"Z:\claudeprojects\sound effects for claude\blurr audio for clip cuts.m4a"
FACE_Y, FACE_H = 540, 590
GAME_Y, GAME_H = 1150, 620
RANKCOL = ["#ffd400", "#ff9f1c", "#ff5a36", "#ff3d71", "#c04bff"]


def txt(s, size, fill, fname=TITLE_FONT, stroke=8, maxw=1000):
    return art.text_img(s, size, rgb(fill), fname, stroke, maxw)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
                       capture_output=True, text=True).stdout.strip().split(",")
    return int(r[0]), int(r[1])


def crop_expr(box, sw, sh):
    x, y, w, h = box
    cw, ch = max(2, int(sw * w) // 2 * 2), max(2, int(sh * h) // 2 * 2)
    return f"crop={cw}:{ch}:{int(sw * x)}:{int(sh * y)}", cw / ch


def geometry(e, sw, sh):
    """Where each layer lands on the 1080x1920 canvas (also used to draw frames in the overlay)."""
    face = e.get("face")
    g = {}
    if e.get("solo"):  # reaction-only source (no separate gameplay): one big box
        g["game"] = (0, FACE_Y, W, GAME_Y + GAME_H - FACE_Y)
        return g
    if face:
        _, a = crop_expr(face, sw, sh)
        fw = min(W, int(FACE_H * a))
        g["face"] = ((W - fw) // 2, FACE_Y, fw, FACE_H)
    _, a = crop_expr(e.get("game") or [0, 0, 1, 1], sw, sh)
    gw, gh = (W, int(W / a)) if W / a <= GAME_H else (int(GAME_H * a), GAME_H)
    g["game"] = ((W - gw) // 2, GAME_Y + (GAME_H - gh) // 2, gw, gh)
    if face and e.get("chat") and not e.get("solo"):
        _, ca = crop_expr(e["chat"], sw, sh)
        cw = min(int(g["face"][2] * 0.55), 380)
        ch = int(cw / ca)
        if ch > 300:
            ch, cw = 300, int(300 * ca)
        fx, fy, fw_, fh_ = g["face"]
        g["chat"] = (fx + fw_ - cw - 10, fy + fh_ - ch - 10, cw, ch)
    return g


def overlay_png(path, ep, idx, geo, credit, big=None):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    accent = ep.get("accent", "#ffd400")
    # title band
    d.rectangle([0, 0, W, 520], fill=(8, 8, 16, 150))
    lines = ep["title"].split("\n")
    sz = ep.get("title_size", 78)
    for i, ln in enumerate(lines):
        art.paste_center(im, txt(ln, sz, "#ffffff" if i % 2 == 0 else accent, TITLE_FONT, 9, 1020), W / 2, 62 + i * (sz + 10))
    # ranked list
    y0 = 62 + len(lines) * (sz + 10) + 24
    step = int((520 - y0) / 5)
    for k, en in enumerate(ep["entries"]):
        cy = y0 + step * k + step / 2
        num = txt(f"{k + 1}.", 52, RANKCOL[k], FONT, 5, 120)
        im.alpha_composite(num, (90, int(cy - num.height / 2)))
        if idx is not None and k <= idx:
            lab = txt(en["label"], 50, "#ffffff" if k == idx else "#c8c8d4", FONT, 5, 840)
            im.alpha_composite(lab, (170, int(cy - lab.height / 2)))
    # frames
    for key, col in (("face", accent), ("game", "#ffffff"), ("chat", "#77ccff")):
        if key in geo:
            x, y, w, h = geo[key]
            d.rectangle([x - 4, y - 4, x + w + 4, y + h + 4], outline=rgb(col) + (255,), width=4 if key != "chat" else 3)
    # rank badge
    if idx is not None and "face" in geo:
        fx, fy, _, _ = geo["face"]
        b = txt(f"#{idx + 1}", 92, RANKCOL[idx], TITLE_FONT, 10, 300)
        im.alpha_composite(b, (max(14, fx + 14), fy + 12))
    if credit:
        c = txt("clip: " + credit, 30, "#ffffff", FONT, 4, 960)
        art.paste_center(im, c, W / 2, 1792)
    if big:
        for i, ln in enumerate(big.split("\n")):
            art.paste_center(im, txt(ln, 118, "#ffffff", TITLE_FONT, 10, 1000), W / 2, GAME_Y + 170 + i * 130)
        art.paste_center(im, txt("SUBSCRIBE", 70, accent, TITLE_FONT, 8, 800), W / 2, GAME_Y + 470)
    im.save(path)


SUB_Y = 1140  # centre of the small gap between facecam (ends 1130) and gameplay (starts 1150)


def add_subs(e, out, parts, cur):
    """Subtitles: e['subs'] = [[t0, t1, 'TEXT'], ...] (seconds into the entry). Returns (extra ffmpeg inputs, last label)."""
    extra = []
    k = 2
    for i, (t0, t1, text) in enumerate(e.get("subs") or []):
        im = Image.new("RGBA", (W, 150), (0, 0, 0, 0))
        art.paste_center(im, txt(text.upper(), 66, "#ffffff", TITLE_FONT, 10, 1030), W / 2, 75)
        pth = out[:-4] + f"_sub{i}.png"
        im.save(pth)
        extra += ["-loop", "1", "-i", pth]
        nxt = f"[sb{i}]"
        parts.append(f"{cur}[{k}:v]overlay=0:{SUB_Y - 75}:enable='between(t,{t0},{t1})'{nxt}")
        cur = nxt
        k += 1
    return extra, cur


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        open("Z:/claudeprojects/roblox vids/top5_err.txt", "w", encoding="utf-8").write(r.stderr[-6000:])
        print("FFERR " + " ".join(r.stderr.split())[-600:] + " || clip=" + " ".join(a for a in cmd if "assets" in a).replace("\\", "/")[-90:], flush=True)
        sys.exit(1)


def fix_split(parts):
    """First part splits the source into 4 branches; drop the ones the layout doesn't use (unused pads make ffmpeg fail)."""
    rest = ";".join(parts[1:])
    used = [x for x in ("s1", "s2", "s3", "s4") if f"[{x}]" in rest]
    return f"[0:v]fps={FPS},split={len(used)}" + "".join(f"[{x}]" for x in used) + ";" + rest


def segment(ep, e, idx, out, big=None, sheet=None):
    clip = ROOT + "episodes/assets/" + e["clip"]
    sw, sh = probe(clip)
    geo = geometry(e, sw, sh)
    ov = out[:-4] + "_ov.png"
    overlay_png(ov, ep, idx, geo, e.get("credit"), big)
    n = round(e["len"] * FPS)
    parts = ["[0:v]fps=%d,split=4[s1][s2][s3][s4]" % FPS]
    gexpr, _ = crop_expr(e.get("game") or [0, 0, 1, 1], sw, sh)
    if e.get("solo"):
        gx, gy, gw, gh = geo["game"]
        parts.append(f"[s1]{gexpr},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=34:3,eq=brightness=-0.28[bg]")
        parts.append(f"[s3]{gexpr},scale={gw}:{gh}:force_original_aspect_ratio=increase,crop={gw}:{gh},setsar=1[gm]")
        parts.append(f"[bg][gm]overlay={gx}:{gy}[v2]")
        parts.append("[v2][1:v]overlay=0:0[vz]")
        extra, last = add_subs(e, out, parts, "[vz]")
        parts.append(f"{last}null[vo]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(e.get("start", 0)), "-i", clip, "-loop", "1", "-i", ov] + extra + ["-filter_complex", fix_split(parts), "-map", "[vo]"]
        if sheet:
            cmd += ["-ss", f"{e['len'] / 2:.2f}", "-frames:v", "1", sheet]
        else:
            cmd += ["-frames:v", str(n), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), out]
        run(cmd)
        return
    parts.append(f"[s1]{gexpr},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=34:3,eq=brightness=-0.28[bg]")
    cur = "[bg]"
    gx, gy, gw, gh = geo["game"]
    parts.append(f"[s3]{gexpr},scale={gw}:{gh},setsar=1[gm]")
    if "face" in geo:
        fexpr, _ = crop_expr(e["face"], sw, sh)
        fx, fy, fw, fh = geo["face"]
        parts.append(f"[s2]{fexpr},scale={fw}:{fh},setsar=1[fc]")
        parts.append(f"{cur}[fc]overlay={fx}:{fy}[v1]")
        cur = "[v1]"
    parts.append(f"{cur}[gm]overlay={gx}:{gy}[v2]")
    cur = "[v2]"
    if "chat" in geo:
        cexpr, _ = crop_expr(e["chat"], sw, sh)
        cx, cy, cw, ch = geo["chat"]
        parts.append(f"[s4]{cexpr},scale={cw}:{ch},setsar=1[ct]")
        parts.append(f"{cur}[ct]overlay={cx}:{cy}[v3]")
        cur = "[v3]"
    parts.append(f"{cur}[1:v]overlay=0:0[vz]")
    extra, last = add_subs(e, out, parts, "[vz]")
    parts.append(f"{last}null[vo]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(e.get("start", 0)), "-i", clip, "-loop", "1", "-i", ov] + extra + ["-filter_complex", fix_split(parts), "-map", "[vo]"]
    if sheet:
        cmd += ["-ss", f"{e['len'] / 2:.2f}", "-frames:v", "1", sheet]
    else:
        cmd += ["-frames:v", str(n), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), out]
    run(cmd)


def clip_audio(e, dur):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(e.get("start", 0)), "-t", f"{dur + 0.05:.3f}", "-i", ROOT + "episodes/assets/" + e["clip"],
                        "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    seg = np.frombuffer(r.stdout, np.float32).copy()
    if not len(seg):
        return seg
    rms = float(np.sqrt(np.mean(seg ** 2)))
    if rms > 1e-4:
        seg *= min(8.0, 0.14 / rms)
    seg = np.tanh(seg * 1.2) / 1.2 * e.get("vol", 1.0)
    f = min(len(seg) // 2, int(0.03 * SR))
    if f:
        seg[:f] *= np.linspace(0, 1, f)
        seg[-f:] *= np.linspace(1, 0, f)
    return seg


def cut_sound():
    """User's cut sound, peak-normalised (the file peaks near -37 dB). Falls back to a short synthesized swoosh."""
    if os.path.exists(SFX_FILE):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", SFX_FILE, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
        a = np.frombuffer(r.stdout, np.float32).copy()
        if len(a) and np.max(np.abs(a)) > 1e-6:
            return a / np.max(np.abs(a)) * 0.9
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    nz = np.random.default_rng(1).uniform(-1, 1, n) * np.exp(-t * 7) * np.sin(np.pi * np.clip(t / 0.5, 0, 1))
    return (nz * 0.5).astype(np.float32)


def render(ep, sheet=False):
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    ep.setdefault("voice", "narrator")
    slug = ep["slug"]
    ents = ep["entries"]
    # end card voice (question + subscribe line) first, so the end segment fits it
    endv = None
    en = ep.get("end")
    if en and not sheet:
        key = hashlib.md5((en["say"] + ep["voice"]).encode()).hexdigest()
        fn = WORK + key + ".npy"
        if os.path.exists(fn):
            a, sr = np.load(fn), 24000
        else:
            a, sr = tts.say(en["say"], ep["voice"], ep.get("speed", 1.05), ep.get("pron"))
            np.save(fn, a)
        endv = np.interp(np.linspace(0, len(a) - 1, int(len(a) * SR / sr)), np.arange(len(a)), a).astype(np.float32)
        en["len"] = max(en.get("len", 4.0), len(endv) / SR + 0.9)
    segs, sheets = [], []
    starts, t = [], 0.0
    for i, e in enumerate(ents):
        starts.append(t)
        out = WORK + f"{slug}_{i}.mp4"
        sh = WORK + f"{slug}_{i}_sheet.png" if sheet else None
        segment(ep, e, i, out, sheet=sh)
        segs.append(out)
        sheets.append(sh)
        t += e["len"]
        print(f"  #{i + 1} {e['label']}", flush=True)
    if en:
        starts.append(t)
        e2 = dict(en)
        e2.setdefault("face", ents[0].get("face"))
        e2.setdefault("chat", ents[0].get("chat"))
        out = WORK + f"{slug}_end.mp4"
        sh = WORK + f"{slug}_end_sheet.png" if sheet else None
        segment(ep, e2, None, out, big=en.get("big", "YOUR PICK?"), sheet=sh)
        segs.append(out)
        sheets.append(sh)
        t += en["len"]
    END = t
    if sheet:
        ims = [Image.open(p).convert("RGB").resize((270, 480)) for p in sheets]
        s = Image.new("RGB", (270 * len(ims), 480))
        for k, im in enumerate(ims):
            s.paste(im, (270 * k, 0))
        s.save(WORK + f"sheet_{slug}.png")
        print("sheet", WORK + f"sheet_{slug}.png")
        return
    lst = WORK + f"{slug}_list.txt"
    with open(lst, "w") as f:
        for p in segs:
            f.write(f"file '{p}'\n")
    vid = WORK + f"{slug}_video.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid], check=True)
    # audio: clip sound per entry, the cut sound at every cut, end-card voice
    N = int((END + 1) * SR)
    mix = np.zeros(N, np.float32)
    for i, e in enumerate(ents):
        seg = clip_audio(e, e["len"])
        p = int(starts[i] * SR)
        mix[p:p + len(seg)] += seg[: N - p]
    if en:
        seg = clip_audio(en, en["len"]) * 0.25
        p = int(starts[-1] * SR)
        mix[p:p + len(seg)] += seg[: N - p]
        q = p + int(0.25 * SR)
        v = endv / (np.max(np.abs(endv)) or 1) * 0.95
        mix[q:q + len(v)] += v[: N - q]
    sfx = cut_sound() * ep.get("sfx_vol", 0.7)
    for s0 in starts[1:]:
        p = int(max(0, s0 - 0.08) * SR)
        mix[p:p + len(sfx)] += sfx[: N - p]
    mix = np.tanh(mix * 1.1) / 1.1
    mix = mix / max(np.max(np.abs(mix)), 1e-6) * 0.95
    wav = WORK + f"{slug}_mix.wav"
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix[: int(END * SR)] * 32767).astype(np.int16).tobytes())
    final = OUT + ep["file"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", final], check=True)
    for p in segs:
        os.remove(p)
    print("done", final, f"{END:.1f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.out:
        OUT = os.path.abspath(a.out) + "/"
    e = json.load(open(a.episode))
    e.setdefault("slug", os.path.splitext(os.path.basename(a.episode))[0])
    try:
        render(e, a.sheet)
    except BaseException:
        import traceback
        open("Z:/claudeprojects/roblox vids/top5_trace.txt", "w", encoding="utf-8").write(traceback.format_exc()[-4000:])
        raise
