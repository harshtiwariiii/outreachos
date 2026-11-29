# Deploy OutreachOS for free

The app ends up as three free services, all signed in with your GitHub account:

| Piece | Service | What it runs |
| --- | --- | --- |
| Database | [Neon](https://neon.tech) | Postgres, so your data survives restarts |
| Backend API | [Render](https://render.com) | FastAPI, configured by [`render.yaml`](../render.yaml) |
| Website | [Vercel](https://vercel.com) | The Next.js frontend |

Allow about 15–20 minutes. No credit card is needed for the free tiers.

> **AI on the free tier:** free hosts have no GPU, so the hosted app runs the agents in **rules mode**.
> Scoring, research briefs and emails all still work, using the transparent formulas shown on the
> *How scoring works* page. The sidebar will say "Rules mode". For full AI, run the app locally with
> Ollama.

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
