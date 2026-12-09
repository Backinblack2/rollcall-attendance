"""Exercise the desktop launcher against a real local server, without a GUI."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("configured_pin", ["launcher-test-pin", ""])
@pytest.mark.parametrize("batch_launcher", [False, True])
@pytest.mark.parametrize("browser_available", [True, False])
def test_launcher_opens_ready_page_and_displays_working_pin(tmp_path, configured_pin, batch_launcher, browser_available):
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    environment = dict(os.environ, ATTENDANCE_DB=str(tmp_path / "attendance.sqlite3"),
                       OPERATOR_PIN=configured_pin, MODEL_AUTOLOAD="0", DATABASE_URL="")
    # Replace only the OS browser action; the launcher, lifespan and API are real.
    launcher = (
        "import webbrowser; "
        f"webbrowser.open=lambda url: print('TEST_BROWSER:'+url,flush=True) or {browser_available}; "
        "from app.run import main; main()"
    )
    command = [sys.executable, "-c", launcher, "--port", str(port)]
    if batch_launcher:
        # Exercise cmd.exe and the real batch file from a different working
        # directory. Only the desktop browser action is replaced.
        (tmp_path / "sitecustomize.py").write_text(
            "import webbrowser\n"
            f"webbrowser.open=lambda url: print('TEST_BROWSER:'+url,flush=True) or {browser_available}\n",
            encoding="utf-8",
        )
        environment.update(PYTHONPATH=str(tmp_path), ROLLCALL_NO_PAUSE="1")
        command = ["cmd.exe", "/d", "/c", str(ROOT / "run.bat"), "--port", str(port)]
    log_path = tmp_path / "launcher.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(command, cwd=tmp_path if batch_launcher else ROOT,
                                   env=environment, stdout=log, stderr=log)
        try:
            with httpx.Client(base_url=address, trust_env=False, timeout=.5) as client:
                for _ in range(100):
                    assert process.poll() is None, log_path.read_text(encoding="utf-8")
                    try:
                        ready = client.get("/").status_code == 200
                        opened = "TEST_BROWSER:" in log_path.read_text(encoding="utf-8")
                        if ready and opened:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(.1)
                else:
                    pytest.fail("Launcher did not open its ready page")
                pin = configured_pin or (tmp_path / "operator_pin.txt").read_text().strip()
                output = log_path.read_text(encoding="utf-8")
                assert f"Your sign-in PIN: {pin}" in output
                assert output.count("TEST_BROWSER:" + address) == 1
                assert "Keep this window open" in output
                if not browser_available:
                    assert "Your browser did not open" in output
                assert client.post("/api/login", json={"pin": pin}).status_code == 200
                assert client.get("/api/status").status_code == 200
        finally:
            if batch_launcher:
                # Stop only the process tree started by this test.
                subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def test_busy_port_gives_clear_error_without_showing_pin():
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        port = occupied.getsockname()[1]
        result = subprocess.run([sys.executable, "-m", "app.run", "--no-browser", "--port", str(port)],
                                cwd=ROOT, capture_output=True, text=True, timeout=10)
    assert result.returncode == 1
    assert "already in use or unavailable" in result.stderr
    assert "Your sign-in PIN" not in result.stdout
    assert "Traceback" not in result.stderr
