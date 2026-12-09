# Local Face Attendance Web App — LLM Build Specification

**Purpose:** Build a one-day college MVP that runs on a PC and uses a webcam in a desktop or mobile browser to recognize enrolled students during a class session. At session end, show a reviewable attendance result and export it.

**Build approach:** Use a pretrained face recognition model. Do not train a neural network from scratch. Enrolled students provide reference samples that become face embeddings; those samples are not a model-training dataset.

**Target setup:** One PC runs the local web server and stores the database. A browser on that PC or a phone on the same private Wi-Fi opens the app and supplies its camera. The PC performs recognition and returns results to the page.

**Reality check:** “Perfect” recognition cannot be promised. Lighting, camera angle, similar faces, occlusion, and spoofing can cause errors. The MVP must include operator review, correction, and a manual attendance fallback.

## 1. Read this first

This is the source of truth for the intended product. If starter code in the workspace only implements command-line or once-per-day attendance, treat it as partial reference code. Change it to meet this session-based web-app specification. Preserve useful recognition/database code, but do not claim the web, mobile camera, or final-results workflow exists until implemented and tested.

### Product in one sentence

An operator starts a named class session, students approach the camera one at a time, the app recognizes enrolled students and records each at most once for that session, and the operator ends the session to review and export present/absent counts.

### Default operating assumption

For the one-day MVP, set a phone or laptop camera at the classroom entrance and have students check in one at a time under steady light. Do not present one laptop or phone camera as reliably identifying every student in a wide classroom at once. If a future multi-person classroom-camera mode is required, make it a separate feature with separate tests and consent review.

## 2. Required MVP features

### Roster and enrollment

- Add students with a unique student ID and display name; list and remove students.
- Enroll each consenting student using 3–5 clear images from the selected browser camera.
- Reject enrollment if zero or multiple faces appear in a sample.
- Create and store face embeddings; discard captured enrollment frames after processing.
- Never automatically enroll an unknown face during attendance.
- Provide an accessible manual attendance option for students who decline biometrics or are not recognized.

### Attendance session

1. Operator selects a course/class title and starts a session.
2. The app snapshots the roster at session start. That snapshot defines the expected class size for this result.
3. Camera preview clearly shows camera status and a visible “camera active / session recording” indicator.
4. Browser sends reduced-size frames for recognition only while the operator has started a session and camera permission is granted.
5. Known people are marked present after repeated consistent matches (for example, at least 3 matching observations across a short time window). Tune and document this rule.
6. A student is counted at most once per session. Later frames do not add duplicate rows.
7. Unknown faces are labeled Unknown and do not affect the attendance count.
8. Operator can review detections, mark a missed student present manually, or undo a mistaken automatic mark before finalizing. Keep an audit trail indicating AI or manual source.
9. Operator ends the session. Stop camera tracks and recognition. Show a final summary:
   - expected students (roster snapshot count)
   - present count and names
   - absent count and names
   - manually corrected count
   - session start/end time
10. Export the finalized result to CSV. Include student ID, name, present/absent, first-seen time, source (AI/manual), and session details.

### UI requirements

- Responsive layout usable on laptop and phone.
- Modern, minimal, professional visual style. **No gradients**, glow effects, or excessive animation.
- Use a plain background, clear typography, consistent spacing, solid accent color, and simple cards.
- Suggested light palette: background #F5F6F8, surface #FFFFFF, text #17202A, muted text #667085, border #E4E7EC, solid blue accent #2563EB. Status colors: green for Present, amber for Review, red for Absent/Error.
- Main navigation: Dashboard, Students, Sessions, Reports.
- Dashboard: New Session action, current session state, today's recent sessions, total students.
- Session screen: title, camera selector, preview, start/stop controls, recognized count, last match/status, present list, unknown/quality warnings.
- Results screen: summary cards, searchable present/absent lists, manual corrections, CSV export.
- Enrollment screen: student ID/name, camera preview, capture progress 0/3 or 0/5, clear retake/cancel.
- Add loading, empty, permission-denied, no-camera, no-face, multiple-face, model-loading, server-offline, and error states.
- Do not put similarity scores or raw embeddings in normal UI. Do not expose student data in public URLs or browser logs.

## 3. Recommended technical stack

