#!/usr/bin/env python3
"""Reels for the 7 AM / 7 PM slots (replaces the photo quote there).

Morning = 30 Din Discipline Challenge (Day 1, 2, 3 ... in order).
Evening = Ek Kahani Ek Seekh / 3 Rules, alternating.
Voice alternates every reel: male, female, male, female ...
Content lives in reel_bank.json next to this file. The video is rendered
in the GitHub runner (Pillow slides + edge-tts Hindi voice + ffmpeg),
committed to generated/ so Instagram/Threads can fetch it from the
public repo, and uploaded as bytes to the Facebook Page reel endpoint.
"""
import datetime
import hashlib
import json
import os
import random
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK_FILE = Path(__file__).resolve().parent / "reel_bank.json"
GENERATED_DIR = ROOT / "generated"
W, H = 1080, 1920
VOICES = {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"}
COLORS = [((10, 25, 47), (0, 90, 110)), ((45, 10, 60), (110, 30, 80)),
          ((8, 45, 35), (0, 110, 80)), ((55, 30, 5), (150, 80, 10)),
          ((40, 8, 20), (120, 30, 50)), ((12, 35, 60), (30, 80, 140))]
FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_CANDIDATES_REG = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def ist_now():
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)


def is_reel_slot():
    """7 AM and 7 PM IST slots become reels; FORCE_REEL=true for a test."""
    if os.environ.get("FORCE_REEL") == "true":
        return True
    return ist_now().hour in (7, 19)


def load_bank():
    return json.loads(BANK_FILE.read_text(encoding="utf-8"))


def voice_segments(item, slide_count):
    """Per-slide voice lines so content and voice stay in sync."""
    segs = item.get("voice_segments")
    if segs and len(segs) == slide_count:
        segs = list(segs)
        if item.get("punch_hindi"):
            segs[0] = item["punch_hindi"] + " " + segs[0]
        return segs
    import re
    sents = [x for x in re.split(r"(?<=[।.?])\s+",
             item["voice_hindi"].strip()) if x]
    groups, per = [], len(sents) / slide_count
    for i in range(slide_count):
        part = sents[int(i * per):int((i + 1) * per)] or [sents[-1]]
        groups.append(" ".join(part))
    return groups


# Ordinal day names (pehla, dusra, teesra...) as pk wants them read
DIN_ORDINAL = ["Pehla", "Dusra", "Teesra", "Chautha", "Paanchva",
               "Chhatha", "Saatva", "Aathva", "Nauva", "Dasva",
               "Gyarahva", "Barahva", "Terahva", "Chaudahva",
               "Pandrahva", "Solahva", "Satrahva", "Atharahva",
               "Unneesva", "Beesva", "Ikkeesva", "Baaeesva",
               "Teeesva", "Chaubeesva", "Pachcheesva", "Chhabbeesva",
               "Sattaaeesva", "Athaaeesva", "Unteesva", "Teesva"]
DIN_OBLIQUE = ["Pehle", "Dusre", "Teesre", "Chauthe", "Paanchve",
               "Chhathe", "Saatve", "Aathve", "Nauve", "Dasve",
               "Gyarahve", "Barahve", "Terahve", "Chaudahve",
               "Pandrahve", "Solahve", "Satrahve", "Atharahve",
               "Unneesve", "Beesve", "Ikkeesve", "Baaeesve",
               "Teeesve", "Chaubeesve", "Pachcheesve", "Chhabbeesve",
               "Sattaaeesve", "Athaaeesve", "Unteesve", "Teesve"]


