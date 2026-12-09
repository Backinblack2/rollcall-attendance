# Rollcall operation report

Verified on 2026-10-02. This report describes the code in this workspace.

## 1. Delivered behavior and verification limits

The app provides an operator PIN, responsive Dashboard/Students/Sessions/Reports views, student creation/removal, consent-based three-sample enrollment, browser camera selection, session roster snapshots, repeated face-match confirmation, manual add/undo with audit events, locked final results and CSV downloads. Biometrics can be withdrawn per student. Reports contains a delete-all-records action.

Automated service/API tests and a real Chrome workflow passed. The actual FaceNet512 model loaded, generated a 512-dimensional embedding from synthetic pixels, and rejected a blank frame. The production API passed a smoke check using that real model and blank frames.

**Real student recognition, room calibration, a physical webcam and phone HTTPS camera access have not been tested.** The field-demo part of the guide's definition of done still requires consenting volunteers and physical devices. The simulated camera tests do not establish recognition accuracy.

## 2. Architecture and files

Browser camera -> same-origin JPEG WebSocket -> FastAPI -> DeepFace FaceNet512/OpenCV -> attendance service -> SQLite -> live UI/results/CSV.

One Uvicorn worker owns one initialized model. Inference runs in one executor thread. A shared admission lock rejects busy work instead of accumulating inference requests. The browser waits for each acknowledgement before sending the next frame, and the launcher bounds the WebSocket receive queue to one message.

| File | Responsibility |
| --- | --- |
| app/main.py | App factory/lifespan; PIN and cookie authentication; enrollment, roster, session, correction, reset/export APIs; WebSocket camera handler; static serving and origin checks |
| app/config.py | Environment settings, paths, match/confirmation/frame-rate validation |
| app/db.py | SQLite schema, foreign keys, transactions, one-open-session index, uniqueness constraints, reset/vacuum |
| app/services/attendance.py | Student/template operations, frozen rosters, deduplication, manual overrides, audit events, results |
| app/services/recognition.py | JPEG validation, face quality checks, pretrained embedding, cosine matching and repeated-match confirmation |
| app/services/export.py | Finalized CSV generation, UTF-8 BOM, spreadsheet formula protection |
| app/run.py | Opens the ready local page, displays the sign-in PIN, and starts one worker with bounded WebSocket settings |
| app/static/index.html | Accessible app shell, forms, camera and results panels |
| app/static/styles.css | Responsive solid-color interface without gradients or animation |
| app/static/app.js | API calls, camera lifecycle, ephemeral capture buffers, WebSocket flow, review/export/navigation |
| scripts/setup.ps1, setup.bat | One-step Python/package/model setup; logs failures and reuses existing installations |
| scripts/check_install.py | Offline check of Python architecture/version and pinned package versions |
| scripts/run.ps1, run.bat | Windows launch helpers; automatic setup when needed |
| scripts/warmup.py | Initializes FaceNet512/OpenCV and lists the observed weight cache |
| scripts/smoke_model.py | Actual model inference on synthetic pixels and blank-frame rejection |
| scripts/smoke_app.py | Production API/lifespan/model smoke check with temporary data |
| scripts/check_browser.py | Headless Chrome workflow, fake media device, screenshots and JSON evidence |
| scripts/browser_fixture.py | Synthetic recognizer used only by the browser smoke test |
| tests/conftest.py | Temporary database/API fixtures and mocked embeddings |
| tests/test_attendance.py | Snapshot, deduplication, corrections, consent withdrawal, concurrency, reset and restart checks |
| tests/test_recognition.py | Matching, ambiguity, confirmation, JPEG bounds, embedding and quality validation |
| tests/test_export.py | Session/attendance CSV content and formula protection |
| tests/test_api.py | Authentication/origins, enrollment atomicity, errors, camera events and closed-session races |
| tests/test_launcher.py | Real HTTP startup, browser-open callback, generated/configured PIN login and busy-port message |
| requirements.txt | Pinned application dependencies, official CPU PyTorch index |
| requirements-dev.txt | Optional Playwright browser-test dependency |
| requirements-lock-windows.txt | Exact installed Windows package versions, including browser-test tools |
| .env.example, .gitignore, pytest.ini, README.md | Configuration example, runtime exclusions, test setup and quick start |

