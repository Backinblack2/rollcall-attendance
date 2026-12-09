import asyncio
import logging
import os
import secrets
import socket
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import ROOT, Settings
from .db import Database
from .services.attendance import Attendance, DomainError
from .services.export import export_csv
from .services.recognition import Recognizer, Confirmation, decode_base64, match, MAX_FRAME

logger = logging.getLogger("attendance")

class StudentInput(BaseModel):
    student_code: str = Field(min_length=1, max_length=60)
    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("student_code", "display_name")
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if not value or any(ord(c) < 32 for c in value):
            raise ValueError("Enter a non-empty ID/name without control characters.")
        return value

class SessionInput(BaseModel):
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if not value or any(ord(c) < 32 for c in value):
            raise ValueError("Enter a session title.")
        return value

class EnrollmentInput(BaseModel):
    consent: bool
    samples: list[str] = Field(min_length=3, max_length=5)

class SampleInput(BaseModel):
    image: str = Field(max_length=800008)

class LoginInput(BaseModel):
    pin: str = Field(min_length=1, max_length=128)

class ResetInput(BaseModel):
    confirmation: str

def allowed_hosts():
    hosts = {"localhost", "127.0.0.1", "::1", "testserver"}
    try:
        hosts.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    hosts.update(value.strip() for value in os.getenv("ALLOWED_HOSTS", "").split(",") if value.strip())
    if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
        hosts.add(os.environ["RENDER_EXTERNAL_HOSTNAME"])
    return list(hosts)

def same_origin(connection, frontend_origins=()):
    origin = connection.headers.get("origin")
    if not origin:
        return not isinstance(connection, WebSocket)
    parsed = urlsplit(origin)
    host = connection.headers.get("host", "")
    return (parsed.scheme in ("http", "https") and parsed.netloc == host) or origin in frontend_origins