def pick_reel(state):
    """Next reel from state counters. Returns (kind, item, slides, caption)."""
    bank = load_bank()
    reels = state.get("reels") or {}
    total = reels.get("total", 0)
    voice = "male" if total % 2 == 0 else "female"
    evening = ist_now().hour == 19 and os.environ.get("FORCE_REEL") != "true"
    if not evening:
        day = reels.get("challenge_day", 0)  # next day index (0-based)
        item = bank["challenges"][day % len(bank["challenges"])]
        din = DIN_ORDINAL[item["day"] - 1].upper()
        slides = [
            ("30 DIN DISCIPLINE\nCHALLENGE", f"{din} DIN",
             item["title"] + ("\n\n" + item["punch_roman"]
                              if item.get("punch_roman") else "")),
            ("AAJ KA CHALLENGE", "", item["task_roman"]),
            (f"{din} DIN", "", item["question_roman"] +
             (f"\n\n{DIN_OBLIQUE[item['day']]} din ke liye\n"
              "taiyaar ho? Comment me YES likho"
              if item["day"] < 30 else
              "\n\nTeesva din pura! Comment me batao,\nsabse bada badlav kya aaya?")),
        ]
        caption = (f"30 Din Discipline Challenge — Day {item['day']}\n"
                   f"{item['task_roman']}\n{item['question_roman']}\n\n"
                   "#Discipline #Motivation #HindiQuotes #DailyChallenge")
        return "challenge", item, slides, caption, voice, voice_segments(item, len(slides)), None
    evening_count = reels.get("evening", 0)
    if evening_count % 2 == 0:
        idx = reels.get("kahani", 0)
        item = bank["kahaniyan"][idx % len(bank["kahaniyan"])]
        slides = [(k, "", b) for k, b in item["slides"]]
        if item.get("punch_roman"):
            k, a, b = slides[0]
            slides[0] = (k, a, b + "\n\n" + item["punch_roman"])
        caption = (f"Ek Kahani, Ek Seekh\n{item['caption_roman']}\n\n"
                   "#Kahani #Motivation #HindiQuotes #Seekh")
        scenes = item.get("scene_images") or []
        bgs = None
        if scenes:
            here = Path(__file__).resolve().parent
            bgs = [here / scenes[min(len(scenes) - 1,
                                     i * len(scenes) // len(slides))]
                   for i in range(len(slides))]
        return "kahani", item, slides, caption, voice, voice_segments(item, len(slides)), bgs
    idx = reels.get("rules", 0)
    item = bank["rules"][idx % len(bank["rules"])]
    slides = [(item["title"].upper(), "3 Rules",
               item.get("punch_roman") or "Jo koi nahi batata")]
    for i, rule in enumerate(item["items_roman"], 1):
        slides.append((f"RULE {i}", "", rule))
    slides.append(("YAAD RAKHO", "", item["question_roman"]))
    caption = (f"{item['title']} — 3 Rules\n{item['question_roman']}\n\n"
               "#Success #Discipline #Motivation #HindiQuotes")
    return "rules", item, slides, caption, voice, voice_segments(item, len(slides)), None


# ------------------------------------------------------------------ render
def _font(candidates, size):
    from PIL import ImageFont
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _center(draw, text, font, y, fill, spacing=18, stroke=0):
    from PIL import ImageFont
    while font.size > 30:
        widest = max((draw.textbbox((0, 0), ln, font=font)[2]
                      for ln in text.split("\n") if ln), default=0)
        if widest <= 900:
            break
        font = ImageFont.truetype(font.path, font.size - 4)
    for line in text.split("\n"):
        if not line:
            y += font.size // 2
            continue
        box = draw.textbbox((0, 0), line, font=font)
        draw.text((W / 2 - (box[2] - box[0]) / 2, y), line, font=font, fill=fill)
        y += font.size + spacing
    return y


def make_slide(path, index, total, kicker, accent, body, seed, bg=None):
    from PIL import Image, ImageDraw
    if bg and not Path(bg).exists() and Path(str(bg) + ".b64").exists():
        import base64
        Path(bg).write_bytes(base64.b64decode(
            Path(str(bg) + ".b64").read_text()))
    if bg and Path(bg).exists():
        img = Image.open(bg).convert("RGB").resize((W, H))
        shade = Image.new("L", (1, H), 0)
        for y in range(H):
            shade.putpixel((0, y), int(215 * max(0.0, (y / H - 0.42) / 0.58)))
        black = Image.new("RGB", (W, H), (10, 8, 18))
        img = Image.composite(black, img, shade.resize((W, H)))
        draw = ImageDraw.Draw(img, "RGBA")
        _center(draw, kicker, _font(FONT_CANDIDATES_BOLD, 60), 150,
                (255, 209, 102), stroke=3)
        if accent:
            _center(draw, accent, _font(FONT_CANDIDATES_BOLD, 84), 300,
                    (255, 255, 255), stroke=3)
        _center(draw, body, _font(FONT_CANDIDATES_BOLD, 68), 1240,
                (255, 255, 255), spacing=22, stroke=3)
        _center(draw, "Motivational Quotes  •  Har din, ek nayi soch",
                _font(FONT_CANDIDATES_REG, 40), H - 240,
                (255, 255, 255, 230), stroke=2)
        for j in range(total):
            cx = W / 2 + (j - (total - 1) / 2) * 44
            fill = (255, 209, 102, 255) if j == index else (255, 255, 255, 110)
            draw.ellipse([cx - 11, H - 160, cx + 11, H - 138], fill=fill)
        img.save(path)
        return
    top, bottom = COLORS[index % len(COLORS)]
    grad = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / H
        grad.putpixel((0, y), tuple(int(top[j] + (bottom[j] - top[j]) * t)
                                     for j in range(3)))
    img = grad.resize((W, H))
    draw = ImageDraw.Draw(img, "RGBA")
    random.seed(seed + index)
    for _ in range(140):
        x, y, r = random.randint(0, W), random.randint(0, H), random.randint(1, 3)
        draw.ellipse([x, y, x + r, y + r],
                     fill=(255, 255, 255, random.randint(60, 180)))
    draw.rounded_rectangle([60, 90, W - 60, H - 90], radius=48,
                           outline=(255, 255, 255, 160), width=3)
    y = _center(draw, kicker, _font(FONT_CANDIDATES_BOLD, 64), 280,
                (255, 209, 102))
    if accent:
        _center(draw, accent, _font(FONT_CANDIDATES_BOLD, 96), y + 30,
                (255, 255, 255))
    _center(draw, body, _font(FONT_CANDIDATES_BOLD, 72), 840,
            (255, 255, 255), spacing=24)
    _center(draw, "Motivational Quotes  •  Har din, ek nayi soch",
            _font(FONT_CANDIDATES_REG, 40), H - 240, (255, 255, 255, 220))
    for j in range(total):
        cx = W / 2 + (j - (total - 1) / 2) * 44
        fill = (255, 209, 102, 255) if j == index else (255, 255, 255, 90)
        draw.ellipse([cx - 11, H - 160, cx + 11, H - 138], fill=fill)
    img.save(path)


def synth_voice(text_hindi, voice, out_mp3):
    """Hindi voice via edge-tts. REEL_VOICE_FILE overrides (local tests)."""
    override = os.environ.get("REEL_VOICE_FILE")
    if override:
        Path(out_mp3).write_bytes(Path(override).read_bytes())
        return
    txt = Path(str(out_mp3) + ".txt")
    txt.write_text(text_hindi, encoding="utf-8")
    subprocess.run(["edge-tts", "--voice", VOICES[voice],
                    "--file", str(txt), "--write-media", str(out_mp3)],
                   check=True, capture_output=True, text=True, timeout=180)
    txt.unlink(missing_ok=True)


def media_duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)], text=True)
    return float(json.loads(out)["format"]["duration"])


