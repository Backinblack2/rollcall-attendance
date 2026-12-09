# Rollcall - easy local attendance

## Cloud deployment

For a Render backend and Vercel frontend, follow [DEPLOYMENT.md](DEPLOYMENT.md).
The repository includes a Docker image, Render Free Blueprint, Vercel static build,
and Neon PostgreSQL support. A linked `.env.local` connects the app to Neon;
without `DATABASE_URL`, local use keeps SQLite.

## Start on this PC

**Double-click `run.bat`.** Your browser opens automatically. Enter the PIN shown in the Rollcall window.

Keep that window open while taking attendance. Press **Ctrl+C** in it when finished.

This PC is already set up. No installation command is needed.

**Using VS Code?** Choose **Terminal > New Terminal**, then type:

```powershell
.\run.bat
```

For double-click launching, use **Windows File Explorer**. In VS Code, double-clicking a file opens its source in the editor.

## Set up another Windows PC

1. Copy the project folder to the PC.
2. Double-click **`setup.bat`** once. Keep the window open until it says **Setup complete**.
3. Double-click **`run.bat`**. Enter the PIN shown in its window.

Setup finds or installs Python, installs the app packages, and downloads the face model. First setup needs internet and may take several minutes. Later use works with the saved model.

Prefer commands? Open a terminal in this folder and run:

```powershell
.\setup.bat
.\run.bat
```

After the first setup, only `run.bat` is needed. It also starts setup automatically if the app environment or packages are missing.

## If something goes wrong

- **Setup stopped:** check your internet connection, then run `setup.bat` again. Give `.setup/setup.log` to the person helping you.
- **Browser did not open:** visit **http://127.0.0.1:8000** yourself.
- **Port already in use:** close the other Rollcall window and try again.
- **Camera is off:** click **Enable camera** and allow your browser to use it.
- **Model loading:** wait until the badge says **Model ready**. Manual attendance remains available.

## Take attendance

1. Under **Students**, add student IDs and names. Students declining biometrics use manual attendance.
2. With informed permission, choose **Enroll**, confirm consent, enable the camera, capture three samples and save.
3. Under **Sessions**, enter the class title and start. The expected roster is frozen for that session.
4. Enable the camera. Consenting students check in one at a time.
5. Choose **Stop camera & review**. Correct missed or mistaken marks.
6. Choose **End & finalize session**, then **Export CSV**.

## Phone access

The simple setup above uses the camera on the PC. A phone camera requires trusted HTTPS on the same private Wi-Fi. See the [operation report](reports/OPERATION_REPORT.md#6-phone-on-private-wi-fi---not-physically-tested) for those steps. Phone hardware/certificate testing remains unverified.

## For the person maintaining the app

- Main launcher: `.venv\Scripts\python.exe -m app.run` (add `--no-browser` to suppress browser opening).
- Setup checks: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1 -CheckOnly`.
- Tests: `.venv\Scripts\python.exe -m pytest -q`.
- Browser smoke check: `.venv\Scripts\python.exe -m scripts.check_browser` after installing `requirements-dev.txt`.
- Data: `data/attendance.sqlite3`; generated PIN: `data/operator_pin.txt`.
- Optional settings: copy `.env.example` to `.env`. Setup preserves existing settings and attendance records.
- LAN: `.venv\Scripts\python.exe -m app.run --lan --cert certs/local.pem --key certs/local-key.pem`.

The [operation report](reports/OPERATION_REPORT.md) contains manual installation commands, model details, privacy/deletion instructions, test evidence and known limits. Real student recognition and room calibration still require consented testing.

Linux command equivalents (not tested):

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m scripts.warmup
.venv/bin/python -m app.run
```

macOS needs a supported platform PyTorch wheel instead of the Windows/Linux CPU pin, following the [official installation instructions](https://pytorch.org/get-started/locally/). macOS installation was not tested.
