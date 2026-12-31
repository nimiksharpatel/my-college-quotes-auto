#!/usr/bin/env python3
"""Motivational quote poster (every 2 hours) for Threads (GitHub Actions).

Flow (orchestrated by .github/workflows/post-quote.yml):
  prepare  -> pick next unique quote (Hindi / English / Hinglish rotation),
              alternate photo card / text, write state/pending.json and,
              for photo posts, generated/<hash>.jpg
  publish  -> create Threads media container + publish it (official API)
  finalize -> mark the quote as used in state/state.json (committed back)

Token handling: the initial long-lived token lives in the GitHub secret
THREADS_ACCESS_TOKEN. The weekly refresh workflow stores the refreshed
token encrypted in state/token.enc (key derived from the
TOKEN_ENCRYPTION_KEY secret), so posting stays automatic past 60 days.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
import random
import sys
import textwrap
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "state" / "state.json"
PENDING_FILE = ROOT / "state" / "pending.json"
TOKEN_ENC_FILE = ROOT / "state" / "token.enc"
GENERATED_DIR = ROOT / "generated"
API = "https://graph.threads.com/v1.0"
GRAPH = "https://graph.facebook.com/v26.0"
META_FILE = ROOT / "state" / "meta.json"
# Public Page id (not a secret). /me/accounts can return empty for Pages
# managed through a business portfolio, so setup falls back to fetching
# this Page directly. META_PAGE_ID env overrides it.
DEFAULT_PAGE_ID = "1599543149905486"

# ---------------------------------------------------------------- quotes
# Original lines built from opening/closing banks: 24 x 24 per style =
# 576 unique quotes per style, 1728 total before any repeat is possible.
BANKS = {
    "hindi": {
        "open": [
            "तैयार महसूस होने से पहले शुरुआत करो",
            "थकना ठीक है, रुकना नहीं",
            "अपने डर से बड़ा अपना सपना रखो",
            "धीरे चलो, पर दिशा सही रखो",
            "आज का छोटा कदम कल की बड़ी जीत है",
            "मुश्किल वक़्त तुम्हें तोड़ने नहीं, तराशने आता है",
            "खुद से किया वादा सबसे बड़ा वादा है",
            "लोग क्या कहेंगे, यह सोच सपने खा जाती है",
            "गिरना कहानी का हिस्सा है, उठना कहानी का मोड़",
            "समय सबको मिलता है, फ़र्क़ इस्तेमाल का है",
            "अनुशासन वह है जो मूड न होने पर भी काम करवाए",
            "अपनी तुलना कल वाले खुद से करो",
            "सपने बड़े रखो, मेहनत उससे भी बड़ी",
            "हार मानने से पहले एक कोशिश और करो",
            "चुपचाप मेहनत करो, सफलता शोर मचाएगी",
            "रास्ता कठिन है तो मंज़िल भी खास होगी",
            "खुद पर यकीन रखो, आधी जीत वहीं से शुरू होती है",
            "गलती सीखने का सबूत है, रुक जाना हार का",
            "जो आज मुश्किल है, कल वही तुम्हारी ताक़त बनेगा",
            "मौके का इंतज़ार मत करो, मौका बनाओ",
            "मन की शांति भी एक तरह की जीत है",
            "हर सुबह एक नया मौका लेकर आती है",
            "अपनी कहानी खुद लिखो, कलम किसी और को मत दो",
            "धैर्य रखो, बीज भी समय लेकर पेड़ बनता है",
        ],
        "close": [
            "रास्ता चलते-चलते साफ़ होता है।",
            "कल का तुम आज के तुम को धन्यवाद कहेगा।",
            "छोटी प्रगति भी प्रगति है।",
            "तुम सोच से ज़्यादा मज़बूत हो।",
            "बस एक कदम और।",
            "मेहनत कभी बेकार नहीं जाती।",
            "तुम्हारा समय आ रहा है।",
            "हार वही मानता है जो कोशिश छोड़ देता है।",
            "आज ही वह दिन है।",
            "विश्वास रखो, प्रक्रिया पर भरोसा करो।",
            "तुम्हारी कहानी अभी बाकी है।",
            "धीरे-धीरे ही सही, आगे बढ़ते रहो।",
            "हर दिन एक नई शुरुआत है।",
            "तुम कर सकते हो, बस शुरू करो।",
            "मंज़िल उन्हीं को मिलती है जो चलते रहते हैं।",
            "अपने आप को कम मत आँको।",
            "कोशिश करने वालों की कभी हार नहीं होती।",
            "आज की मेहनत कल की पहचान बनेगी।",
            "रुकना विकल्प नहीं है।",
            "तुम्हारे सपने तुम्हारा इंतज़ार कर रहे हैं।",
            "एक दिन यह सब सार्थक लगेगा।",
            "हिम्मत रखो, सुबह ज़रूर होगी।",
            "तुम्हारी गति ही तुम्हारी जीत है।",
            "खुद को साबित करने का यही समय है।",
        ],
        "tags": ["#प्रेरणा #Motivation #DailyQuotes", "#HindiQuotes #Soch #Zindagi", "#प्रेरणादायक #Mindset #Quotes"],
        "label": "DAILY MOTIVATION",
    },
    "english": {
        "open": [
            "Start before you feel ready",
            "Protect your focus like it is money",
            "Discipline beats motivation on hard days",
            "Small progress is still progress",
            "Your future self is watching you today",
            "Slow progress beats no progress",
            "Doubt kills more dreams than failure ever will",
            "Make your habits stronger than your excuses",
            "Grow through what you go through",
            "Consistency turns average into excellent",
            "You do not need permission to begin",
            "Hard days build strong people",
            "Focus on the step in front of you, not the whole staircase",
            "Your only competition is who you were yesterday",
            "Dreams stay dreams without daily action",
            "Be patient with results and impatient with effort",
            "Failure is data, not a verdict",
            "Quiet work makes loud results",
            "Courage is starting with shaking hands",
            "Time will pass anyway, build something with it",
            "Rest if you must, but do not quit",
            "Great things take time, keep going",
            "Turn your pain into fuel",
            "Believe in the person you are becoming",
        ],
        "close": [
            "Momentum will teach you the rest.",
            "Small wins compound quietly.",
            "One honest day at a time.",
            "Your time is coming.",
            "Keep showing up.",
            "Done beats perfect.",
            "Trust the process.",
            "You are closer than you think.",
            "Every expert was once a beginner.",
            "Make today count.",
            "Strength grows in the struggle.",
            "Your story is not finished yet.",
            "Progress, not perfection.",
            "The best time to start is now.",
            "You have survived every hard day so far.",
            "Let your results make the noise.",
            "A year from now you will wish you had started today.",
            "Keep your head up and your standards higher.",
            "What you repeat, you become.",
            "Hard work always finds its moment.",
            "Stay hungry, stay humble.",
            "Your effort today is tomorrow's evidence.",
            "Winners keep going when it gets boring.",
            "You owe it to yourself to try.",
        ],
        "tags": ["#Motivation #Mindset #DailyQuotes", "#KeepGoing #Discipline #Success", "#PositiveVibes #Growth #Quotes"],
        "label": "DAILY MOTIVATION",
    },
    "hinglish": {
        "open": [
            "Perfect time ka wait mat karo",
            "Mood ho ya na ho, kaam hona chahiye",
            "Log kya kahenge, ye sochna band karo",
            "Slow chalo, par rukna mat",
            "Apne sapne ko apne dar se bada rakho",
            "Aaj ki mehnat kal ki pehchan hai",
            "Thak gaye ho to rest lo, quit mat karo",
            "Khud par yakeen hi sabse badi taakat hai",
            "Chhota step bhi step hota hai",
            "Waqt sabko milta hai, use karna seekho",
            "Haar ke baad bhi maidan mat chhodo",
            "Apni race, apni speed",
            "Comparison khushi chura leta hai",
            "Sapne bade rakho, mehnat usse bhi badi",
            "Galti se daro mat, rukne se daro",
            "Jo aaj mushkil hai, kal wahi taakat banega",
            "Chup chaap mehnat karo, result shor karega",
            "Khud se kiya waada kabhi mat todo",
            "Subah ka pehla kadam kal ki jeet tay karta hai",
            "Mauka milega nahi, mauka banana padega",
            "Discipline hi asli motivation hai",
            "Kal se behtar bano, bas itna kaafi hai",
            "Apni kahani khud likho",
            "Girna part hai, uthna art hai",
        ],
        "close": [
            "Shuruaat hi aadha kaam hai.",
            "Kal wala tum aaj wale tum ko thank you bolega.",
            "Bas ek kadam aur.",
            "Tum soch se zyada strong ho.",
            "Mehnat kabhi waste nahi jaati.",
            "Tumhara time aa raha hai.",
            "Rukna option nahi hai.",
            "Aaj hi woh din hai.",
            "Process par bharosa rakho.",
            "Tumhari kahani abhi baaki hai.",
            "Dheere dheere hi sahi, aage badho.",
            "Har din ek naya chance hai.",
            "Tum kar sakte ho, bas shuru karo.",
            "Manzil unhi ko milti hai jo chalte rehte hain.",
            "Khud ko kam mat samjho.",
            "Koshish karne walon ki haar nahi hoti.",
            "Ek din ye sab worth it lagega.",
            "Himmat rakho, subah zaroor hogi.",
            "Apni speed hi apni jeet hai.",
            "Khud ko prove karne ka yahi time hai.",
            "Focus rakho, result khud aayega.",
            "Aaj ka din tumhara hai.",
            "Jeet unki hoti hai jo rukte nahi.",
            "Sapne tumhara wait kar rahe hain.",
        ],
        "tags": ["#Motivation #Hinglish #DailyQuotes", "#Mehnat #Soch #Zindagi", "#Attitude #Mindset #HindiQuotes"],
        "label": "DAILY MOTIVATION",
    },
}
STYLE_ORDER = ["hindi", "english", "hinglish"]


def quote_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def pick_quote(count, used):
    style = STYLE_ORDER[count % len(STYLE_ORDER)]
    bank = BANKS[style]
    rng = random.Random(10_000 + count)
    for _ in range(10_000):
        text = f"{rng.choice(bank['open'])} — {rng.choice(bank['close'])}"
        if quote_hash(text) not in used:
            return style, text
    raise RuntimeError("Quote pool exhausted for style " + style)


# ------------------------------------------------------------------ state
def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"count": 0, "used": [], "posts": []}


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


# ------------------------------------------------------------------ token
def _fernet():
    from cryptography.fernet import Fernet
    passphrase = os.environ["TOKEN_ENCRYPTION_KEY"].encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(passphrase).digest())
    return Fernet(key)


SKIP_FILE = ROOT / "state" / ".skip-finalize"


def token_available():
    if TOKEN_ENC_FILE.exists() and os.environ.get("TOKEN_ENCRYPTION_KEY"):
        return True
    return bool(os.environ.get("THREADS_ACCESS_TOKEN"))


def load_token():
    if TOKEN_ENC_FILE.exists() and os.environ.get("TOKEN_ENCRYPTION_KEY"):
        return _fernet().decrypt(TOKEN_ENC_FILE.read_bytes()).decode("utf-8")
    return os.environ["THREADS_ACCESS_TOKEN"]


def exchange_token():
    """One-time: swap a 1-hour token for a 60-day token, stored encrypted.

    Uses THREADS_SHORT_TOKEN + THREADS_APP_SECRET secrets. Delete the
    short-token secret after this runs once.
    """
    url = ("https://graph.threads.com/access_token?"
           + urllib.parse.urlencode({
               "grant_type": "th_exchange_token",
               "client_secret": os.environ["THREADS_APP_SECRET"],
               "access_token": os.environ["THREADS_SHORT_TOKEN"],
           }))
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    TOKEN_ENC_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_ENC_FILE.write_bytes(
        _fernet().encrypt(data["access_token"].encode("utf-8")))
    print(f"Long-lived token stored encrypted, "
          f"expires_in={data.get('expires_in')}s")


def refresh_token():
    if not token_available():
        print("SKIP: Threads token secret abhi set nahi hai, refresh skip.")
        return
    token = load_token()
    url = ("https://graph.threads.com/refresh_access_token?"
           + urllib.parse.urlencode(
               {"grant_type": "th_refresh_token", "access_token": token}))
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    new_token = data["access_token"]
    TOKEN_ENC_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_ENC_FILE.write_bytes(_fernet().encrypt(new_token.encode("utf-8")))
    print(f"Token refreshed, expires_in={data.get('expires_in')}s")


# ------------------------------------------------------------------- card
PALETTES = [
    ((24, 18, 74), (124, 58, 237)),
    ((4, 47, 46), (13, 148, 136)),
    ((69, 10, 10), (217, 119, 6)),
    ((12, 34, 64), (37, 99, 235)),
    ((59, 7, 100), (219, 39, 119)),
    ((20, 20, 20), (82, 82, 91)),
]
FONT_BOLD_LATIN = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_BOLD_DEVANAGARI = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
] + FONT_BOLD_LATIN
FONT_REGULAR_LATIN = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def find_font(candidates, size):
    from PIL import ImageFont
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def quote_font(text, size):
    # Devanagari font has no Latin glyphs and vice versa on some systems,
    # so pick by the quote's script. Label/footer are always Latin.
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return find_font(FONT_BOLD_DEVANAGARI, size)
    return find_font(FONT_BOLD_LATIN, size)


def make_card(text, label, seed, out_path):
    from PIL import Image, ImageDraw
    w, h = 1080, 1350
    top, bottom = PALETTES[seed % len(PALETTES)]
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        draw.line([(0, y), (w, y)],
                  fill=tuple(int(top[i] + (bottom[i] - top[i]) * t)
                             for i in range(3)))
    rng = random.Random(seed)
    for _ in range(90):  # soft stars/dots
        x, y, r = rng.randint(0, w), rng.randint(0, h), rng.randint(1, 3)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255))
    draw.rounded_rectangle([56, 56, w - 56, h - 56], radius=42,
                           outline=(255, 255, 255), width=3)
    label_font = find_font(FONT_BOLD_LATIN, 40)
    draw.text((w / 2, 190), f"-  {label}  -", font=label_font,
              fill=(255, 255, 255), anchor="mm")
    # Fit quote: shrink font until wrapped text fits the card.
    for size in (76, 68, 60, 54, 48, 42):
        font = quote_font(text, size)
        lines = []
        for part in text.split(" — "):
            lines += textwrap.wrap(part, width=max(14, int(880 / (size * 0.52))))
            lines.append("")
        lines = lines[:-1]
        line_h = int(size * 1.35)
        if len(lines) * line_h <= 720:
            break
    y = h / 2 - (len(lines) * line_h) / 2
    for line in lines:
        if line:
            draw.text((w / 2, y + line_h / 2), line, font=font,
                      fill=(255, 255, 255), anchor="mm")
        y += line_h
    draw.line([(w / 2 - 70, h - 300), (w / 2 + 70, h - 300)],
              fill=(251, 191, 36), width=6)
    footer_font = find_font(FONT_REGULAR_LATIN, 36)
    draw.text((w / 2, h - 210), "Har post, ek nayi soch.",
              font=footer_font, fill=(255, 255, 255), anchor="mm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=90)


# ------------------------------------------------------------------- api
def api_post(path, params):
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(f"{API}{path}", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Threads API {path} failed {e.code}: {body}") from e


def api_get(path, params):
    url = f"{API}{path}?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ------------------------------------------------------- facebook/instagram
def graph_post(path, params):
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(f"{GRAPH}{path}", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Graph API {path} failed {e.code}: {body}") from e


def graph_get(path, params):
    url = f"{GRAPH}{path}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Graph API {path} failed {e.code}: {body}") from e


def load_meta():
    """Facebook Page + Instagram credentials, or None if not set up yet."""
    if META_FILE.exists() and os.environ.get("TOKEN_ENCRYPTION_KEY"):
        meta = json.loads(META_FILE.read_text(encoding="utf-8"))
        meta["page_token"] = _fernet().decrypt(
            meta.pop("page_token_enc").encode("utf-8")).decode("utf-8")
        if meta.get("user_token_enc"):
            meta["user_token"] = _fernet().decrypt(
                meta.pop("user_token_enc").encode("utf-8")).decode("utf-8")
        return meta
    if os.environ.get("META_PAGE_TOKEN") and os.environ.get("META_PAGE_ID"):
        return {"page_id": os.environ["META_PAGE_ID"],
                "page_token": os.environ["META_PAGE_TOKEN"],
                "ig_user_id": os.environ.get("META_IG_USER_ID"),
                "user_token": os.environ.get("META_USER_TOKEN")}
    return None


def setup_meta():
    """One-time: short user token -> long-lived -> Page token + IG id.

    Secrets needed: META_USER_SHORT_TOKEN (from Graph API Explorer, with
    pages_show_list, pages_read_engagement, pages_manage_posts,
    instagram_basic, instagram_content_publish), META_APP_ID,
    META_APP_SECRET (main app secret, not the Threads one),
    TOKEN_ENCRYPTION_KEY. Optional META_PAGE_NAME picks the Page when
    the user manages several. Delete META_USER_SHORT_TOKEN afterwards.
    Page tokens from a long-lived user token do not expire.
    """
    long_token = graph_get("/oauth/access_token", {
        "grant_type": "fb_exchange_token",
        "client_id": os.environ["META_APP_ID"],
        "client_secret": os.environ["META_APP_SECRET"],
        "fb_exchange_token": os.environ["META_USER_SHORT_TOKEN"],
    })["access_token"]
    pages = graph_get("/me/accounts", {
        "fields": "id,name,access_token,instagram_business_account{id,username}",
        "access_token": long_token,
    }).get("data", [])
    if not pages:
        # Fallback: fetch the known Page directly. The user token carries
        # the granular Page grant even when /me/accounts lists nothing.
        page_id = os.environ.get("META_PAGE_ID") or DEFAULT_PAGE_ID
        page = graph_get(f"/{page_id}", {
            "fields": "id,name,access_token,"
                      "instagram_business_account{id,username}",
            "access_token": long_token,
        })
        if page.get("id"):
            pages = [page]
    if not pages:
        raise RuntimeError("Koi Facebook Page nahi mila. Page banao aur "
                           "Instagram professional account se link karo.")
    wanted = os.environ.get("META_PAGE_NAME", "").strip().lower()
    page = next((pg for pg in pages if pg["name"].lower() == wanted), None)
    if page is None:
        page = next((pg for pg in pages
                     if pg.get("instagram_business_account")), pages[0])
    ig = page.get("instagram_business_account") or {}
    meta = {
        "page_id": page["id"], "page_name": page["name"],
        "ig_user_id": ig.get("id"), "ig_username": ig.get("username"),
        # Page token when Graph returns one, else the long-lived user
        # token, which can still post to the Page with pages_manage_posts.
        "page_token_enc": _fernet().encrypt(
            (page.get("access_token") or long_token).encode("utf-8")
        ).decode("utf-8"),
        "user_token_enc": _fernet().encrypt(
            long_token.encode("utf-8")).decode("utf-8"),
    }
    save_json(META_FILE, meta)
    print(f"Meta setup done: Page '{page['name']}', "
          f"Instagram @{ig.get('username')}")


def cross_post(pending):
    """Same quote to Facebook Page + Instagram. Never fails the run:
    Threads already posted, so a failure here is logged, not retried
    (retrying would duplicate the Threads post)."""
    meta = load_meta()
    if not meta:
        print("Facebook/Instagram setup nahi hai, sirf Threads post hua.")
        return
    repo = os.environ["GITHUB_REPOSITORY"]
    branch = os.environ.get("GITHUB_REF_NAME", "main")
    image_url = (f"https://raw.githubusercontent.com/{repo}/{branch}/"
                 f"{pending['image_path']}")
    try:
        fb = graph_post(f"/{meta['page_id']}/photos", {
            "url": image_url, "caption": pending["caption"],
            "access_token": meta["page_token"]})
        pending["fb_post_id"] = fb.get("post_id") or fb.get("id")
        print(f"Facebook post ho gaya: {pending['fb_post_id']}")
    except Exception as e:  # noqa: BLE001 - logged, run continues
        pending["fb_error"] = str(e)[:300]
        print(f"Facebook post fail: {e}")
    if meta.get("ig_user_id"):
        token = meta.get("user_token") or meta["page_token"]
        try:
            container = graph_post(f"/{meta['ig_user_id']}/media", {
                "image_url": image_url, "caption": pending["caption"],
                "access_token": token})
            cid = container["id"]
            for _ in range(12):
                time.sleep(5)
                status = graph_get(f"/{cid}", {
                    "fields": "status_code", "access_token": token})
                if status.get("status_code") == "FINISHED":
                    break
                if status.get("status_code") == "ERROR":
                    raise RuntimeError(f"IG container error: {status}")
            published = graph_post(f"/{meta['ig_user_id']}/media_publish", {
                "creation_id": cid, "access_token": token})
            pending["ig_post_id"] = published["id"]
            print(f"Instagram post ho gaya: {published['id']}")
        except Exception as e:  # noqa: BLE001
            pending["ig_error"] = str(e)[:300]
            print(f"Instagram post fail: {e}")


# --------------------------------------------------------------- commands
MIN_GAP_MINUTES = 100


def too_recent(state):
    """Minutes since the last post, or None. Backup-trigger guard:
    GitHub cron can run hours late or drop a slot, so a backup run
    40 minutes after each slot recovers a missed post, while this
    guard stops a late primary run and its backup both publishing
    (no double post, never under the 2-hour spacing)."""
    posts = state.get("posts") or []
    if not posts:
        return None
    last = posts[-1].get("posted_at_utc")
    if not last:
        return None
    try:
        when = datetime.datetime.strptime(
            last, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    return (datetime.datetime.now(datetime.timezone.utc)
            - when).total_seconds() / 60


def cmd_prepare(_args):
    state = load_state()
    gap = too_recent(state)
    if (gap is not None and gap < MIN_GAP_MINUTES
            and os.environ.get("FORCE_POST") != "true"):
        SKIP_FILE.parent.mkdir(parents=True, exist_ok=True)
        SKIP_FILE.write_text("too recent\n", encoding="utf-8")
        print(f"SKIP: pichli post ko sirf {gap:.0f} minute hue hain "
              f"(< {MIN_GAP_MINUTES}), double post rokne ke liye "
              "ye run chhod diya.")
        gh_out = os.environ.get("GITHUB_OUTPUT")
        if gh_out:
            with open(gh_out, "a", encoding="utf-8") as fh:
                fh.write("format=skip\nimage_path=\n")
        return
    # 7 AM / 7 PM IST slots are reels (Challenge / Kahani / Rules),
    # replacing the photo quote so the day stays at 8 posts total.
    # If reel rendering fails for any reason, fall back to a quote so
    # the slot never goes empty.
    try:
        import reels
        if reels.is_reel_slot():
            pending = reels.prepare(state)
            save_json(PENDING_FILE, pending)
            print(json.dumps(pending, ensure_ascii=False))
            gh_out = os.environ.get("GITHUB_OUTPUT")
            if gh_out:
                with open(gh_out, "a", encoding="utf-8") as fh:
                    fh.write(f"format=reel\nimage_path={pending['image_path']}\n")
            return
    except Exception as e:  # noqa: BLE001
        print(f"Reel prepare fail ({e}), is slot me photo quote jayega.")
    count = state["count"]
    style, text = pick_quote(count, set(state["used"]))
    fmt = "photo" if count % 2 == 0 else "text"
    tags = BANKS[style]["tags"][(count // 3) % len(BANKS[style]["tags"])]
    caption = f"{text}\n\n{tags}"
    pending = {"count": count, "style": style, "format": fmt,
               "text": text, "caption": caption, "hash": quote_hash(text)}
    # Card is always made: Threads alternates photo/text, but Instagram
    # only accepts photo posts and Facebook gets the photo too.
    card = GENERATED_DIR / f"quote-{pending['hash']}.jpg"
    make_card(text, BANKS[style]["label"], count, card)
    pending["image_path"] = str(card.relative_to(ROOT))
    save_json(PENDING_FILE, pending)
    print(json.dumps(pending, ensure_ascii=False))
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"format={fmt}\n")
            fh.write(f"image_path={pending.get('image_path', '')}\n")


def cmd_publish(args):
    if SKIP_FILE.exists():
        print("SKIP: prepare ne run chhod diya tha, publish nahi hoga.")
        return
    pending = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    if args.dry_run:
        print("DRY RUN, would publish:", json.dumps(pending, ensure_ascii=False))
        return
    if not token_available():
        # Schedule is live but the token secret is not set yet. Skip
        # cleanly instead of failing every run; finalize will not
        # advance the quote log, so the same quote posts once the
        # token is in place.
        SKIP_FILE.parent.mkdir(parents=True, exist_ok=True)
        SKIP_FILE.write_text("no token\n", encoding="utf-8")
        print("SKIP: THREADS_ACCESS_TOKEN secret abhi set nahi hai. "
              "Step 7-8 pure karke token GitHub Secrets me daalo, "
              "phir post khud shuru ho jayega.")
        return
    if pending["format"] == "reel":
        import reels
        reels.publish(pending, {
            "api_post": api_post, "api_get": api_get,
            "graph_post": graph_post, "graph_get": graph_get,
            "load_token": load_token, "load_meta": load_meta})
        save_json(PENDING_FILE, pending)
        print(f"Published reel: {pending['text']}")
        return
    token = load_token()
    user_id = os.environ.get("THREADS_USER_ID")
    if not user_id:
        me = api_get("/me", {"fields": "id,username", "access_token": token})
        user_id = me["id"]
        print(f"Posting as @{me.get('username')}")
    params = {"access_token": token, "text": pending["caption"]}
    if pending["format"] == "photo":
        repo = os.environ["GITHUB_REPOSITORY"]          # owner/name
        branch = os.environ.get("GITHUB_REF_NAME", "main")
        params["media_type"] = "IMAGE"
        params["image_url"] = (
            f"https://raw.githubusercontent.com/{repo}/{branch}/"
            f"{pending['image_path']}")
    else:
        params["media_type"] = "TEXT"
    # Threads sometimes needs longer to process the photo, and
    # publishing before the container is ready fails with
    # "Media Not Found" (4279009). Wait properly for FINISHED,
    # retry the publish, and recreate the container once if needed.
    published = None
    for attempt in range(2):
        container = api_post(f"/{user_id}/threads", params)
        creation_id = container["id"]
        if pending["format"] == "photo":
            finished = False
            for _ in range(36):  # up to 3 minutes
                time.sleep(5)
                status = api_get(f"/{creation_id}",
                                 {"fields": "status,error_message",
                                  "access_token": token})
                if status.get("status") == "FINISHED":
                    finished = True
                    break
                if status.get("status") == "ERROR":
                    print(f"Container error: {status}")
                    break
            if not finished:
                print("Container ready nahi hua, dobara banata hu.")
                continue
        for retry in range(6):
            try:
                published = api_post(
                    f"/{user_id}/threads_publish",
                    {"access_token": token, "creation_id": creation_id})
                break
            except RuntimeError as e:
                if "4279009" in str(e) or "Media Not Found" in str(e):
                    print(f"Media abhi ready nahi, 15s ruk kar "
                          f"retry {retry + 1}/6")
                    time.sleep(15)
                    continue
                raise
        if published:
            break
    if not published:
        raise RuntimeError("Threads publish: media container ready "
                           "nahi hua, post nahi gayi.")
    pending["post_id"] = published["id"]
    cross_post(pending)
    save_json(PENDING_FILE, pending)
    print(f"Published post {published['id']}: {pending['text']}")


def cmd_finalize(args):
    if args.dry_run:
        print("DRY RUN, state not changed")
        return
    if SKIP_FILE.exists():
        SKIP_FILE.unlink(missing_ok=True)
        PENDING_FILE.unlink(missing_ok=True)
        print("SKIP: token nahi tha, quote log aage nahi badhaya.")
        return
    pending = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    state = load_state()
    if pending["hash"] not in state["used"]:
        state["used"].append(pending["hash"])
    state["count"] = pending["count"] + 1
    if pending["format"] == "reel":
        import reels
        reels.advance_state(state, pending)
    state["posts"].append({
        "hash": pending["hash"], "style": pending["style"],
        "format": pending["format"], "text": pending["text"],
        "post_id": pending.get("post_id"),
        "fb_post_id": pending.get("fb_post_id"),
        "ig_post_id": pending.get("ig_post_id"),
        "posted_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        **({"reel_kind": pending["reel_kind"],
            "reel_voice": pending["reel_voice"]}
           if pending["format"] == "reel" else {}),
    })
    save_json(STATE_FILE, state)
    PENDING_FILE.unlink(missing_ok=True)
    print(f"State updated, next count={state['count']}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    p = sub.add_parser("publish"); p.add_argument("--dry-run", action="store_true")
    f = sub.add_parser("finalize"); f.add_argument("--dry-run", action="store_true")
    sub.add_parser("refresh-token")
    sub.add_parser("exchange-token")
    sub.add_parser("setup-meta")
    args = parser.parse_args()
    {"prepare": cmd_prepare, "publish": cmd_publish,
     "finalize": cmd_finalize,
     "refresh-token": lambda a: refresh_token(),
     "exchange-token": lambda a: exchange_token(),
     "setup-meta": lambda a: setup_meta()}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