def render_video(slides, segments, voice, out_mp4, seed, bgs=None):
    """One voice segment per slide: a slide stays exactly as long as
    its own voice line (plus a short pause), so the content on screen
    and the voice always match."""
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    work = GENERATED_DIR / f".reel-work-{seed}"
    work.mkdir(exist_ok=True)
    try:
        seg_files, slide_durs = [], []
        for i, seg_text in enumerate(segments):
            seg_mp3 = work / f"seg-{i + 1}.mp3"
            synth_voice(seg_text, voice, seg_mp3)
            seg_files.append(seg_mp3)
            slide_durs.append(media_duration(seg_mp3) + 0.45)
        total = sum(slide_durs) + 0.6
        inputs = []
        for i, (kicker, accent, body) in enumerate(slides):
            slide = work / f"slide-{i + 1}.png"
            make_slide(slide, i, len(slides), kicker, accent, body, seed,
                       bg=(bgs[i] if bgs else None))
            inputs += ["-loop", "1", "-t", f"{slide_durs[i] + 0.6:.2f}",
                       "-i", str(slide)]
        for seg_mp3 in seg_files:
            inputs += ["-i", str(seg_mp3)]
        fc, prev, boundary = [], "[0]", 0.0
        for i in range(1, len(slides)):
            boundary += slide_durs[i - 1]
            label = f"[x{i}]" if i < len(slides) - 1 else "[vraw]"
            fc.append(f"{prev}[{i}]xfade=transition=fade:duration=0.5:"
                      f"offset={boundary - 0.25:.2f}{label}")
            prev = label
        if len(slides) == 1:
            fc.append("[0]null[vraw]")
        fc.append("[vraw]format=yuv420p[v]")
        # Each voice segment padded to its slide length, then joined,
        # so segment i starts exactly when slide i appears.
        base = len(slides)
        for i in range(len(seg_files)):
            fc.append(f"[{base + i}]apad=whole_dur={slide_durs[i]:.2f},"
                      f"atrim=0:{slide_durs[i]:.2f}[a{i}]")
        joined = "".join(f"[a{i}]" for i in range(len(seg_files)))
        fc.append(f"{joined}concat=n={len(seg_files)}:v=0:a=1,"
                  f"adelay=200|200[voice]")
        fc.append(f"aevalsrc=0.018*sin(2*PI*261.63*t)+0.014*sin(2*PI*392*t)"
                  f":s=44100:d={total:.2f},afade=t=in:st=0:d=1,"
                  f"afade=t=out:st={total - 1.5:.2f}:d=1.5[bed]")
        fc.append("[voice][bed]amix=inputs=2:duration=longest:"
                  "dropout_transition=0[a]")
        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc),
             "-map", "[v]", "-map", "[a]", "-r", "30",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
             "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
             "-t", f"{total:.2f}", str(out_mp4)],
            check=True, capture_output=True, text=True, timeout=600)
        return total
    finally:
        for f in work.iterdir():
            f.unlink(missing_ok=True)
        work.rmdir()