Runtime modules are deliberately small; API routes share app/main.py rather than separate router files.

## 3. Environment and dependency choice

Host platform reported by Python: Windows-10-10.0.26200-SP0, x64. Python 3.11.9 was installed using the signed official Python Software Foundation installer. The workspace initially contained only the build guide.

| Package | Installed version |
| --- | --- |
| FastAPI / Uvicorn | 0.115.12 / 0.34.2 |
| NumPy / OpenCV | 1.26.4 / 4.11.0.86 |
| DeepFace / PyTorch CPU | 0.0.101 / 2.6.0+cpu |
| pandas | 2.2.3 |
| TensorFlow / tf-keras / Keras | 2.15.1 / 2.15.1 / 2.15.0 |
| pytest / httpx | 8.3.5 / 0.28.1 |
| Pydantic / Starlette | 2.13.5 / 0.46.2 |
| Playwright / tested Chrome | 1.51.0 / 154.0.8037.95 |
| python-dotenv | 1.1.0 |

The initial pandas 3.0.6 and TensorFlow 2.16.2 setup encountered Windows Application Control DLL blocks. Pinning pandas fixed its import. Both TensorFlow 2.16.2 and 2.15.1 were blocked in native imports.

The successful configuration uses **DeepFace's official PyTorch FaceNet512 backend** through DEEPFACE_BACKEND_ENGINE=pytorch. This preserves the guide's pretrained model and embedding workflow. TensorFlow/Keras remain installed because this DeepFace release still declares them in package metadata; the app does not select that engine by default. No Windows security policy was changed.

