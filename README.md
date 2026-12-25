# Threads Motivational Quotes — Fully Auto (GitHub Cloud)

Har **2 ghante** me ek unique motivational quote Threads par post hota hai —
**7 AM, 9 AM, 11 AM, 1 PM, 3 PM, 5 PM, 7 PM, 9 PM IST** (din me 8 post).
Hourly ke muqable ye gap account ke liye zyada safe hai, spam jaisa nahi lagta. Style rotation: **Hindi (Devanagari) → English → Hinglish**, aur
format alternate: **photo card → text lines**. Koi approval tap nahi —
GitHub Actions cloud par khud chalta hai.

- Quote pool: 1,728 unique original lines (576 per style), used quotes ka
  log `state/state.json` me commit hota hai, isliye repeat nahi hota.
- Photo card har baar naya banta hai (gradient + quote), repo me commit
  hokar `raw.githubusercontent.com` se Threads API ko milta hai.
  **Isliye repo PUBLIC rakhna hai.** Token code me kabhi nahi hota —
  woh GitHub Secrets me rehta hai, aur refreshed token
  `state/token.enc` me encrypted commit hota hai.
- Token weekly auto-refresh hota hai (60-day token kabhi expire nahi hota
  jab tak workflow chalta rahe).
- GitHub cron UTC me hota hai aur kabhi-kabhi kuch minute late start ho
  sakta hai — ye GitHub ki taraf se hai, exact minute ki guarantee nahi.

## Setup (ek baar, ~10 minute)

### 1. Meta app banao (Threads token ke liye)
1. https://developers.facebook.com → **My Apps → Create App**
2. Use case me **Access the Threads API** select karo.
3. Permissions me `threads_basic` (pehle se hoga) + **`threads_content_publish`**
   add karo.
4. **App roles → Roles → Add People → Threads Tester** me apna Threads
   username add karo.
5. Threads app me **Settings → Account → Website permissions → Invites**
   me jaakar invite **Accept** karo.
6. App dashboard me **Use cases → Access the Threads API → Customize →
   Settings → User Token Generator → Generate Access Token** se token banao.
   - Agar token **long-lived (60 din)** mile: seedha step 2 ke
     `THREADS_ACCESS_TOKEN` secret me daalo.
   - Agar token **short-lived (1 ghanta)** mile: use `THREADS_SHORT_TOKEN`
     secret me daalo, **App settings → Basic** se **Threads App Secret**
     copy karke `THREADS_APP_SECRET` secret me daalo, phir GitHub par
     **Actions → One-time token exchange → Run workflow** chalao.
     Success ke baad `THREADS_SHORT_TOKEN` secret delete kar do.

> Token ya app secret chat me kisi ko mat bhejo — seedha GitHub Secrets
> me daalo.

### 2. GitHub repo + secrets
1. Ek **public** repo banao (jaise `threads-quotes-auto`) aur is folder ki
   saari files usme daalo (`.github/` folder samet).
2. Repo **Settings → Secrets and variables → Actions** me ye secrets banao:
   - `THREADS_ACCESS_TOKEN` — long-lived token (ya exchange wala tareeka)
   - `TOKEN_ENCRYPTION_KEY` — koi bhi lambi random line, 32+ characters
     (jaise password manager se generated). Ye refreshed token ko encrypt
     karti hai, isliye strong rakho.
   - (sirf exchange ke liye) `THREADS_SHORT_TOKEN`, `THREADS_APP_SECRET`
3. Repo **Settings → Actions → General → Workflow permissions** me
   **Read and write permissions** select karo (bot ko state/card commit
   karna hota hai).

### 3. Test karo
GitHub par **Actions → Threads motivational quote (every 2 hours) → Run workflow**
chalao. Pehle `dry_run` tick karke dekho (post nahi hoga), phir bina tick
kiye chalao — pehli post (Hindi photo card) live ho jayegi. Uske baad har
2 ghante me (7 AM–9 PM IST) khud post hoga.

## Band / change karna ho to
- **Pause:** Actions tab me workflow disable kar do.
- **Timing change:** `.github/workflows/post-quote.yml` me cron badlo
  (UTC me hai; IST = UTC + 5:30).
- **Quotes change:** `scripts/post_quote.py` ke `BANKS` me lines badlo.

## Files
- `.github/workflows/post-quote.yml` — har 2 ghante post (7 AM–9 PM IST, 8/day)
- `.github/workflows/refresh-token.yml` — weekly token refresh
- `.github/workflows/exchange-token.yml` — one-time 1h → 60d token exchange
- `scripts/post_quote.py` — quote picker + card maker + Threads API poster
- `state/state.json` — used quotes ka log (bot khud update karta hai)
- `generated/` — bane hue photo cards