def prepare(state):
    """Build the reel video; returns pending dict for post_quote."""
    kind, item, slides, caption, voice, segments, bgs = pick_reel(state)
    reels = state.get("reels") or {}
    total = reels.get("total", 0)
    digest = hashlib.sha1(
        f"reel-{total}-{kind}-{item.get('day', item.get('title', ''))}"
        .encode()).hexdigest()[:16]
    video = GENERATED_DIR / f"reel-{digest}.mp4"
    duration = render_video(slides, segments, voice, video, bgs=bgs,
                            seed=total * 17 + 7)
    title = (f"Day {item['day']}: {item['title']}" if kind == "challenge"
             else item["title"])
    print(f"Reel taiyaar: {kind} '{title}' voice={voice} "
          f"{duration:.0f}s -> {video.name}")
    return {
        "count": state["count"], "style": "reel", "format": "reel",
        "text": title, "caption": caption, "hash": digest,
        "reel_kind": kind, "reel_voice": voice,
        "image_path": str(video.relative_to(ROOT)),
        "video_path": str(video.relative_to(ROOT)),
    }


def advance_state(state, pending):
    reels = dict(state.get("reels") or {})
    reels["total"] = reels.get("total", 0) + 1
    if pending["reel_kind"] == "challenge":
        reels["challenge_day"] = reels.get("challenge_day", 0) + 1
    else:
        reels["evening"] = reels.get("evening", 0) + 1
        key = "kahani" if pending["reel_kind"] == "kahani" else "rules"
        reels[key] = reels.get(key, 0) + 1
    state["reels"] = reels


# ----------------------------------------------------------------- publish
def _poll(check, tries=30, wait=10):
    for _ in range(tries):
        status = check()
        if status == "FINISHED":
            return True
        if status in ("ERROR", "EXPIRED"):
            return False
        time.sleep(wait)
    return False