| Layer | Recommended choice | Reason |
|---|---|---|
| Backend | Python 3.11 + FastAPI | Simple local API and WebSocket support |
| ASGI server | Uvicorn | Runs the local FastAPI app |
| Frontend | HTML, CSS, vanilla JavaScript | Small, responsive, no front-end build step |
| Camera | Browser MediaDevices getUserMedia | Uses laptop or mobile camera with permission |
| Frame transport | WebSocket, JPEG frames | Local, low-overhead streaming from browser to PC |
| CV | OpenCV + NumPy | Decode/resize frames and handle face regions |
| Face pipeline | DeepFace with FaceNet512 embeddings; OpenCV detector as initial option | Pretrained embedding workflow without custom training |
| Data | SQLite via Python sqlite3 | Local, simple, no database server |
| Tests | pytest + FastAPI TestClient | Service/API checks without a physical camera |
| Export | Python csv module | CSV deliverable |

Use one Uvicorn worker for the MVP so one in-memory model instance and one camera-processing service are shared predictably. Keep inference off the async event loop: use a bounded queue or thread executor, drop stale frames when overloaded, and process a modest sampling rate (start around 1–2 frames/second). The goal is reliable check-in, not video-rate inference.

Do not introduce React, Docker, cloud hosting, a hosted database, or a complicated login system unless the MVP works first and time remains.

## 4. Pretrained model: source and use

Use DeepFace through its official project and PyPI:

- Official repository/API: https://github.com/serengil/deepface
- PyPI package: https://pypi.org/project/deepface/

DeepFace supports FaceNet512 and represents faces as embeddings using its represent API. Install DeepFace and explicitly request the chosen model. Let the library download its required pretrained weights from the upstream source on first model initialization; verify the current official instructions in the repository before implementation. Do not fetch weights from random file-sharing links, commit model weights to Git, or distribute them without checking the model and weight licenses.

First startup may need internet and substantial disk space for Python/TensorFlow packages and model weights. After installation and model download, local inference can run without sending face frames to an online API. Do not call hosted face APIs.

Example integration shape (the coding agent must confirm API details against the installed DeepFace release):

~~~python
from deepface import DeepFace

results = DeepFace.represent(
    img_path=frame_bgr,
    model_name="Facenet512",
    detector_backend="opencv",
    enforce_detection=True,
    align=True,
)
~~~

Do not train/fine-tune the pretrained model for this one-day project. Enrollment samples make reference templates only. Normalize embeddings and compare them consistently (cosine distance is one option). A numeric threshold is model-specific and must not be guessed as “perfect”: calibrate with consented enrolled and non-enrolled test attempts in the actual room, record false accepts/rejections, and keep manual review available.

## 5. Architecture and data flow

~~~mermaid
flowchart LR
    A[Phone or PC browser camera] --> B[HTTPS page and WebSocket]
    B --> C[FastAPI local server]
    C --> D[Face detection and pretrained embedding]
    D --> E[Known student match]
    E --> F[Session attendance service]
    F --> G[SQLite]
    F --> H[Live UI update]
    G --> I[End-of-session summary and CSV]
~~~

1. Operator opens the local site and starts a session.
2. Browser asks for camera permission and streams a downsized frame about once per second over a WebSocket.
3. Backend checks the active session, decodes the frame, detects faces, and creates an embedding.
4. Matching compares against enrolled templates in memory. Require stable repeated matches before calling a student present.
5. Attendance service inserts one row for (session_id, student_id). A database uniqueness constraint blocks duplicates.
6. Backend sends a minimal event to the UI: recognized name/status, event time, present count. Unknown results never modify attendance.
7. On session end, the service stops accepting frames, computes absent students from the roster snapshot, writes final status, and returns the summary.
8. Browser stops all MediaStream tracks. No continuous video is recorded or retained.

If multiple faces are visible in a frame, do not count all automatically for this entry-station MVP. Show “Please check in one at a time” or process one face only with a clear operator review.

## 6. Database design

Use SQLite with foreign keys enabled and parameterized queries.

| Table | Essential fields | Rules |
|---|---|---|
| students | id, student_code UNIQUE, display_name, created_at, active | student_code is the stable roster key |
| face_templates | student_id, embedding_json/blob, created_at | One or more templates per student; no raw face image |
| sessions | id, title, status, started_at, ended_at | status is open or closed |
| session_roster | session_id, student_id | Snapshot copied when session starts; UNIQUE(session_id, student_id) |
| attendance | id, session_id, student_id, first_seen_at, source | UNIQUE(session_id, student_id); source is ai or manual |
| attendance_events | id, session_id, student_id nullable, event_type, created_at, note | Audit automatic match, manual add/remove, and finalization |

