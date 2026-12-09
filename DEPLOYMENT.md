# Render Free + Vercel Hobby + Neon Free

## Live deployment

- App: https://rollcall-attendance-two.vercel.app
- Backend: https://rollcall-backend-r1qu.onrender.com
- Database: [Neon round-tooth-11585203](https://console.neon.tech/app/projects/round-tooth-11585203/), non-expiring `production` branch.
- Plans: Vercel Hobby and Render Free; no paid disk or Render database.
- Operator PIN: `data/cloud_operator_pin.txt` on the operator's PC (excluded from Git).
- Source mode: the private source snapshot fallback described below. GitHub
  changes do not automatically deploy until Git sync is repaired or a fresh
  snapshot is uploaded.

Live checks passed for login, authenticated API access, rejected foreign origins,
secure operator cookies, persistent Neon storage, model readiness, the direct
camera WebSocket, session finalization, CSV export, and logout. Synthetic check
records were removed. Real student recognition accuracy still needs consented
testing with the actual camera and room.

The backend runs FastAPI and the CPU face model on Render, with durable PostgreSQL
storage in the existing Neon Free project. Vercel serves
the existing HTML/CSS/JavaScript and proxies `/api/*` to Render. Camera streams
connect directly to Render with a single-use, 30-second connection ticket.
The operator cookie stays HttpOnly and belongs to the frontend origin, so the
browser does not need third-party cookies. PINs and biometric data are not part
of the frontend bundle.

## 1. Repository

The private repository is [Backinblack2/rollcall-attendance](https://github.com/Backinblack2/rollcall-attendance).
Exclude everything in `.gitignore`, especially `.env`, `.env.local`, `.tools/`, `data/`, `.venv/`,
`certs/`, and `.setup/`. Both providers need access to that private repository.
Existing local attendance records are not uploaded or migrated by deployment.

## 2. Neon database

The linked project is [round-tooth-11585203](https://console.neon.tech/app/projects/round-tooth-11585203/)
in organization `org-hidden-bird-48442770`. Neon CLI setup populated `.env.local`
with `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct). The app reads
`.env.local`, then `.env`; actual environment variables take priority over both.
Keep the default branch for the permanent app; temporary test branches may expire.

The Python app uses `pg8000`, TLS with certificate verification, and a dedicated
`rollcall` schema. Application requests use the pooled URL; initial schema setup
uses the direct URL. It creates only its own schema and tables. Local SQLite
remains available when `DATABASE_URL` is unset. Tests and smoke fixtures explicitly
isolate their databases so they do not write into the app's Neon schema.

Neon Free has no fixed trial expiry, subject to the provider's free quotas and
account policies. Render sleeping or restarting does not delete Neon records.
Export reports and keep independent backups of any records you must retain.
See [Neon Free pricing and limits](https://neon.com/pricing).

## 3. Render

1. Create a Blueprint from the repository, using `render.yaml` in its root.
2. Keep the compute plan **Free**. The Blueprint explicitly sets `plan: free`
   and does not provision a paid disk or database. Do not upgrade automatically.
   Free includes 512 MB RAM; the face model's memory and speed require live
   verification. Local Windows measurements were about 465 MB after synthetic
   inference without the API server; this does not establish Linux memory use
   or prove the full application fits Render Free.
3. Set `DATABASE_URL` and `DATABASE_URL_UNPOOLED` as private Render environment
   variables using the values from `.env.local`. Never put these values in
   `render.yaml`, Vercel, source files, or chat. The cloud app refuses to start
   without `DATABASE_URL`, so a missing secret cannot silently create temporary
   storage. For `FRONTEND_ORIGINS`, enter the exact planned production Vercel origin,
   for example `https://rollcall-attendance.vercel.app` (no trailing slash).
   Update this after Vercel assigns the actual address if it differs.
4. Deploy. The first Docker build installs the model dependencies and downloads
   model weights. A failed warmup fails the build. Later launches use the weights
   baked into the image.
5. Record the actual Render HTTPS URL. Check its `/healthz` endpoint for HTTP 200.
   `model: loading` is temporary; `model: ready` confirms recognition is available.
   `model: error` requires inspecting Render logs; manual attendance still works.
6. Retrieve the generated `OPERATOR_PIN` from the service's Environment page.
   Keep it private. You can replace it with a strong operator password; the login
   accepts up to 128 characters even though the UI calls it a PIN.

The Blueprint requires the external Neon connection. It does not create Render
Postgres or use Render's ephemeral filesystem for attendance. Render Free still
sleeps after 15 minutes without traffic and takes time to wake up; attendance
records and face templates remain in Neon. The app does not show the temporary
demo-storage notice when connected to PostgreSQL.

Keep one instance and one Uvicorn worker because authentication is held in memory.
Restarts require logging in again. Render supplies `RENDER_EXTERNAL_HOSTNAME`
and `RENDER_EXTERNAL_URL` automatically for host validation and camera URLs.
Stay within the free bandwidth/build quotas and do not enable paid add-ons.
See [Render's free-service limitations](https://render.com/docs/free).

### Direct source snapshot fallback

If Render's GitHub connection cannot fetch the private repository, the app can
also run on Render's native Python 3.11 runtime using a private source snapshot.
The deployment helper uploads only the reviewed source manifest as compressed
environment-variable chunks. A small build command extracts that snapshot and
runs `scripts/render_native_build.py`. Database credentials remain separate
environment variables. This build uses headless OpenCV and saves model weights
in the build artifact for subsequent launches.

The fallback uses Render's public FastAPI scaffold only to initialize the build;
the deployed application is the private uploaded Rollcall source. Automatic
deploys from the scaffold are disabled. To publish later code changes, upload
a fresh snapshot and trigger a deploy, or repair Git sync and switch back to
the repository-backed Docker configuration above. The service still uses Free
compute and the external Neon database.

## 4. Vercel

1. Use the **Hobby** plan and import the same GitHub repository. Leave Root Directory at the repository root
   and Framework Preset as **Other**. `vercel.json` defines installation and build
   commands; Vercel does not install the Python dependencies.
2. Set the Production environment variable `BACKEND_URL` to the actual Render
   origin, for example `https://rollcall-backend.onrender.com`.
3. Deploy. `scripts/build_frontend.mjs` generates `.vercel/output/` using the
   [Vercel Build Output API](https://vercel.com/docs/build-output-api).
4. Copy the actual production origin into Render's `FRONTEND_ORIGINS` and save
   the environment change. Multiple trusted origins may be comma-separated.
   Add exact custom domains or preview deployment origins individually when
   needed. Avoid allowing every `*.vercel.app` site.

The API proxy follows Vercel's [external routing support](https://vercel.com/docs/routing/rewrites).
If Render uses a custom domain, set `PUBLIC_BACKEND_URL` and `ALLOWED_HOSTS` there
and use the same HTTPS origin for Vercel's `BACKEND_URL`, then redeploy both.
The frontend content security policy permits camera connections to that origin.

## 5. Verify the live app

- Visit the Vercel HTTPS address and sign in with Render's `OPERATOR_PIN`.
- Add a test student, create a session, mark attendance manually, close it, and
  export CSV. Ensure student names/records are not accessible while logged out.
- With permission, enroll a student using three samples. Start another session,
  enable the camera, and confirm recognition plus manual correction work.
- Restart Render, sign in again, and confirm the same students, attendance,
  session results, and templates are still present in Neon.
- Confirm another website origin cannot make API or camera connections.

Local verification commands:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.check_browser
```

To inspect a Vercel build locally (Node.js 20+):

```powershell
$env:BACKEND_URL = 'https://YOUR-ACTUAL-SERVICE.onrender.com'
node scripts/build_frontend.mjs
```

Provider references: [Render Blueprints](https://render.com/docs/blueprint-spec),
[Render disks](https://render.com/docs/disks), [Render pricing](https://render.com/pricing).
Local use through `run.bat` continues to work.
With the linked `.env.local`, local use also connects to Neon. Clear
`DATABASE_URL` in the process environment to use the original local SQLite file.
Existing local records have not been migrated automatically.
