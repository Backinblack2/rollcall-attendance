"""Run real Chrome against the API with a simulated camera and synthetic recognizer."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent

def run():
    with tempfile.TemporaryDirectory(prefix="rollcall-browser-") as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        env = dict(os.environ, BROWSER_TEST_DB=str(Path(directory)/"browser.sqlite3"), MODEL_AUTOLOAD="0")
        log_path = ROOT / "reports/browser-server.log"
        log_file = log_path.open("w",encoding="utf-8")
        server = subprocess.Popen([sys.executable,"-m","uvicorn","scripts.browser_fixture:app",
                    "--host","127.0.0.1","--port",str(port),"--workers","1","--no-access-log",
                    "--ws-max-size","600000","--ws-max-queue","1"],cwd=ROOT,env=env,
                    stdout=log_file,stderr=subprocess.STDOUT)
        errors=[]
        try:
            for _ in range(60):
                if server.poll() is not None:
                    raise RuntimeError("Browser fixture server exited. Inspect reports/browser-server.log")
                try:
                    urllib.request.urlopen(origin,timeout=1).close()
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise RuntimeError("Browser fixture server timed out.")
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    headless=True,args=["--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream"])
                context=browser.new_context(viewport={"width":1440,"height":1000},permissions=["camera"],accept_downloads=True)
                page=context.new_page()
                page.on("pageerror",lambda exc: errors.append(str(exc)))
                page.on("dialog",lambda dialog: dialog.accept())
                page.goto(origin)
                page.locator("#pin").fill("wrong")
                page.locator("#login-form button").click()
                expect(page.locator("#login-error")).to_contain_text("Incorrect")
                page.locator("#pin").fill("browser-test-only")
                page.locator("#login-form button").click()
                expect(page.locator("#workspace")).to_be_visible()
                page.locator("nav [data-nav=students]").click()
                for code,name in [("DEMO-001","Demo Student"),("DEMO-002","Manual Student")]:
                    page.locator("#student-code").fill(code)
                    page.locator("#student-name").fill(name)
                    page.locator("#student-form button").click()
                    expect(page.locator("#student-list")).to_contain_text(name)
                page.locator("[data-enroll]").first.click()
                page.locator("#enrollment-consent").check()
                page.locator("#camera-start").click()
                expect(page.locator("#camera-indicator")).to_be_visible()
                for i in range(3):
                    page.locator("#capture-button").click()
                    expect(page.locator("#capture-progress")).to_have_text(f"{i+1} / 3 samples")
                page.evaluate("window.enrollmentTracks = state.stream.getTracks()")
                page.locator("#save-enrollment").click()
                expect(page.locator("#student-list")).to_contain_text("Enrolled")
                assert page.evaluate("window.enrollmentTracks.every(t=>t.readyState==='ended')")
                page.locator("nav [data-nav=sessions]").click()
                page.locator("#session-title").fill("Browser smoke class")
                page.locator("#start-session").click()
                expect(page.locator("#active-title")).to_have_text("Browser smoke class")
                page.locator("#camera-start").click()
                expect(page.locator("#recognition-status")).to_contain_text("marked present",timeout=15000)
                expect(page.locator("#result-list")).to_contain_text("Present")
                page.wait_for_timeout(1500)
                assert page.evaluate("state.result.present") == 1
                page.evaluate("window.attendanceTracks = state.stream.getTracks()")
                page.locator("#review-button").click()
                assert page.evaluate("window.attendanceTracks.every(t=>t.readyState==='ended')")
                present_row=page.locator("#result-list tr").filter(has_text="Demo Student")
                present_row.locator("[data-correct]").click()
                expect(present_row).to_contain_text("Pending")
                present_row.locator("[data-correct]").click()
                expect(present_row).to_contain_text("Manual correction")
                manual_row=page.locator("#result-list tr").filter(has_text="Manual Student")
                manual_row.locator("[data-correct]").click()
                expect(manual_row).to_contain_text("Present")
                page.locator("#finalize-button").click()
                expect(page.locator("#export-button")).to_be_visible()
                assert page.evaluate("state.result.present") == 2
                with page.expect_download() as download:
                    page.locator("#export-button").click()
                csv_path=ROOT/"reports/browser-test-export.csv"
                download.value.save_as(csv_path)
                assert "DEMO-001" in csv_path.read_text(encoding="utf-8-sig")
                page.screenshot(path=str(ROOT/"reports/browser-desktop.png"),full_page=True)
                page.locator("nav [data-nav=dashboard]").click()
                page.screenshot(path=str(ROOT/"reports/browser-dashboard.png"),full_page=True)
                page.set_viewport_size({"width":390,"height":844})
                for view in ("dashboard","students","sessions","reports"):
                    page.locator(f"nav [data-nav={view}]").click()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),view+" overflows"
                page.screenshot(path=str(ROOT/"reports/browser-mobile.png"),full_page=True)
                page.locator("#topbar-lock").click()
                expect(page.locator("#login-screen")).to_be_visible()
                assert not errors,errors
                results={"status":"passed","browser":browser.version,"desktop":"1440x1000",
                         "mobile_layout":"390x844","camera":"Chrome simulated camera",
                         "recognizer":"synthetic 512-vector; no real biometric assertions",
                         "checks":["PIN error and login","student creation","3-sample enrollment",
                           "enrollment camera stopped","WebSocket repeated confirmation",
                           "deduplication","manual undo/add","finalization","CSV download",
                           "attendance camera stopped","desktop/mobile layouts","workspace lock"],
                         "page_errors":errors}
                (ROOT/"reports/BROWSER_TEST_RESULT.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
                print(json.dumps(results,indent=2))
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
            log_file.close()

if __name__ == "__main__":
    run()