Compute Absent as roster snapshot minus the session’s attendance rows. Do not permanently store Absent until the session closes, or derive it from the closed session. If the roster changes later, old session results must remain unchanged.

## 7. Suggested repository structure

~~~text
local-face-attendance/
├── app/
│   ├── main.py                 # FastAPI app, routes, startup/shutdown
│   ├── config.py               # Local settings and paths
│   ├── db.py                   # SQLite setup, migrations/schema
│   ├── schemas.py              # Request/response types
│   ├── api/
│   │   ├── students.py         # Roster/enrollment endpoints
│   │   ├── sessions.py         # Start/stop/results/export endpoints
│   │   └── camera.py           # WebSocket camera frame handler
│   ├── services/
│   │   ├── recognition.py      # Detector, pretrained embedding, matching
│   │   ├── attendance.py       # Deduplication, review, summary
│   │   └── export.py           # CSV creation
│   ├── templates/
│   │   └── index.html          # Responsive single-page shell
│   └── static/
│       ├── app.js              # Camera/session UI and API client
│       └── styles.css          # Minimal no-gradient design
├── tests/
│   ├── test_attendance.py      # Session uniqueness, present/absent math
│   ├── test_students.py        # Roster and enrollment validation
│   ├── test_export.py          # CSV content
│   └── test_api.py             # TestClient routes, mocked recognizer
├── data/                       # Runtime SQLite DB; ignored by Git
├── reports/
│   └── OPERATION_REPORT.md     # AI-generated run/operate report
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
~~~

Keep camera processing and database/session rules outside the frontend. The browser should display decisions made by the backend, not decide identity itself.

## 8. Implementation tutorial for the coding agent

### Phase A — Environment and first inference

1. Check OS, Python, and repository files. Use Python 3.11 virtual environment.
2. Add pinned, tested dependencies to requirements.txt. Avoid upgrading packages blindly after the first successful run.
3. Install DeepFace and run a small smoke script that loads FaceNet512 and embeds a consenting sample image.
4. Confirm the detector returns a face box and one embedding; confirm “no face” is handled as a normal result.
5. Do this before building all screens; dependency/model setup is the main one-day risk.

### Phase B — Database and attendance logic

1. Create the schema above and initialize it on application startup.
2. Implement pure service functions for create session, freeze roster, mark present, manual correction, close session, calculate results, and export.
3. Add tests for duplicate check-in, absent calculation, empty roster, inactive/deleted student behavior, closed-session rejection, and CSV export.
4. Store time in ISO 8601 with timezone; display the PC’s local time. Use a session date and ID rather than “one check-in per calendar day.”
5. Verify a student can attend two different sessions on the same day.

### Phase C — Enrollment and recognition

1. Capture samples through browser camera for student enrollment.
2. Require exactly one face; reject tiny, blurry, or low-quality faces with a useful message.
3. Generate embeddings using one consistent model, detector, alignment, color order, and preprocessing path.
4. Save embeddings, not raw enrollment images. Keep the model initialized once at app startup.
5. Compare a live embedding with the roster. Require repeated stable matches and a short per-student cooldown.
6. Tune on test attempts, set an unknown state for uncertain matches, and send uncertain cases to operator review.
7. Keep threshold and processing frequency configurable. Explain calibration results in the report.

### Phase D — Web app, camera, and session UI

1. Serve the HTML/CSS/JS app from FastAPI so frontend and API share one origin.
2. Use navigator.mediaDevices.getUserMedia({video: {facingMode: {ideal: "environment"}}, audio: false}) on mobile; provide a camera selector for devices with more than one camera.
3. Draw video frames to a small canvas, downscale (e.g. 640×480), JPEG encode, and send only while session status is open. Stop tracks on Stop, End Session, page exit, and socket error.
4. Use a WebSocket at the same origin, with clear reconnect/error handling. Bound frame queue size and drop old frames to prevent lag.
5. Prevent a second session from starting while one is open. Disable recognition when no session is open.
6. Render each recognized event once. Keep present count derived from backend state, never from repeated frame events.
7. Add review/correction controls, End Session confirmation, final summary, and CSV button.
8. Implement the visual style in Section 2 exactly: compact, clear, no gradients, responsive.
9. Add an explicit camera permission explanation and visible camera/session status. Do not silently start the camera.

