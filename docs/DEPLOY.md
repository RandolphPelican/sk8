# Shipping SK8

Commands are for Windows PowerShell. Run them one at a time.

Prices and store rules below were checked in December 2026. Re-check before you pay.

**Never** paste passwords, API keys or secret keys into a chat, an issue or a
commit. They go into the provider's site or your own terminal only.

## What it costs

| Thing | Cost |
|---|---|
| Fly.io (server + database) | Database is $4/month; with the server, budget up to about $10/month. The free plan covers $5/month once a card is on file. |
| Cloudflare R2 (video) | Free up to 10 GB stored and no download fees |
| Expo builds | Free plan, limited builds per month |
| Google Play | $25 once. No prepaid cards. You must be 18+. |

## 1. Video storage (Cloudflare R2)

1. Sign up at dash.cloudflare.com and open **R2** (it may ask for a card).
2. Create a bucket named `sk8-clips`. Leave it **private**.
3. Bucket → **Settings** → **Object lifecycle rules** → add a rule: prefix
   `uploads/`, delete objects after 1 day. This clears abandoned takes.
4. R2 → **Manage API tokens** → create a token with **Object Read & Write** on
   that bucket. Keep the page open: you need the Access Key ID, the Secret
   Access Key and the endpoint URL (`https://<account id>.r2.cloudflarestorage.com`)
   in step 2.

## 2. Server (Fly.io, Tokyo)

Install the Fly command line, then **open a new PowerShell window**:

```powershell
powershell -Command "iwr https://fly.io/install.ps1 -useb | iex"
```

```powershell
fly auth signup
```

```powershell
cd $HOME\sk8\backend
```

```powershell
fly apps create sk8-pelican-api
```

> **If the name is taken**, pick another and change it in **all three of**
> `backend/fly.toml` (`app =`), `app/eas.json` (`EXPO_PUBLIC_API_URL`) and
> `app/src/lib/api.ts` before
> going on. If they differ, the app sends logins to somebody else's server.

Database (on the Developer plan, attaching sets `DATABASE_URL` for you):

```powershell
fly mpg create --plan developer --name sk8-api-db --region nrt
```

```powershell
fly mpg list
```

```powershell
fly mpg attach PUT-CLUSTER-ID-HERE -a sk8-pelican-api
```

Secrets. The first two lines make a signing key without showing it:

```powershell
$k = .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"
```

```powershell
fly secrets set "SECRET_KEY=$k"
```

The contact email is **shown publicly** on the policy pages, so use one made for
this. `OPERATOR_NAME` is your name or company:

```powershell
fly secrets set "CONTACT_EMAIL=you@example.com" "OPERATOR_NAME=Your Name or Company"
```

```powershell
fly secrets set "AWS_ACCESS_KEY_ID=..." "AWS_SECRET_ACCESS_KEY=..." "S3_ENDPOINT_URL=https://....r2.cloudflarestorage.com"
```

Deploy (one machine is enough to start):

```powershell
fly deploy --ha=false
```

Check it. Each of these should load:

- https://sk8-pelican-api.fly.dev/api/v1/health
- https://sk8-pelican-api.fly.dev/terms
- https://sk8-pelican-api.fly.dev/privacy
- https://sk8-pelican-api.fly.dev/delete-account

Read the terms and privacy pages (`backend/app/pages.py`). They are a **draft**,
not legal advice, and the Japanese needs a native reader.

## 3. The app on your phone

You need Node 22.13 or newer and an Android phone.

```powershell
node --version
```

If that fails or is older: `winget install OpenJS.NodeJS.LTS`, then open a new window.

```powershell
cd $HOME\sk8\app
```

```powershell
npm.cmd ci
```

Make a free account at expo.dev, then:

```powershell
npx.cmd eas-cli@latest login
```

```powershell
npx.cmd eas-cli@latest init
```

`init` adds a project ID to `app.json`. Commit that change.

```powershell
npx.cmd eas-cli@latest build --platform android --profile preview
```

Say yes when it offers to create a keystore. When the build finishes, open its
link on the phone and install the APK.

### Test with a second person (or second phone)

- [ ] Make two accounts
- [ ] Live queue matches them
- [ ] Camera and microphone work; countdown beeps; the clip uploads
- [ ] Opponent can watch it, with sound
- [ ] Landed / bailed gives the right letters; a game finishes
- [ ] Walk away past the clock: the match forfeits
- [ ] Report, block, delete account

## 4. Push notifications

The game works without these; you just have to open the app to see your turn.

1. In the Firebase console, create a project and add an **Android app** with
   package `com.randolphpelican.sk8`. Download `google-services.json` into `app/`.
2. In `app.json`, under `"android"`, add
   `"googleServicesFile": "./google-services.json"`.
3. Firebase → Project settings → Service accounts → **Generate new private key**.
   Save it **outside** the repo folder. It is a secret.
4. Run `npx.cmd eas-cli@latest credentials`, choose Android → Google Service
   Account → FCM V1, and point it at that key.
5. Build again.

## 5. Google Play

### Pick the account type first. It can't easily be changed.

| | Organization (a company) | Personal |
|---|---|---|
| Needs | A free D-U-N-S number (can take up to 30 days), org website and phone | ID only |
| Before going public | No tester requirement | 12 testers opted in for 14 days straight |
| Shown publicly | Legal name, D-U-N-S, legal address, email, phone | Legal name and contact details Google requires |

### Register

1. Go to https://play.google.com/console/signup with the Google account you want
   to own the app forever.
2. Choose the account type, pay the $25, and finish identity, email and phone
   verification.

### Set up the app

1. **Create app**: name SK8, type Game, Free.
2. Build the store file and download the `.aab` from the link:

   ```powershell
   npx.cmd eas-cli@latest build --platform android --profile production
   ```

3. **Testing → Closed testing**: create a release, upload the `.aab`, add
   testers, send them the opt-in link. The package name
   `com.randolphpelican.sk8` is permanent from this first upload.
4. **App content** forms:
   - Privacy policy: `https://sk8-pelican-api.fly.dev/privacy`
   - Account deletion URL: `https://sk8-pelican-api.fly.dev/delete-account`
   - App access: give the reviewers a working test login
   - Ads: none
   - Target audience: 18 and over
   - Content rating: answer yes to user interaction and user-shared video
   - Data safety: collects email, username, videos, audio, game activity and a
     device ID (push token); encrypted in transit; users can delete it; not sold
     or shared for others' use
5. Personal accounts: after the 14 days, **apply for production access**.

## 6. Running it

Reports from players need a human. Look often:

```powershell
fly ssh console -a sk8-pelican-api -C "python -m app.admin reports"
```

```powershell
fly ssh console -a sk8-pelican-api -C "python -m app.admin remove-clip CLIP-ID"
```

```powershell
fly ssh console -a sk8-pelican-api -C "python -m app.admin ban USERNAME"
```

A player who forgot their password can email you to delete their account. Check
the request comes from the address on the account, then:

```powershell
fly ssh console -a sk8-pelican-api -C "python -m app.admin delete-account USERNAME"
```

Logs: `fly logs -a sk8-pelican-api`.

After a code change: `fly deploy --ha=false` from `backend/` (database
migrations run automatically). App changes need a new EAS build.