def create_app(settings=None, recognizer=None):
    settings = settings or Settings()
    database = Database(settings.db_path, settings.database_url, settings.database_schema, settings.database_url_unpooled)
    service = Attendance(database)
    model = recognizer or Recognizer()
    tokens = {}
    camera_tickets = {}
    attempts = defaultdict(deque)
    pin = settings.pin

    @asynccontextmanager
    async def lifespan(app):
        nonlocal pin
        database.initialize()
        if not pin:
            pin_path = database.path.parent / "operator_pin.txt"
            if pin_path.exists():
                pin = pin_path.read_text().strip()
            if not pin:
                pin = str(secrets.randbelow(900000) + 100000)
                pin_path.write_text(pin, encoding="utf-8")
            logger.warning("Operator PIN is stored in %s (keep this file private).", pin_path)
        app.state.operator_pin = pin
        app.state.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="face-model")
        app.state.inference_lock = asyncio.Lock()
        app.state.enrollment_lock = asyncio.Lock()
        async def load_model():
            async with app.state.inference_lock:
                try:
                    await asyncio.get_running_loop().run_in_executor(app.state.executor, model.warmup)
                except Exception:
                    logger.exception("Model initialization failed; manual attendance remains available.")
        task = asyncio.create_task(load_model()) if settings.autoload else None
        yield
        if task:
            await task
        app.state.executor.shutdown(wait=True, cancel_futures=True)
        tokens.clear()
        camera_tickets.clear()

    app = FastAPI(title="Local Attendance", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.service = service
    app.state.model = model
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts())

    def authenticated(connection, token=None):
        token = token or connection.cookies.get("operator")
        expiry = tokens.get(token, 0)
        return expiry > time.monotonic()

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.url.path.startswith("/api"):
            if not same_origin(request, settings.frontend_origins):
                return JSONResponse({"detail": "Use the app from an approved address."}, status_code=403)
            try:
                if int(request.headers.get("content-length", "0")) > 4_100_000:
                    return JSONResponse({"detail": "Request is too large."}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "Invalid request length."}, status_code=400)
            if request.url.path != "/api/login" and not authenticated(request):
                return JSONResponse({"detail": "Enter the operator PIN."}, status_code=401)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' blob: data:; media-src 'self' blob:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Do not echo submitted identities, PINs, or image content.
        return JSONResponse({"detail": "Invalid input. Check the required fields and sample count."}, status_code=422)

    @app.post("/api/login")
    def login(body: LoginInput, request: Request):
        key = request.client.host
        recent = attempts[key]
        timestamp = time.monotonic()
        while recent and timestamp - recent[0] > 60:
            recent.popleft()
        if len(recent) >= 5:
            raise DomainError("Too many PIN attempts. Wait one minute.", 429)
        if not secrets.compare_digest(body.pin, pin):
            recent.append(timestamp)
            raise DomainError("Incorrect operator PIN.", 401)
        recent.clear()
        token = secrets.token_urlsafe(32)
        tokens[token] = timestamp + 8 * 3600
        for old in [t for t, expiry in tokens.items() if expiry < timestamp]:
            tokens.pop(old, None)
        response = JSONResponse({"ok": True})
        response.set_cookie("operator", token, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https" or settings.public_backend_url.startswith("https://"),
                            max_age=8*3600)
        return response

    @app.post("/api/logout")
    def logout(request: Request):
        tokens.pop(request.cookies.get("operator"), None)
        response = JSONResponse({"ok": True})
        response.delete_cookie("operator")
        return response

    @app.get("/healthz")
    def health():
        with database.connect() as connection:
            connection.execute("SELECT 1")
        return {"status": "ok", "model": model.status}

    @app.post("/api/sessions/{session_id}/camera-connection")
    def camera_connection(session_id: int, request: Request):
        service.templates(session_id)
        token = request.cookies.get("operator")
        timestamp = time.monotonic()
        for old, (owner, _, expiry) in list(camera_tickets.items()):
            if expiry <= timestamp or owner == token:
                camera_tickets.pop(old, None)
        ticket = secrets.token_urlsafe(32)
        camera_tickets[ticket] = (token, session_id, timestamp + 30)
        backend = settings.public_backend_url or str(request.base_url).rstrip("/")
        websocket_url = backend.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
        return {"url": f"{websocket_url}/ws/sessions/{session_id}", "ticket": ticket}

    @app.get("/api/status")
    def status():
        return {"model": model.status, "frame_interval_ms": settings.frame_interval,
                "ephemeral_storage": settings.ephemeral_storage and not database.persistent,
                "students": service.students(), "sessions": service.sessions()}

    @app.get("/api/students")
    def students():
        return service.students()

    @app.post("/api/students", status_code=201)
    def add_student(body: StudentInput):
        return service.add_student(body.student_code, body.display_name)

    @app.delete("/api/students/{student_id}")
    def remove_student(student_id: int):
        service.remove_student(student_id)
        return {"ok": True}

    @app.delete("/api/students/{student_id}/templates")
    def delete_templates(student_id: int):
        service.delete_templates(student_id)
        return {"ok": True}

    async def embed(data):
        if app.state.inference_lock.locked():
            raise DomainError("Model is loading or processing. Try again shortly.", 503)
        async with app.state.inference_lock:
            return await asyncio.get_running_loop().run_in_executor(app.state.executor, model.embed, data)

    @app.post("/api/enrollment/sample")
    async def validate_sample(body: SampleInput):
        await embed(decode_base64(body.image))
        return {"ok": True}

    @app.post("/api/students/{student_id}/enroll")
    async def enroll(student_id: int, body: EnrollmentInput):
        if not body.consent:
            raise DomainError("Informed permission is required for biometric enrollment.")
        # Serialize whole enrollment to avoid live requests interrupting a multi-sample batch.
        if app.state.enrollment_lock.locked():
            raise DomainError("Another enrollment is processing.", 409)
        async with app.state.enrollment_lock:
            vectors = []
            for sample in body.samples:
                vectors.append(await embed(decode_base64(sample)))
            service.save_templates(student_id, vectors, True)
        return {"ok": True, "samples": len(vectors)}

    @app.get("/api/sessions")
    def sessions():
        return service.sessions()

    @app.post("/api/sessions", status_code=201)
    def start_session(body: SessionInput):
        return service.start(body.title)

    @app.get("/api/sessions/{session_id}")
    def session_result(session_id: int):
        return service.result(session_id)

    @app.post("/api/sessions/{session_id}/students/{student_id}")
    def manual_add(session_id: int, student_id: int):
        service.mark(session_id, student_id, "manual")
        return service.result(session_id)

    @app.delete("/api/sessions/{session_id}/students/{student_id}")
    def manual_remove(session_id: int, student_id: int):
        service.undo(session_id, student_id)
        return service.result(session_id)

    @app.post("/api/sessions/{session_id}/close")
    def close_session(session_id: int):
        return service.close(session_id)

    @app.get("/api/sessions/{session_id}/export")
    def export(session_id: int):
        return Response(export_csv(service.result(session_id)), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="session-{session_id}.csv"'})

    @app.post("/api/data/reset")
    def reset_data(body: ResetInput):
        if body.confirmation != "DELETE ALL DATA":
            raise DomainError("Enter DELETE ALL DATA to confirm.")
        try:
            database.reset()
        except ValueError as exc:
            raise DomainError(str(exc), 409)
        return {"ok": True}

    @app.websocket("/ws/sessions/{session_id}")
    async def camera(websocket: WebSocket, session_id: int):
        if not same_origin(websocket, settings.frontend_origins):
            await websocket.close(code=1008)
            return
        protocols = websocket.scope.get("subprotocols", [])
        camera_token = None
        if protocols:
            credential = camera_tickets.pop(protocols[1], None) if len(protocols) == 2 and protocols[0] == "rollcall" else None
            if not credential or credential[1] != session_id or credential[2] <= time.monotonic():
                await websocket.close(code=1008)
                return
            camera_token = credential[0]
        if not authenticated(websocket, camera_token):
            await websocket.close(code=1008)
            return
        try:
            service.result(session_id)
            service.templates(session_id)
        except DomainError:
            await websocket.close(code=1008)
            return
        await websocket.accept(subprotocol="rollcall" if protocols else None)
        confirmation = Confirmation(settings.observations, settings.window)
        last_frame = 0.0
        try:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if not authenticated(websocket, camera_token):
                    await websocket.close(code=1008)
                    break
                data = message.get("bytes")
                if not data or len(data) > MAX_FRAME:
                    await websocket.send_json({"status":"quality", "message":"Send a reduced JPEG frame."})
                    confirmation.reset()
                    continue
                timestamp = time.monotonic()
                if timestamp - last_frame < settings.frame_interval / 1000 * 0.8:
                    await websocket.send_json({"status":"waiting", "message":"Sampling camera."})
                    continue
                last_frame = timestamp
                try:
                    # Recheck open status before and after potentially slow inference.
                    templates = service.templates(session_id)
                    if app.state.enrollment_lock.locked():
                        raise DomainError("Enrollment is processing. Please wait.", 503)
                    vector = await embed(data)
                    templates = service.templates(session_id)
                    student_id = match(vector, templates, settings.threshold, settings.margin)
                    if student_id is None:
                        confirmation.reset()
                        event = {"status":"unknown", "message":"Unknown — use manual review if needed."}
                    elif confirmation.observe(student_id):
                        added = service.mark(session_id, student_id)
                        result = service.result(session_id)
                        student = next(r for r in result["students"] if r["student_id"] == student_id)
                        event = {"status":"present" if student["status"] == "present" else "review", "message":student["display_name"] + (
                            " marked present." if added else " already checked in." if student["status"] == "present" else " excluded by manual review."),
                            "present":result["present"], "time":student["first_seen_at"]}
                    else:
                        event = {"status":"confirming", "message":"Hold still. Confirming the match."}
                    await websocket.send_json(event)
                except DomainError as exc:
                    confirmation.reset()
                    await websocket.send_json({"status":"quality", "message":str(exc)})
                    if exc.status == 409:
                        await websocket.close(code=1000)
                        break
                except Exception:
                    confirmation.reset()
                    logger.exception("Camera processing failed.")
                    await websocket.send_json({"status":"error", "message":"Recognition failed. Use manual attendance."})
        except (WebSocketDisconnect, RuntimeError):
            pass

    @app.get("/")
    def index():
        return FileResponse(ROOT / "app/static/index.html")

    app.mount("/static", StaticFiles(directory=ROOT / "app/static"), name="static")
    return app

app = create_app()