### Phase E — Run and verify

1. Run unit tests, API tests, lint/syntax checks if configured, then the app.
2. Test webcam from the PC browser.
3. Test smartphone camera over the same Wi-Fi after configuring trusted local HTTPS (Section 10).
4. Test end-to-end with consenting volunteers: known students, unknown visitor, duplicate appearance, low light, no face, multiple faces, manual correction, close session, CSV.
5. If a physical phone/webcam or trusted local certificate is unavailable, document that test as not run. Never claim it passed.
6. Fix issues, rerun relevant checks, and generate reports/OPERATION_REPORT.md.

## 9. Efficient build prompt for any LLM

Give the coding agent the complete repository and this file. This prompt is intentionally short; the requirements in this document are the detailed specification.

~~~text
Read WEBCAM_ATTENDANCE_MVP_GUIDE.md completely, then inspect the whole repository. Build the specified local-first, session-based student attendance web app in the existing repo. Use the smallest working stack described in the spec; reuse good code, replace conflicting daily-only/CLI-only behavior, and do not train a model. Implement enrollment, mobile/PC browser camera, pretrained face embeddings, session roster snapshot, deduplicated check-in, manual review/correction, end-session present/absent summary, and CSV export. Keep UI responsive and minimal with no gradients. Keep video local and ephemeral; store templates and attendance in SQLite. Implement and run meaningful tests without requiring a real camera; report camera tests honestly. Make the project runnable on a local PC and explain same-Wi-Fi phone access, including HTTPS/certificate setup needed for browser camera permissions. Fix failures, then create reports/OPERATION_REPORT.md with setup, commands, operation, model source/cache, PC and mobile localhost/LAN access, test results, troubleshooting, privacy/data deletion, and limits. Do not claim success for anything not built or tested. Prioritize a working MVP over extra features.
~~~

If the user asks for actual implementation, use the requirements here as the acceptance contract. Do not answer with only a plan or more prompts; make and test the code changes.

## 10. Local hosting on a PC and using a phone camera

### PC browser on the same computer

1. Start the local server bound to loopback for PC-only use.
2. Open the local address shown by the app in Chrome/Edge/Firefox.
3. Allow camera permission when asked.
4. Create/select roster, start a session, test recognition, end session, review results, and export.
5. Keep the terminal open while using the app. Stop the server with Ctrl+C.

Example development run:

~~~powershell
# Windows PowerShell, in the repository root
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
~~~

Then visit http://127.0.0.1:8000 on the PC. The project’s README should provide equivalent macOS/Linux commands.

### Phone browser over the same private Wi-Fi

Phone camera access has an important browser constraint: getUserMedia requires a secure context and user permission. localhost is treated as secure on the PC, but a phone opening http://192.168.x.x is normally an insecure LAN origin and may not get camera access. See the official MDN documentation below.

For development, use a locally trusted HTTPS certificate:

1. Connect the phone and PC to the same trusted private Wi-Fi. Find the PC's LAN IP.
2. Use mkcert from its official repository to create a development certificate whose subject names include localhost, 127.0.0.1, and the PC LAN IP.
3. Configure Uvicorn/FastAPI to serve that certificate and bind to the LAN interface.
4. Install/trust the mkcert root CA on the phone following its current OS-specific instructions. Do not copy or share the root CA private key.
5. Allow the selected port through the PC firewall only on the private network, then open the HTTPS LAN address from the phone.
6. Grant camera permission and choose the rear camera. Confirm that the UI shows the connected camera and that results appear on the PC.
7. Stop the app and remove the test certificate/CA from the phone when finished if it is no longer needed.

Example command shape; replace <PC_LAN_IP> and certificate paths with real values:

~~~powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --ssl-keyfile certs/local-key.pem --ssl-certfile certs/local.pem
~~~

Do not port-forward the router or expose this prototype to the public internet. The application is intended for one trusted local network and one operator. HTTPS configuration and mobile trust vary by operating system/browser; the operation report must list the exact tested steps. If trusted HTTPS on the phone is not feasible in the project time, use the PC webcam for the live demo and report mobile camera testing as blocked, rather than claiming plain HTTP LAN works.

### Local-only model and data

