# Deploy GigBid v2

GigBid has two parts:

| Part | What | Where to host | Why |
|---|---|---|---|
| Web (`apps/web`) | React + Vite static site | **Vercel** | Free static hosting with a public URL |
| API (`apps/api`) | FastAPI + LangGraph + SQLite | **Render** or **Railway** (or any VM) | Graph runs take seconds to minutes and need a disk for SQLite checkpoints. Vercel serverless functions time out and have no lasting disk, so the API does not go on Vercel. |

## 1. Push to GitHub

```bash
git init && git add . && git commit -m "GigBid v2"
git remote add origin https://github.com/<you>/gigbid-v2.git
git push -u origin main
```

Check first that `.env` is NOT staged (`git status`). It is in `.gitignore`.
`python scripts/check_no_secrets.py` scans the repo for keys.

## 2. API on Render (or Railway)

1. New -> Web Service -> connect the GitHub repo.
2. Build command: `pip install -e .`
3. Start command: `uvicorn apps.api.main:app --host 0.0.0.0 --port $PORT`
4. Environment variables (set them in the dashboard, never in code):
   - `GIGBID_LLM=open` (or `fake` for a free demo)
   - `OPEN_LLM_API_KEY=<your Groq key>` (base URL defaults to Groq)
   - `GIGBID_MAX_CALLS=200` (cost cap)
   - `GIGBID_SECRET_KEY=<long random string>` (signs login cookies)
   - `REVIEWER_EMAIL` / `REVIEWER_PASSWORD` (reviewer account, set only in the dashboard)
   - `GIGBID_TOKEN_KEY=<Fernet key>` (only for Upwork OAuth)
   - `DATABASE_URL=<postgres url>` (optional; without it SQLite is used. On Render, add a disk
     or the data is lost on each restart.)
5. Open `https://<api>.onrender.com/api/health`. It should return `"api": "ok"`.

Docker alternative: `docker compose -f infra/docker-compose.yml up` on a VM. This was not tested
(Docker is not installed on the dev laptop).

## 3. Web on Vercel

1. New Project -> import the repo -> **Root Directory: `apps/web`**.
2. Framework: Vite. Build: `npm run build`. Output: `dist`.
3. Add `apps/web/vercel.json` with your API URL, so `/api` calls are forwarded to the API. The
   browser then sees a single site, so the login cookie keeps working:

```json
{
  "rewrites": [
    { "source": "/api/:path*", "destination": "https://<api>.onrender.com/api/:path*" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

4. Deploy. Open the Vercel URL, sign up, and run job `up-17707`.

Simpler one-host option: the API also serves the built web app from `apps/web/dist`
(`GIGBID_WEB_DIST`). Run `npm run build` in `apps/web` before deploying to Render, and the Render
URL alone is the public URL.

## 4. Reviewer login

After deploying, create a reviewer account on the public site (or set `REVIEWER_EMAIL` /
`REVIEWER_PASSWORD` on the API host) and send the email and password to
the instructor **privately**. Never put them in the repo.
