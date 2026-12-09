"""Safe defaults for the local, single-worker attendance server."""
import argparse
import asyncio
from pathlib import Path
import socket
import webbrowser
import uvicorn

class DesktopServer(uvicorn.Server):
    def __init__(self, config, application, address, open_browser):
        super().__init__(config)
        self.application = application
        self.address = address
        self.open_browser = open_browser

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if not self.started:
            return
        print("\nROLLCALL IS READY", flush=True)
        print(f"Open: {self.address}", flush=True)
        print(f"Your sign-in PIN: {self.application.state.operator_pin}", flush=True)
        print("Keep this window open while using the app. Press Ctrl+C to stop.\n", flush=True)
        if self.open_browser:
            try:
                opened = await asyncio.to_thread(webbrowser.open, self.address)
                if not opened:
                    print(f"Your browser did not open. Open it yourself and visit {self.address}", flush=True)
            except OSError:
                print(f"Open your browser and visit {self.address}", flush=True)

def main():
    parser = argparse.ArgumentParser(description="Run local Rollcall attendance.")
    parser.add_argument("--lan", action="store_true", help="Bind LAN interfaces; requires trusted HTTPS.")
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="Start without opening a browser window.")
    args = parser.parse_args()
    if args.lan and (not args.cert or not args.key):
        parser.error("--lan requires --cert and --key")
    if args.cert or args.key:
        if not args.cert or not args.key or not args.cert.is_file() or not args.key.is_file():
            parser.error("Provide both existing certificate and key files.")
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    host = "0.0.0.0" if args.lan else "127.0.0.1"
    with socket.socket() as probe:
        try:
            probe.bind((host, args.port))
        except OSError:
            parser.exit(1, f"Port {args.port} is already in use or unavailable. Close the other app window and try again.\n")
    from .config import Settings
    from .main import create_app
    application = create_app(Settings())
    config = uvicorn.Config(application, host=host, port=args.port,
                workers=1, access_log=False, ws_max_size=600000, ws_max_queue=1,
                ssl_certfile=str(args.cert) if args.cert else None,
                ssl_keyfile=str(args.key) if args.key else None)
    address = f"{'https' if args.cert else 'http'}://127.0.0.1:{args.port}"
    DesktopServer(config, application, address, not args.no_browser and not args.lan).run()

if __name__ == "__main__":
    main()