- Model weights download once from the pretrained model's upstream source when initialized, then remain in the local model cache.
- Student templates, session data, and exports remain under the local data folder. Do not upload them.
- Keep the host on private/loopback interfaces for ordinary use. If temporarily binding to 0.0.0.0 for phone access, keep the network private, firewall the port, require an operator PIN, and stop the server after the session.
- No camera frames or enrollment photos should be written to disk by default.

## 11. Testing and acceptance checklist

### Automated tests

- [ ] Session creation stores title, start time, and frozen roster.
- [ ] A student can be checked in only once within a session.
- [ ] The same student can attend two separate sessions on one date.
- [ ] Closed sessions reject further automatic or manual check-ins.
- [ ] Unknown/low-confidence face results never create attendance.
- [ ] Present and absent sets partition the frozen roster with no duplicates.
- [ ] Manual correction is visible in attendance source/audit events.
- [ ] Enrollment rejects zero/multiple face samples and duplicate student IDs.
- [ ] CSV has correct session, student, status, time, and source fields.
- [ ] API reports camera/session errors without crashing.
- [ ] Tests use mocked embeddings/model; no camera or model download needed.

### Manual camera tests

- [ ] PC browser grants camera access and can start/stop.
- [ ] Phone rear camera works over trusted HTTPS on same Wi-Fi, if available.
- [ ] One enrolled student is recognized across repeated frames but counted once.
- [ ] Unknown person remains Unknown.
- [ ] Two faces at the check-in point trigger clear guidance.
- [ ] Covering face/turning away does not cause a new check-in.
- [ ] Poor lighting/blur produces a review/unknown state instead of a forced match.
- [ ] Stopping the session disables camera tracks and recognition.
- [ ] Final counts and CSV match the roster and attendance rows.
- [ ] Manual corrections update the final result.
- [ ] Closing/restarting app does not corrupt the SQLite database.

### Definition of done

The MVP is done when a consenting test roster can be enrolled; an operator can start one session in a browser; a PC or phone camera can submit frames locally; confirmed known students are added once; unknowns are not counted; the operator can correct missed/wrong results; the session can be closed; present/absent names and counts are correct; a CSV exports; the tests pass; and another person can operate it using reports/OPERATION_REPORT.md.

## 12. One-day schedule

| Time | Work | Completion check |
|---|---|---|
| 0:00–1:00 | Inspect repo, create venv, install dependencies | DeepFace imports and model smoke test succeeds |
| 1:00–2:00 | SQLite schema and attendance/session logic | Unit tests pass for dedupe, roster snapshot, results |
| 2:00–3:30 | Enrollment, model integration, match confirmation | Small consenting roster gets embeddings |
| 3:30–5:30 | FastAPI page, responsive UI, PC browser camera | Start/stop and live status work |
| 5:30–6:30 | Manual review, session summary, CSV | Present/absent result correct |
| 6:30–7:30 | Test, fix, report, rehearse | Acceptance checklist reviewed |
| Remaining time | Same-Wi-Fi mobile HTTPS camera setup | Test and document, or record as unverified/blocked |

Do not sacrifice the basic working PC demo to spend the entire day on phone certificate setup. Mobile camera support is required in the design; if secure local HTTPS becomes the blocker, state that clearly in the report and deliver the PC camera path.

## 13. Report the AI must generate

Create reports/OPERATION_REPORT.md as a separate deliverable. It must be specific to the code actually built and include:

1. Project purpose and features that work.
2. Architecture and concise explanation of each source file.
3. Environment and exact tested Python/package versions.
4. Exact install, model warm-up, start, stop, and reset commands for Windows; add macOS/Linux if tested.
5. Exact PC browser address and camera permission steps.
6. Exact phone-on-Wi-Fi HTTPS/certificate steps, tested OS/browser, and limitations. Mark as not tested if it was not tested.
7. Enrollment instructions and how to run/check/end/export a session.
8. How present/absent totals are calculated and how to correct results.
9. Model name, official source, automatic download/cache location as observed, and weight/license notes.
10. Automated test commands/results and manual camera test matrix with pass/fail/not run.
11. Troubleshooting for Python/TensorFlow install, model download, camera denied, insecure origin, firewall, unknown/misidentified faces, and SQLite path.
12. Local data locations, how to export, back up, and delete the database/templates/CSV.
13. Privacy/consent safeguards, limitations, and recommendations before real use.
14. Known bugs and honest next steps.

