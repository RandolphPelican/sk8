# SK8 — v1 Design & Architecture

> One take. No edits. No excuses.

This document locks the v1 spec and stack. Everything not in v1 lives in the Later pile and does not get built until demand shows up. Guiding principle: **easiest deployable version first, iterate after launch.**

---

## 1. The Game (v1 spec)

Digital SKATE, honor system, live matches between whoever's online.

**Match flow:**

1. Player taps **Find Game** → enters the live queue (only players currently on the Play screen are matchable).
2. Two queued players get matched randomly. Coin flip decides who sets first.
3. Match length chosen at start: **SK8** (3 letters) or **SKATE** (5 letters).
4. Setter films a one-take attempt (see Filming Flow) and sends it with an honor declaration:
   - **"Landed"** → opponent must attempt the same trick and send their one-take back, declaring landed or failed. Failed attempt on a set trick = **letter**.
   - **"Failed — your trick"** → no letter, turn passes. The bail still gets sent; every attempt is content.
5. Letters displayed big and obvious on the match dashboard.
6. First to spell the word loses. Honor system all the way down — players assign their own letters.

**Timeout:** Normal (live) mode has a response window. Clock runs out = **forfeit**, match over.

**Liquidity backstop:** if the queue is dry after ~60s, the player can leave an **open game** — an async match anyone can pick up later. Live-first; async is the safety net so early users never stare at an empty queue.

## 2. Filming Flow (the one-take camera)

The anti-cheat is structural, not forensic: clips can only come from the in-app camera, no gallery picker, no retakes, no edits.

1. Player props the phone up. Camera preview shows a **filming zone** — a perspective guide drawn on the ground in the preview so the skater knows where to perform the trick to stay well framed. Reference only, no computer vision, no enforcement.
2. Player hits record → **10 seconds** of setup time to get to their mark.
3. Beeping countdown → **GO** tone → recording starts.
4. Records for **15 seconds** (server-configurable, tune without app update), then auto-stops.
5. One and done. Clip uploads (direct-to-storage via presigned URL) and is sent with the landed/failed declaration.

Server-side sanity check: clip duration and upload timestamp must fit inside the turn window. That's the entire integrity story.

## 3. Screens (frontend v1)

1. **Auth** — register / login (username + password, keep friction minimal).
2. **Home / Find Game** — the queue. Tap to play, pick SK8 or SKATE.
3. **Match** — the dashboard: letters, whose turn, the clip feed of the match, countdown timer, landed/failed declaration buttons, give-myself-a-letter.
4. **Camera** — filming zone overlay, setup timer, audio countdown, auto-record/auto-stop.
5. **Profile** — user info, stance (goofy/regular), and a **highlights** section where the player pins their best clips. Clips already exist in storage; this is the cheap retention hook.

Plus, required for Play Store UGC policy: **report** button on clips/players and a **block** list. Non-negotiable for review approval.

## 4. Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | FastAPI (existing) + Postgres in prod, SQLite local dev | Already built and tested |
| Hosting | Fly.io, Tokyo region | Japan-first latency; US still fine |
| Video storage | **Cloudflare R2** (S3-compatible) | Zero egress fees — a video app's bill is egress; boto3 just changes endpoint |
| Video delivery | Presigned URLs, direct upload/playback; backend never touches video bytes | Cheap, simple, scales |
| Realtime | **Polling** (~3s) while match foregrounded + **Expo Push** when backgrounded | Turn tempo is tens of seconds; sockets are overkill at v1. API won't change if we add sockets later |
| Matchmaking | Postgres queue, `FOR UPDATE SKIP LOCKED`, heartbeat presence | No Redis until scale demands it |
| Frontend | React Native + Expo, EAS Build → AAB to Play Console | Confirmed; dev-client builds (camera + eventual AdMob don't run in Expo Go) |
| State/HTTP | Zustand + axios | Confirmed previously |
| i18n | JSON string files, English + Japanese from day one | Cheap now, painful later |

**Deleted from the old plan:** watermark burning (and with it opencv, ffmpeg-python, pillow), GPS verification, challenge codes as the primary flow, Redis, Docker for local dev.

## 5. Backend delta (changes to existing code)

- [ ] Strip watermark/GPS/video-processing deps and dead service files (`gps.py`, `video.py`, `watermark.py`)
- [ ] Make GPS fields optional / remove from required schemas
- [ ] Quickplay matchmaking: presence heartbeat + queue endpoints (`join`, `leave`, `status`), Postgres `SKIP LOCKED` pairing, coin-flip first-setter
- [ ] Match config: game length (3 or 5 letters) at creation
- [ ] Clip declaration field: `landed` / `failed` sent with each clip
- [ ] Give-myself-a-letter endpoint (honor system)
- [ ] Turn timeout → forfeit: lazy expiry on any match read + 1-minute background sweep for push notifications. No Celery, no cron infra
- [ ] Open-game endpoints for the async backstop
- [ ] Profile highlights: pin/unpin clips
- [ ] Report + block endpoints
- [ ] Server config endpoint (setup seconds, record seconds, turn windows)
- [ ] Storage service pointed at R2
- [ ] Expo push token registration + send service

## 6. Monetization

Ads (AdMob, interstitial between matches) **or** nominal $1 price — decision deferred, on purpose. Paid is a Play Console checkbox at listing time; ads are an SDK added in v1.1. v1 ships free and clean to maximize launch speed; revisit once live.

Note: AdMob won't serve real ads until the app is listed on Play — test units first, flip after approval.

## 7. Later pile (build only if demand shows)

- AI judging of tricks
- Ranking system + ranked matchmaking
- GPS / location features (spots, local matchups)
- WebSockets if polling ever feels laggy
- 3D-printed phone stand accessory

## 8. Ship sequence

1. Backend delta (section 5) → deploy to Fly Tokyo with Postgres + R2
2. Frontend: Auth → Find Game/queue → Match dashboard → Camera flow → Profile
3. Report/block + privacy policy page (Play requires a hosted privacy policy URL)
4. EAS production build → AAB
5. $25 Play Console fee → internal testing track → closed testing (Google requires a testing period for new personal dev accounts — plan for ~14 days with 12+ testers before production access)
6. Production release: US + Japan, English + Japanese listings