The installed backend implementation and weight source were inspected against the [official DeepFace project](https://github.com/serengil/deepface). CPU PyTorch was installed from its [official package index](https://download.pytorch.org/whl/cpu).

## 4. Install, warm up, run and stop

### Simple setup for Windows users

On this PC, **double-click run.bat**. The browser opens automatically after the server starts. Enter the PIN shown in the Rollcall window. Keep the window open; Ctrl+C stops the app.

On another PC, double-click setup.bat once, wait for Setup complete, then double-click run.bat. Setup finds an existing 64-bit Python 3.11 runtime or downloads the signed official Python 3.11.9 installer and installs it for the current Windows account. It creates .venv, installs missing pinned packages, checks compatibility and prepares the face model. It preserves existing .env and attendance records. A copied or incompatible .venv is moved aside into .setup before a fresh environment is created; the old environment is not deleted. The installer source is the [official Python release](https://www.python.org/downloads/release/python-3119/).

Equivalent two commands from the project folder:

```powershell
.\setup.bat
.\run.bat
```

Later use needs only run.bat. It invokes setup automatically if the environment or pinned packages are missing. Setup failures show a short message and save diagnostic details in .setup/setup.log. Existing packages and cached weights are reused.

**Verified on this PC:** setup.bat and setup.ps1 -CheckOnly both completed successfully with the existing environment and cached model. The new first-install automation branch was inspected but not rerun on a blank PC. The original signed installer, dependency installation and model download had been tested during the initial build.

Launcher integration checks verified a ready HTTP page, one browser-open callback, working configured/generated PINs, and a friendly busy-port error. The real run.bat was tested through cmd.exe from a different working directory, including paths containing spaces. Configured/generated PINs, argument forwarding and browser-open failures were checked. In VS Code, use Terminal > New Terminal and type .\run.bat; double-click launching uses Windows File Explorer. The browser callback was replaced during tests to avoid opening a GUI; the automatic OS browser action was not exercised in these checks. To start without opening the browser, use .venv\Scripts\python.exe -m app.run --no-browser.

### Manual installation and advanced commands

Run commands from C:\Users\Saugat\webcam wala.

This workspace already has .venv. To create another Windows environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m scripts.warmup
```

If py is unavailable on this PC:

```powershell
& 'C:\Users\Saugat\AppData\Local\Programs\Python\Python311\python.exe' -m venv .venv
```

To reproduce this Windows environment, including development tools, use requirements-lock-windows.txt instead of requirements.txt. The lock includes the official PyTorch CPU index.

Optional configuration:

```powershell
Copy-Item -LiteralPath .env.example -Destination .env
```

Set a private OPERATOR_PIN if desired. Otherwise startup generates a six-digit PIN in data/operator_pin.txt. Do not commit .env or the PIN file.

Start:

```powershell
.\.venv\Scripts\python.exe -m app.run
```

Equivalent tested server options:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log --ws-max-size 600000 --ws-max-queue 1
```

Keep the terminal open. Ctrl+C stops the server. run.bat and scripts/run.ps1 are launch helpers. The PowerShell helper may be subject to your local script execution policy; the direct Python command needs no script-policy change.

Linux shell equivalents are documented in README.md but were not tested. macOS package wheels and camera operation were not tested.

## 5. PC browser operation

1. Double-click run.bat. The browser opens to http://127.0.0.1:8000 automatically.
2. Enter the PIN displayed in the Rollcall window. The generated PIN is also stored in data/operator_pin.txt.
3. Sign in. A model badge shows loading, ready or unavailable.
4. Camera access starts only after Enable camera. Accept the browser permission prompt.
5. Select a different camera if needed. The visible indicator distinguishes enrollment from session processing.
6. Stop camera, Stop camera & review, navigation, hiding/leaving the page, logout, socket failure and finalization stop media tracks.

Browser permission denial, no camera, insecure origin and device-in-use errors have dedicated messages. If the server goes offline, camera tracks stop; the page's periodic refresh retries the API after connectivity returns.

## 6. Phone on private Wi-Fi - not physically tested

No phone OS/browser or local certificate trust configuration was available for verification. The following is a setup procedure, **not a passed test**.

A phone opening HTTP at the PC's LAN IP normally has no secure camera context. Use localhost on the PC or trusted HTTPS on the phone. See [MDN getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).

1. Put the PC and phone on the same trusted private Wi-Fi. Run ipconfig on the PC and identify its Wi-Fi IPv4 address.
2. Obtain mkcert from its [official releases/instructions](https://github.com/FiloSottile/mkcert). Windows instructions offer Chocolatey, Scoop or a prebuilt binary.
3. Create the certificate. Replace the example IP with the actual PC IP:

```powershell
New-Item -ItemType Directory -Force -Path certs
mkcert -install
mkcert -cert-file certs/local.pem -key-file certs/local-key.pem localhost 127.0.0.1 192.168.1.20
mkcert -CAROOT
```

4. Transfer only rootCA.pem from the printed CA directory to the phone. Keep rootCA-key.pem private on the PC.
5. On iOS, install the downloaded certificate profile, then enable its trust under Settings > General > About > Certificate Trust Settings. See [Apple's certificate trust instructions](https://support.apple.com/en-us/102390).
6. On Android, install the CA certificate through the device's certificate/security settings; menu names and managed-device restrictions vary. See [Google Pixel certificate instructions](https://support.google.com/pixelphone/answer/2844832?hl=en). Confirm the browser actually trusts the page before camera use.
7. Start LAN mode:

```powershell
.\.venv\Scripts\python.exe -m app.run --lan --cert certs/local.pem --key certs/local-key.pem
```

8. If Windows Firewall prompts, allow the Python server only on Private networks. Keep Public network access disabled. The server port is 8000. No firewall rules were changed during this build.
9. Open https://192.168.1.20:8000 using the actual IP, enter the operator PIN and enable the rear camera. Refresh the session on the PC to see shared counts.
10. Stop the server after class and remove the test CA from the phone if no longer needed. Do not port-forward the router.

The launcher rejects LAN mode without certificate and key paths. The host allowlist discovers local IPv4 addresses; add a hostname/IP to ALLOWED_HOSTS in .env if needed, then restart. IP changes require a matching certificate.

Certificate files/keys are ignored by Git. If phone trust cannot be configured in time, use the PC camera and record phone testing as not run.

## 7. Enrollment and running a session

Add a unique student ID and display name under Students. Manual-only students remain in the expected roster without face templates.

Before enrollment, explain the purpose, local storage, retention/deletion date and equivalent manual option. Obtain informed permission. Select Enroll, tick the permission checkbox and enable the camera. Capture three samples: front view and small left/right turns under steady light. Each sample is validated; Retake all clears pending samples. Save enrollment commits all templates atomically. A failed reenrollment preserves the previous template set.

Exactly one face is required. Tiny faces, blur and poor exposure are rejected. Pending images stay in browser memory and are cleared on save/cancel/page hiding. Server frames are processed in memory; only normalized templates are saved.

Start a named class in Sessions. The active roster is copied immediately. Then enable the camera. Check in one consenting student at a time at face level. Unknown/ambiguous/quality results do not create attendance. Do not process students who declined; mark them manually.

Stop camera & review keeps the session open for correction. End & finalize stops camera processing and locks the result. Export CSV downloads the file through the browser.

## 8. Counts, overrides and exports

Expected = session_roster row count. Present = unique attendance row count. Absent = expected minus present. Snapshot IDs, names and codes stay fixed even if a student is removed from future rosters.

One open session is enforced in SQLite. UNIQUE(session_id,student_id) prevents duplicate check-ins; separate sessions on the same day are allowed. Database operations use foreign keys, parameterized SQL and transactions.

Manual Mark present sets source=manual and adds an audit event. Undo removes the mark, records the correction and blocks automatic reinstatement for this session. If the camera sees an excluded enrolled student again, it reports the manual review instead of adding attendance. Corrected count means distinct students with at least one manual add/remove event, including manually absent students.

Finalize records ended_at and an audit event. Both automatic and manual changes are rejected thereafter. Choose review/corrections before finalizing.

CSV includes session ID/title/start/end, student ID/name, present/absent, first-seen time, AI/manual source and manual override. Absent uncorrected students have blank source/time. Formula-like IDs/names are escaped for spreadsheets. Times are stored in UTC ISO 8601 with offset; the browser displays its local timezone.

## 9. Model, cache and calibration

Model: Facenet512, 512 dimensions, pretrained. Detector: OpenCV. Enrollment and live inference use the same BGR extraction, alignment and embedding path, followed by L2 normalization. Matching uses cosine distance and a nearest-other-student margin. The browser receives names/status/counts, not embeddings or similarity scores.

Observed download:

- Source: [official DeepFace FaceNet512 PyTorch weights](https://github.com/serengil/deepface_models/releases/download/v1.0/facenet512_weights.pth)
- Cache: C:\Users\Saugat\.deepface\weights\facenet512_weights.pth
- Observed file size: 94,299,192 bytes
- Download/initialization succeeded. Subsequent smoke checks used the local cache.
- No training or fine-tuning was performed; student enrollment makes reference templates only.

DeepFace is distributed under MIT, but model/weight rights must be reviewed separately before distribution or institutional deployment. Use the [official project and model license references](https://github.com/serengil/deepface); this report does not clear redistribution rights.

Current defaults:

| Setting | Value | Meaning |
| --- | --- | --- |
| MATCH_THRESHOLD | 0.30 | FaceNet512 cosine-distance baseline from installed DeepFace config/threshold.py |
| MATCH_MARGIN | 0.05 | Minimum separation from the next student's best template |
| CONFIRM_OBSERVATIONS | 3 | Consistent observations before marking present |
| CONFIRM_WINDOW_SECONDS | 8 | Maximum history window |
| FRAME_INTERVAL_MS | 1000 | Minimum browser wait after each response |

Identity changes, unknown or quality failures reset confirmation. Observations less than 0.5 seconds apart do not count. Uniqueness prevents repeated attendance rows. Processing can slow the effective frame rate; reduce resolution or adjust the window after measurements.

**No room calibration or false-accept/rejection measurements were possible without consented volunteers.** Treat these defaults as a baseline. Rehearse known and non-enrolled attempts in the actual room, record correct accepts, false accepts and false rejections, adjust threshold/margin, then repeat. Smaller thresholds make acceptance stricter. Keep manual review available. Re-enroll and recalibrate after changing model/backend/preprocessing.

## 10. Test commands and observed results

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q app tests scripts
.\.venv\Scripts\python.exe -m scripts.warmup
.\.venv\Scripts\python.exe -m scripts.smoke_model
.\.venv\Scripts\python.exe -m scripts.smoke_app
.\.venv\Scripts\python.exe -m scripts.check_browser
```

- pytest: 41 passed, including nine launcher integration checks. One upstream Starlette/AnyIO deprecation warning; no failing tests.
- pip check: No broken requirements found.
- compileall: Passed with exit code 0.
- Warmup: Actual FaceNet512/OpenCV ready; weights downloaded from upstream.
- Model smoke: Actual 512-dimensional synthetic embedding; blank frame rejected.
- Production smoke: Real model reached ready; blank enrollment and camera frames rejected; manual class/results/export passed.
- Browser smoke: Chrome 154.0.8037.95, 1440x1000 desktop and 390x844 mobile viewport; no page JavaScript errors or document overflow.

Browser tests use Playwright, a simulated camera, synthetic recognizer and temporary database. They cover PIN login/error, roster creation, three-sample enrollment, media-track shutdown, JPEG/WebSocket flow, repeated confirmation, deduplication, manual undo/add, finalization, CSV download and lock. They do not use or save real biometric samples.

Evidence: MODEL_SMOKE_RESULT.json, PRODUCTION_SMOKE_RESULT.json and BROWSER_TEST_RESULT.json in this folder. browser-dashboard.png, browser-desktop.png and browser-mobile.png are synthetic-data screenshots. browser-test-export.csv contains only synthetic demo records.

| Physical/manual acceptance check | Status |
| --- | --- |
| PC camera permission, start/stop | Not run physically; simulated Chrome passed |
| Phone rear camera over trusted Wi-Fi HTTPS | Not run |
| Enrolled real student recognized and counted once | Not run; mocked identity/transport passed |
| Unknown real visitor remains Unknown | Not run; mocked unknown result passed |
| Two real faces trigger guidance | Not run; detector-path mock passed |
| Covered/turned-away real face | Not run |
| Real low light/blur and measured false matches | Not run; quality validation tests passed |
| Stop/finalize disables tracks | Passed using simulated Chrome camera |
| Summary/CSV agree with frozen roster | Passed automatically and in browser workflow |
| Manual changes update final results | Passed automatically and in browser workflow |
| SQLite restart retains results/templates | Passed in automated restart test |

## 11. Troubleshooting

| Symptom | Action |
| --- | --- |
| Python launcher unavailable | Use the exact installed Python311 path from section 4 |
| Install fails or NumPy incompatibility | Use Python 3.11 and the pinned requirements; capture the error before changing versions |
| TensorFlow DLL blocked by Application Control | Keep the default official PyTorch engine, which passed on this PC; no policy changes are needed for the tested configuration |
| pandas native import blocked | Use the pinned 2.2.3 version; its import passed |
| DeepFace logs raise UnicodeEncodeError | The recognition adapter configures UTF-8 console streams before import |
| Model badge says loading | Wait for warmup; first initialization downloads roughly 94 MB of weights; manual attendance still works |
| Model unavailable or download fails | Run scripts.warmup to inspect the error; check internet for the first download and local cache access |
| Camera permission denied | Enable camera permission in browser site settings; click Enable camera again |
| Phone camera unavailable over HTTP | Set up trusted HTTPS; do not use insecure-camera flags |
| Phone cannot reach server | Check same private Wi-Fi, PC IP, LAN launch mode, certificate names, host allowlist and Private firewall profile |
| Camera already in use | Close other camera apps and retry |
| Server offline/socket error | Browser stops camera tracks; restart the host and explicitly re-enable camera |
| Known student remains Unknown | Improve lighting/pose, retake consented enrollment, calibrate on attempts and mark manually |
| Wrong automatic mark | Stop camera, undo mark before finalization, record/calibrate the failure |
| CPU frames are slow | Keep one worker; reduce resolution/frequency; the client does not queue video-rate inference |
| Database cannot be opened | Check ATTENDANCE_DB and write permission for its parent folder |
| Reset rejected | Finalize the open session first and enter the exact deletion confirmation |
| Student ID already exists after removal | IDs remain reserved for historical identity integrity; use another ID or reset all records when appropriate |

## 12. Export, backup and deletion

Default app data: data/attendance.sqlite3 and SQLite WAL/SHM sidecars. The generated operator PIN is in data/operator_pin.txt. Exports download to the browser's chosen local folder, usually Downloads. Model weights live separately in the cache above.

Back up: stop the server first, then copy the complete data folder to a private backup location. If you use a custom ATTENDANCE_DB, back up that database and its sidecars instead. Restrict access to the host account; biometric templates/database backups are not encrypted by this MVP.

To withdraw a student's biometrics, use Students > Withdraw biometrics. To remove future attendance eligibility, use Remove; old session snapshots retain their original identity/attendance for reporting.

To clear app data, close the open session, use Reports > Delete all app data, and type DELETE ALL DATA. This deletes roster/templates/sessions/events, checkpoints and vacuums SQLite. The PIN/configuration and pretrained model cache are retained. Downloaded CSV files, backups and screenshots must be deleted separately under your retention policy.

For a full file reset, stop the server and delete only the intended database and its -wal/-shm sidecars from the configured data location. On restart, the app initializes an empty database. Keep/delete operator_pin.txt deliberately; removing it generates a new PIN at next startup. Never delete files while the server is running.

To remove the pretrained model cache, stop the app and remove the named facenet512_weights.pth file from the observed cache directory; the next warmup needs a fresh download. These are deletion instructions, not actions performed during this build.

## 13. Consent and local access safeguards

Obtain informed permission before enrollment and before attendance processing. Explain purpose, storage, deletion date and access. Offer equivalent manual attendance to anyone declining or not recognized; do not penalize model failures. Follow institution/instructor/guardian requirements for minors and your institution's privacy review.

Camera frames are sampled in memory without video recording. The app saves face templates, roster snapshots and attendance locally. Student data and PINs are not put in browser URLs or browser console logs. The launcher displays the PIN locally in its terminal for the operator to sign in. Access logs are disabled by the launcher. APIs and WebSockets require an operator cookie; PIN failures are rate-limited and browser requests are restricted to the app origin.

PIN cookies expire after eight hours and are HttpOnly/SameSite Strict; HTTPS uses Secure cookies. A restart invalidates login tokens. The default launcher binds loopback. LAN mode requires HTTPS credentials and operator authentication.

Set and enforce a retention/deletion period outside the app. Automatic timed retention is not implemented. This is a prototype for one operator and a trusted private network.

## 14. Remaining limits and next steps

1. Complete consented PC webcam tests in the actual room and record false accepts/rejections before using automatic marks for real attendance.
2. Complete phone certificate/trust/rear-camera tests on a named OS/browser. Mobile layout verification is separate from phone hardware testing.
3. Test print and screen replay attacks if evaluating liveness. No liveness/anti-spoofing feature is claimed or enabled.
4. Use one-at-a-time entry check-in. Wide classroom recognition is not implemented.
5. Finalized sessions cannot be edited. Review/correct before locking; a future amendment workflow would need its own audit rules.
6. Enrollment currently captures exactly three samples; the API accepts three to five.
7. Recognition recomputes template retrieval from SQLite so removal/withdrawal/corrections take effect immediately; large-roster performance was not benchmarked.
8. Physical model accuracy, accessibility with diverse participants and long-duration camera reliability remain unmeasured.
9. Windows is the tested environment. Phone HTTPS, macOS/Linux package setup and other browsers remain unverified.
10. The upstream Starlette/AnyIO and DeepFace backend deprecation messages remain warnings. Pin the working dependencies before future upgrades.

The easy-setup check passed with the existing environment; fresh-machine automatic installation has not been rerun. There are no known failing automated checks in the final build. The volunteer-camera and phone checks above remain required before claiming the complete field-demo definition of done.
