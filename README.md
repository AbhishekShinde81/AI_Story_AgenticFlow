# Faceless Relationship-Story Agent (Instagram Reels)

A fully autonomous pipeline that writes a relatable relationship micro-story,
designs consistent illustrated characters, generates scene art, voices every
character + narrator, adds mood-matched music, burns in karaoke captions,
renders a vertical video, and publishes it to Instagram — on a schedule, with
no manual steps once it's set up.

## Why this format

For "faceless relationship stories," the highest-virality format right now is
**illustrated story panels with recurring characters + individual voiceovers**
(a "motion comic"). Compared to generic text-over-stock-footage, it:
- Lets people **follow the same couple/characters** across episodes → higher
  follow-through-rate and series binge potential (huge for IG's distribution).
- Gives you per-character voice acting, which boosts watch-time and shares.
- Is fully achievable with free tools (no camera, no real voice, no face).

## The agentic flow

```
 ┌─────────────┐   ┌──────────────┐   ┌───────────────┐   ┌──────────────┐
 │ Story Agent │ → │ Image Agent  │ → │ Voice Agent   │ → │ Music Agent  │
 │ (Groq LLM)  │   │ (Pollinations│   │ (Pollinations │   │ (local royalty│
 │ script+     │   │  Flux, seed- │   │  TTS, 1 voice │   │  free library)│
 │ scenes+     │   │  locked      │   │  per character│   └──────┬───────┘
 │ dialogue)   │   │  characters) │   └───────┬───────┘          │
 └──────┬──────┘   └──────┬───────┘           │                  │
        │                 │                   ▼                  │
        │                 │           ┌───────────────┐          │
        │                 └──────────▶│ Caption Agent │          │
        │                             │ (Whisper align)│          │
        │                             └───────┬────────┘          │
        ▼                                     ▼                  ▼
                    ┌───────────────────────────────────────┐
                    │           Video Builder (ffmpeg)        │
                    │  Ken-Burns pan/zoom + voice mix +       │
                    │  ducked music + burned-in captions      │
                    └───────────────────┬─────────────────────┘
                                         ▼
                    ┌───────────────────────────────────────┐
                    │  Host Agent → public video_url         │
                    │  (GitHub Release asset)                │
                    └───────────────────┬─────────────────────┘
                                         ▼
                    ┌───────────────────────────────────────┐
                    │  Publish Agent → Instagram Graph API   │
                    │  (token refresh → container → publish) │
                    └─────────────────────────────────────────┘
```

`main.py` runs every node in order. `data/character_bible.json` persists
character descriptions, image seeds, and assigned voices so the **same
characters look and sound the same** across every future episode — this file
is committed back to the repo automatically after every run.

## Free tools used (all genuinely free, no credit card)

| Stage | Tool | Notes |
|---|---|---|
| Story/dialogue/script | **Groq API** (Llama 3.3 70B) | Free tier, ~1,000 req/day, no card. console.groq.com. Tags every line with an emotion (happy/sad/afraid/etc.) |
| Scene + character images | **Pollinations.ai** (Flux model) | Free image generation; facial expression in each panel is steered by that scene's dominant emotion |
| Voiceovers (per character) | **Pollinations.ai** `qwen-tts-instruct` | Free, takes a real `instructions` param to perform each line in its tagged emotion, plus a small ffmpeg tempo nudge (faster for fear/excitement, slower for sadness) |
| Caption timing | **Groq Whisper** (large-v3-turbo) | Free tier, used to get word-level timestamps for karaoke captions |
| Background music | Pixabay Music / YouTube Audio Library | You add a handful of royalty-free, commercial-use tracks once (see `assets/music/README.md`) |
| Video assembly | **ffmpeg** | Pre-installed on GitHub Actions runners, 100% free |
| Daily scheduling/hosting | **GitHub Actions** (cron) | Free minutes on a personal account; no server to keep on |
| Publishing | **Instagram Graph API** | Free — works for your own account without app review (see setup below) |

The only real cost risk is exceeding a free tier's rate limit, which won't
happen at 1–2 videos/day.

## Known limitations (read before trusting it fully)

- **Character consistency is approximate.** We lock a deterministic seed +
  detailed text description per character, which keeps outfit/hair/palette
  consistent, but free tools don't do true face-identity locking like paid
  tools (e.g. trained LoRAs). It reads as "the same character" stylistically,
  not pixel-identical. Upgrading to a self-hosted Stable Diffusion +
  IPAdapter/InstantID workflow later would tighten this further.
- **Emotional voice delivery is implemented but not yet live-tested.** Each
  line is tagged with an emotion and sent to Pollinations' `qwen-tts-instruct`
  model with a matching style instruction (e.g. "speak in a fearful, shaky
  tone"), plus a small tempo nudge. This is the documented mechanism for
  expressive TTS, but I haven't been able to verify the actual audio output
  since I have no live network access in this environment — if that specific
  model/voice combination doesn't behave as documented on a real run, it
  silently falls back to flat/neutral delivery rather than breaking the
  pipeline. Listen to your first few generated lines and tell me what you
  hear so I can tune the wording or fix anything that's off.
- **"Zero intervention" has one real exception:** Instagram long-lived tokens
  expire every 60 days. The workflow refreshes it automatically every run, but
  if the refresh ever fails (e.g. you change your Instagram password, or
  Meta forces a re-auth) you'll need to generate a new token manually.
- Meta requires the IG account to be Business/Creator and linked to a
  Facebook Page — that's a one-time setup below, not a recurring task.
- Review your first 4–5 auto-posted videos before fully trusting it — LLMs
  occasionally produce a flat or off-tone story.

---

## Setup — Part 1: Instagram (the part you asked for help with)

1. **Convert your Instagram to a Professional account**: Instagram app →
   Settings → Account type and tools → Switch to Professional Account →
   choose **Creator** (or Business) → pick a category.
2. **Create/link a Facebook Page**: in the same flow Instagram will offer to
   create a Facebook Page for you (or link an existing one). Accept it — the
   Graph API requires this link.
3. **Create a Meta App**: go to developers.facebook.com → My Apps → Create
   App → type **"Other"** → **"Business"** → name it anything.
4. **Add the product**: in the app dashboard, add **"Instagram Graph API"**
   (under Facebook Login for Business / Instagram).
5. **Add yourself as a role on the app**: App Dashboard → App Roles → Add
   yourself as Admin (you likely already are, since you created it). This is
   the key step that lets you skip Meta's App Review — Standard Access lets
   an app post to accounts that have a role on the app, with no review needed.
6. **Get a long-lived access token**: use the Graph API Explorer
   (developers.facebook.com/tools/explorer):
   - Select your app, select your Facebook Page in the dropdown, and request
     these permissions: `instagram_basic`, `pages_show_list`,
     `instagram_content_publish`, `pages_read_engagement`.
   - Generate a short-lived **User** token, then exchange it for a long-lived
     one (60 days) via:
     ```
     GET https://graph.facebook.com/v21.0/oauth/access_token?
       grant_type=fb_exchange_token&
       client_id=YOUR_APP_ID&
       client_secret=YOUR_APP_SECRET&
       fb_exchange_token=SHORT_LIVED_TOKEN
     ```
7. **Get your Instagram Business Account ID**:
   ```
   GET https://graph.facebook.com/v21.0/me/accounts?access_token=LONG_LIVED_TOKEN
   ```
   take the Page ID from the result, then:
   ```
   GET https://graph.facebook.com/v21.0/{PAGE_ID}?fields=instagram_business_account&access_token=LONG_LIVED_TOKEN
   ```
   that returns your `IG_USER_ID`.
8. You now have: `FB_APP_ID`, `FB_APP_SECRET`, `IG_ACCESS_TOKEN` (the
   long-lived token), `IG_USER_ID`. Keep these — they go into GitHub Secrets
   in Part 3.

## Setup — Part 2: free API keys

- **Groq**: console.groq.com → sign up free → API Keys → create one →
  `GROQ_API_KEY`.
- **Pollinations**: enter.pollinations.ai → create a free key →
  `POLLINATIONS_API_KEY`.

## Setup — Part 3: GitHub repo (the "server" that runs daily for free)

1. Create a new **public** repo (public is required so the rendered video's
   GitHub Release URL is fetchable by Meta's servers without auth — your API
   keys stay safe regardless, since they live in encrypted Secrets, never in
   the repo).
2. Push everything in this folder to it.
3. Repo → Settings → Secrets and variables → Actions → add:
   `GROQ_API_KEY`, `POLLINATIONS_API_KEY`, `FB_APP_ID`, `FB_APP_SECRET`,
   `IG_ACCESS_TOKEN`, `IG_USER_ID`, and `GH_PAT` (a Personal Access Token
   with `repo` scope — used only so the workflow can save the refreshed
   60-day token and updated character bible back into itself).
4. Drop 4–5 royalty-free MP3s into `assets/music/` (see that folder's
   README for free sources + naming).
5. Go to the **Actions** tab → "Daily Story Post" workflow → **Run
   workflow** to test it manually before trusting the cron schedule.
6. Once a manual run posts successfully, leave it — the cron schedule in
   `.github/workflows/daily_post.yml` will run it automatically once or
   twice a day from then on.
