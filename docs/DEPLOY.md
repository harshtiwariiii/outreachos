# Deploy OutreachOS for free

The app ends up as three free services, all signed in with your GitHub account:

| Piece | Service | What it runs |
| --- | --- | --- |
| Database | [Neon](https://neon.tech) | Postgres, so your data survives restarts |
| Backend API | [Render](https://render.com) | FastAPI, configured by [`render.yaml`](../render.yaml) |
| Website | [Vercel](https://vercel.com) | The Next.js frontend |

Allow about 15–20 minutes. No credit card is needed for the free tiers.

> **Everything here is free, with no card on file.** Free hosts have no GPU, so the hosted app runs
> the agents in **rules mode**: scoring, research briefs and emails all work, using the transparent
> formulas shown on the *How scoring works* page, and the sidebar says "Rules mode". For full AI
> at no cost, run the app on your own PC with Ollama. (The Claude API in step 6 is the only paid
> option in this guide – skip it to stay free.)

---

## 1. Create the database (Neon)

1. Go to <https://neon.tech> and sign up with GitHub.
2. Create a project named `outreachos`. Pick the region closest to you.
3. On the project dashboard click **Connect** and copy the connection string. It looks like
   `postgresql://neondb_owner:...@ep-xxxx.aws.neon.tech/neondb?sslmode=require`.
   Keep it somewhere private: it's the database password.

## 2. Deploy the backend (Render)

1. Go to <https://render.com> and sign up with GitHub.
2. Click **New +** → **Blueprint**, connect GitHub, and pick the `outreachos` repository.
   Render reads `render.yaml` and proposes a free web service called `outreachos-api`.
3. Fill in the values it asks for:
   - `DATABASE_URL`: the Neon connection string from step 1.
   - `APP_PASSWORD`: choose a password. This is what you'll give management to sign in.
     Use something long, not a password you use elsewhere.
   - `CORS_ORIGINS`: leave empty for now. You'll fill it in at step 4.
   - `ANTHROPIC_API_KEY`: optional — leave empty for now (see step 6).
4. Click **Apply** and wait for the deploy to finish (a few minutes).
5. Copy the service URL at the top of the page, e.g. `https://outreachos-api.onrender.com`.
   Open `<that URL>/health` in a browser. You should see `{"status":"ok",...}`.

## 3. Deploy the website (Vercel)

1. Go to <https://vercel.com> and sign up with GitHub.
2. Click **Add New…** → **Project** and import the `outreachos` repository.
3. Set **Root Directory** to `frontend`. Vercel detects Next.js automatically.
4. Under **Environment Variables**, add:
   - `NEXT_PUBLIC_API_URL` = your Render URL from step 2 (no trailing slash)
5. Click **Deploy**. When it's done, copy your site URL, e.g. `https://outreachos.vercel.app`.

## 4. Connect the two

1. Back in Render, open `outreachos-api` → **Environment**.
2. Set `CORS_ORIGINS` to your Vercel URL, e.g. `https://outreachos.vercel.app`
   (exactly as shown, no trailing slash). Save. Render redeploys automatically.

## 5. Open it

1. Visit your Vercel URL and sign in with your `APP_PASSWORD`.
2. On the dashboard click **Load demo data** to fill it with fictional sample accounts. Or add real
   accounts, or import a CSV from your CRM.

That's it. Share the Vercel URL and the password with your team.

---

## 6. Optional, paid: turn on AI on the hosted app (Claude API)

> **This step costs money** (billed per request). Skip it to keep the deployment free. Ollama on
> your own PC gives you full AI for free.

1. In Render → **Environment**, set `LLM_ENABLED` to `true` and add `LLM_PROVIDER=anthropic`.
2. Create an API key at <https://platform.claude.com> (API keys). Usage is billed per request;
   set a monthly spend limit in the console if you want a hard cap.
3. In Render, open `outreachos-api` → **Environment** and add `ANTHROPIC_API_KEY` with the key.
   Save; Render redeploys.
4. The sidebar now says **AI online · Claude**. Re-run the analysis on an account to see AI scores.

To change the model or how hard it thinks, set `ANTHROPIC_MODEL` (default `claude-opus-5-5`) or
`ANTHROPIC_EFFORT` (`low` by default; `medium` / `high` think longer and cost more).

## 7. Optional, free: send email and detect replies

With these settings, approved emails get a **Send now** button and replies are found
automatically. Example for Gmail / Google Workspace (create an *app password* first:
Google Account → Security → 2-Step Verification → App passwords):

| Key | Value |
| --- | --- |
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USERNAME` | your email address |
| `SMTP_PASSWORD` | the app password |
| `SMTP_FROM_NAME` | your name (optional) |
| `IMAP_HOST` | `imap.gmail.com` (for reply detection) |

Add them in Render → **Environment**. Send only to people you have a legitimate reason to
contact, and follow the email rules that apply to you (e.g. include a way to opt out).

## 8. Optional, free: keep the API awake and run the daily job

The repository has two scheduled GitHub Actions:

- **Keep API awake** pings `/health` every 10 minutes, so the first visit is never slow. It works
  without any setup.
- **Daily signals and replies** finds new job-board and news signals for every account, checks
  for replies (when IMAP is set) and re-scores changed accounts, every day at 07:00 IST. It needs
  one secret: in GitHub, open the repository → **Settings → Secrets and variables → Actions →
  New repository secret**, name it `APP_PASSWORD` and paste the app's access password.

If your API URL differs from `https://outreachos-api-gkmn.onrender.com`, add a repository
**variable** named `API_URL` with your Render URL. GitHub pauses scheduled workflows after 60
days without commits; re-enable them from the **Actions** tab.

## 9. Team accounts

Signed in with the access password, open **Team** in the sidebar and add each rep with their own
email and a temporary password. They sign in with their email; you can still use the access
password (it signs in as an admin). Reps can work every account but can't manage the team or the
scoring weights.

---

## Good to know

- **First load can take about a minute.** Render's free plan sleeps after 15 minutes without
  traffic. The sign-in page shows "Waking up the server…" while it starts. Before a meeting, open
  the site a minute early.
- **Updates deploy themselves.** Every push to `main` redeploys both Render and Vercel.
- **Changing the password:** edit `APP_PASSWORD` in Render. Everyone is signed out and must sign in
  with the new one.
- **If you change `NEXT_PUBLIC_API_URL`,** redeploy on Vercel, because the value is baked in at
  build time.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| "Cannot reach the API" on the website | Check `NEXT_PUBLIC_API_URL` in Vercel matches the Render URL, then redeploy. Make sure `/health` on Render responds |
| Sign-in page spins, then errors | `CORS_ORIGINS` in Render must exactly match the Vercel URL (`https://`, no trailing slash) |
| Render deploy fails at start | Check `DATABASE_URL` is the full Neon string, including `?sslmode=require` |
| "Too many failed attempts" | Wait 15 minutes. Failed sign-ins are rate-limited to stop password guessing |
| Sidebar says "Rules mode" | Expected on the free deployment. AI is only available with Ollama locally, or the paid Claude API (step 6) |
| "Send now" fails | Check the SMTP values; Gmail needs an app password, not your normal password |
| Daily job is skipped | Add the `APP_PASSWORD` repository secret (step 8) |

## Staying free

| Service | Free plan | What happens at the limit |
| --- | --- | --- |
| Render (API) | 750 instance-hours a month. The keep-alive ping uses about 744 h, so this must be your only free Render web service | The service pauses until next month – no charge |
| Neon (database) | Free plan, scales to zero when idle. The keep-alive ping does not touch the database | The database pauses – no charge |
| Vercel (website) | Hobby plan | Requests are limited – no charge |
| GitHub Actions | Unlimited minutes for **public** repositories | If you make the repository private, the 10-minute keep-alive needs more than the 2,000 free minutes; with GitHub's default $0 spending limit the workflows simply stop. Disable *Keep API awake* first |
| Job boards, Google News, Gmail SMTP/IMAP | Free | – |

None of these services charges you unless you add a payment method and upgrade. Don't enter
card details, and the bill stays at zero.
