# Render Free backend + Vercel Hobby frontend

The backend runs FastAPI, SQLite, and the CPU face model on Render. Vercel serves
the existing HTML/CSS/JavaScript and proxies `/api/*` to Render. Camera streams
connect directly to Render with a single-use, 30-second connection ticket.
The operator cookie stays HttpOnly and belongs to the frontend origin, so the
browser does not need third-party cookies. PINs and biometric data are not part
of the frontend bundle.

## 1. Repository

The private repository is [Backinblack2/rollcall-attendance](https://github.com/Backinblack2/rollcall-attendance).
Exclude everything in `.gitignore`, especially `.env`, `data/`, `.venv/`,
`certs/`, and `.setup/`. Both providers need access to that private repository.
Existing local attendance records are not uploaded or migrated by deployment.

## 2. Render

1. Create a Blueprint from the repository, using `render.yaml` in its root.
2. Keep the compute plan **Free**. The Blueprint explicitly sets `plan: free`
   and does not provision a paid disk or database. Do not upgrade automatically.
   Free includes 512 MB RAM; the face model's memory and speed require live
   verification. Local Windows measurements were about 465 MB after synthetic
   inference without the API server; this does not establish Linux memory use
   or prove the full application fits Render Free.
3. For `FRONTEND_ORIGINS`, enter the exact planned production Vercel origin,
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

The checked-in Blueprint uses `/tmp/rollcall/attendance.sqlite3` and
`EPHEMERAL_STORAGE=1`. **This is temporary demo storage. All records and face
templates disappear when Render sleeps, restarts, or redeploys.** The app displays
a persistent reminder to export finalized sessions. Free services sleep after
15 minutes without traffic and take time to wake up. Render's free Postgres is
also temporary: it expires after 30 days. Durable free storage needs a separate
external database and an application adapter; neither is provisioned here.

Keep one instance and one Uvicorn worker because authentication is held in memory.
Restarts require logging in again. Render supplies `RENDER_EXTERNAL_HOSTNAME`
and `RENDER_EXTERNAL_URL` automatically for host validation and camera URLs.
Stay within the free bandwidth/build quotas and do not enable paid add-ons.
See [Render's free-service limitations](https://render.com/docs/free).

## 3. Vercel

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

## 4. Verify the live app

- Visit the Vercel HTTPS address and sign in with Render's `OPERATOR_PIN`.
- Add a test student, create a session, mark attendance manually, close it, and
  export CSV. Ensure student names/records are not accessible while logged out.
- With permission, enroll a student using three samples. Start another session,
  enable the camera, and confirm recognition plus manual correction work.
- With the temporary-storage Blueprint, restart Render and confirm the app's
  demo-storage notice is accurate: records are cleared. Do not use this setup
  for records you need to retain. Verify persistence after any future external
  database integration.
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