The report must not say “perfect”, “production ready”, “fully accurate”, or “mobile tested” unless the evidence supports the exact claim.

## 14. Privacy and safe college use

Face embeddings and student identities are biometric/personal information. The Nepal Privacy Act 2075 is an official starting point for reviewing consent, purpose limitation, and protection of personal data. This project guide is not legal advice.

- Tell every participant what is captured, why, where it is stored, and when it will be deleted; obtain informed permission before enrollment and attendance processing.
- Provide equivalent manual attendance for anyone who declines or cannot be recognized. Do not lower marks or punish someone because the model failed.
- If participants include minors, obtain instructor/guardian approval and follow institutional policy before collecting any biometric data.
- Do not record or retain continuous video. Process sampled frames in memory and discard them.
- Store embeddings, IDs, names, and attendance only locally; restrict access to the operator. Add an operator PIN for LAN access.
- Set a clear retention/deletion period. Include a delete-all-data action and explain its effect.
- Never expose the server to the public internet, port-forward it, or push real student data/model outputs to a public repository.
- Do not claim liveness detection unless implemented and tested against print and screen replay attacks.
- Keep an audit trail for manual changes; let a human verify the final attendance before submission.

## 15. Troubleshooting guide

| Problem | Likely cause | Response |
|---|---|---|
| DeepFace/TensorFlow install fails | Unsupported Python/package combination or incompatible environment | Use clean Python 3.11 venv, upgrade pip, install only project requirements; record exact error |
| First launch is slow | Weights downloading or model initializing | Keep network available for first launch; wait, then retry |
| Camera permission missing | Browser permission denied or insecure origin | Re-enable permission; use localhost on PC or trusted HTTPS on phone |
| Phone camera fails on LAN HTTP | LAN IP is not treated as secure by browser | Configure local trusted HTTPS; do not suggest user grant insecure camera access |
| Phone cannot reach server | Different Wi-Fi, wrong IP, firewall or server bound to loopback | Same private Wi-Fi, bind 0.0.0.0 only for local test, allow private-network port |
| Frames lag | Frames queued faster than CPU inference | Lower sampling rate/resolution, drop stale queued frames, initialize one model |
| Known student is Unknown | enrollment quality, pose, lighting, threshold | Retake samples with consent; improve light; measure test outcomes; manual mark |
| Wrong person is recognized | false accept, similar appearance or loose threshold | Keep result in review, tighten threshold based on measured samples, manual correction |
| Whole class is not counted | webcam is too wide/far or faces are small | Use one-at-a-time entrance workflow and camera at face level |
| Absent count changes after roster edit | no session roster snapshot | Copy roster into session_roster when session starts; calculate from snapshot |
| Duplicate rows appear | missing database uniqueness rule | Add UNIQUE(session_id, student_id); make insert idempotent |
| App starts but dashboard is blank | route/static mount or browser console issue | Check server logs, network tab, template/static paths, and route tests |

## 16. References (official or primary sources)

- DeepFace repository, supported models and embedding/detection APIs: https://github.com/serengil/deepface
- DeepFace on PyPI: https://pypi.org/project/deepface/
- FastAPI manual server run guide: https://fastapi.tiangolo.com/deployment/manually/
- MDN getUserMedia: permission and secure-context requirements: https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia
- mkcert official project for locally trusted development certificates: https://github.com/FiloSottile/mkcert
- Nepal Law Commission, Privacy Act 2075: https://lawcommission.gov.np/content/12261/12261-the-privacy-act-2075/

## 17. Final copy-paste prompt

~~~text
Read WEBCAM_ATTENDANCE_MVP_GUIDE.md and inspect the entire repository. Build and test the session-based local attendance web app to the specification, reusing working code. Implement consent-based enrollment, pretrained face embeddings, PC/mobile browser camera, session roster snapshots, deduplicated check-in, unknown-face handling, manual review/correction, present/absent results, and CSV export. Use SQLite; keep frames local and temporary. Use a responsive minimal UI with no gradients. Do not train a model or claim untested features work. Run relevant tests, fix failures, and create reports/OPERATION_REPORT.md with exact install/run/operate instructions, model source, local PC and same-Wi-Fi mobile HTTPS setup, test results, troubleshooting, data deletion, privacy safeguards, and known limits. Finish with a concise summary of files changed, commands/tests run and their results, and how to launch the app.
~~~