def publish(pending, helpers):
    """Post the reel to Threads + Instagram + Facebook. Each platform is
    tried once; a failure is logged in pending, never retried blindly."""
    api_post, api_get = helpers["api_post"], helpers["api_get"]
    graph_post, graph_get = helpers["graph_post"], helpers["graph_get"]
    repo = os.environ["GITHUB_REPOSITORY"]
    branch = os.environ.get("GITHUB_REF_NAME", "main")
    video_url = (f"https://raw.githubusercontent.com/{repo}/{branch}/"
                 f"{pending['video_path']}")
    caption = pending["caption"]
    done = []

    # Threads (video container)
    try:
        token = helpers["load_token"]()
        user_id = os.environ.get("THREADS_USER_ID")
        if not user_id:
            user_id = api_get("/me", {"fields": "id,username",
                                      "access_token": token})["id"]
        container = api_post(f"/{user_id}/threads", {
            "access_token": token, "media_type": "VIDEO",
            "video_url": video_url, "text": caption})
        cid = container["id"]
        ok = _poll(lambda: api_get(
            f"/{cid}", {"fields": "status,error_message",
                        "access_token": token}).get("status"))
        if not ok:
            raise RuntimeError("Threads video container FINISHED nahi hua")
        published = api_post(f"/{user_id}/threads_publish",
                             {"access_token": token, "creation_id": cid})
        pending["post_id"] = published["id"]
        done.append("Threads")
        print(f"Threads reel ho gaya: {published['id']}")
    except Exception as e:  # noqa: BLE001
        pending["threads_error"] = str(e)[:300]
        print(f"Threads reel fail: {e}")

    meta = helpers["load_meta"]()
    if not meta:
        print("Facebook/Instagram setup nahi hai, sirf Threads reel gaya.")
        if not done:
            raise RuntimeError("Reel kisi platform par nahi gaya")
        return

    # Instagram reel
    if meta.get("ig_user_id"):
        token = meta.get("user_token") or meta["page_token"]
        try:
            container = graph_post(f"/{meta['ig_user_id']}/media", {
                "media_type": "REELS", "video_url": video_url,
                "caption": caption, "share_to_feed": "true",
                "access_token": token})
            cid = container["id"]
            ok = _poll(lambda: graph_get(
                f"/{cid}", {"fields": "status_code",
                            "access_token": token}).get("status_code"))
            if not ok:
                raise RuntimeError("IG reel container FINISHED nahi hua")
            published = graph_post(
                f"/{meta['ig_user_id']}/media_publish",
                {"creation_id": cid, "access_token": token})
            pending["ig_post_id"] = published["id"]
            done.append("Instagram")
            print(f"Instagram reel ho gaya: {published['id']}")
        except Exception as e:  # noqa: BLE001
            pending["ig_error"] = str(e)[:300]
            print(f"Instagram reel fail: {e}")

    # Facebook Page reel (start -> upload bytes -> finish)
    try:
        page_token = meta["page_token"]
        start = graph_post(f"/{meta['page_id']}/video_reels", {
            "upload_phase": "start", "access_token": page_token})
        video_id, upload_url = start["video_id"], start["upload_url"]
        data = (ROOT / pending["video_path"]).read_bytes()
        req = urllib.request.Request(upload_url, data=data, method="POST",
                                     headers={
                                         "Authorization": f"OAuth {page_token}",
                                         "offset": "0",
                                         "file_size": str(len(data))})
        with urllib.request.urlopen(req, timeout=300) as resp:
            resp.read()
        graph_post(f"/{meta['page_id']}/video_reels", {
            "upload_phase": "finish", "video_id": video_id,
            "video_state": "PUBLISHED", "description": caption,
            "access_token": page_token})
        pending["fb_post_id"] = video_id
        done.append("Facebook")
        print(f"Facebook reel ho gaya: {video_id}")
    except Exception as e:  # noqa: BLE001
        pending["fb_error"] = str(e)[:300]
        print(f"Facebook reel fail: {e}")

    if not done:
        raise RuntimeError("Reel kisi platform par nahi gaya")
    print("Reel gaya:", ", ".join(done))
