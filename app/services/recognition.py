import os
import sys
import base64
import binascii
import time
from collections import deque
import cv2
import numpy as np
from .attendance import DomainError

MAX_FRAME = 600_000

def decode_frame(data):
    if not data or len(data) > MAX_FRAME:
        raise DomainError("Frame is empty or too large.")
    # Reject image headers before OpenCV allocates decoded pixel buffers.
    if data[:2] != b"\xff\xd8":
        raise DomainError("Send a JPEG frame.")
    dimensions = jpeg_dimensions(data)
    if dimensions is None or max(dimensions) > 1280 or min(dimensions) < 64:
        raise DomainError("Use JPEG frames between 64 and 1280 pixels per side.")
    frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise DomainError("Could not decode the camera frame.")
    return frame

def jpeg_dimensions(data):
    i = 2
    while i + 4 <= len(data):
        if data[i] != 255:
            return None
        while i < len(data) and data[i] == 255:
            i += 1
        if i >= len(data):
            return None
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > len(data):
            return None
        size = int.from_bytes(data[i:i+2], "big")
        if size < 2 or i + size > len(data):
            return None
        if marker in (0xC0,0xC1,0xC2,0xC3,0xC5,0xC6,0xC7,0xC9,0xCA,0xCB,0xCD,0xCE,0xCF):
            if size < 8:
                return None
            return (int.from_bytes(data[i+5:i+7], "big"), int.from_bytes(data[i+3:i+5], "big"))
        if marker == 0xDA:
            return None
        i += size
    return None

def decode_base64(value):
    if len(value) > MAX_FRAME * 4 // 3 + 8:
        raise DomainError("Enrollment image is too large.")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise DomainError("Invalid enrollment image.")

def normalize(vector):
    a = np.asarray(vector, dtype=np.float64)
    norm = np.linalg.norm(a)
    if a.ndim != 1 or len(a) != 512 or not np.all(np.isfinite(a)) or norm <= 0:
        raise DomainError("Invalid model embedding.")
    return (a / norm).tolist()

class Recognizer:
    def __init__(self):
        self.status = "loading"
        self.deepface = None

    def warmup(self):
        try:
            os.environ.setdefault('DEEPFACE_BACKEND_ENGINE', 'pytorch')
            for stream in (sys.stdout, sys.stderr):
                if hasattr(stream, 'reconfigure'):
                    stream.reconfigure(encoding='utf-8', errors='replace')
            from deepface import DeepFace
            DeepFace.build_model("Facenet512")
            DeepFace.build_model("opencv", task="face_detector")
            self.deepface = DeepFace
            self.status = "ready"
        except Exception:
            self.status = "error"
            raise

    def embed(self, data):
        if self.status != "ready":
            raise DomainError("Face model is unavailable. Manual attendance is available.", 503)
        frame = decode_frame(data)
        try:
            faces = self.deepface.extract_faces(
                img_path=frame, detector_backend="opencv", enforce_detection=True,
                align=True, color_face="bgr", normalize_face=False)
        except ValueError:
            raise DomainError("No face detected. Move closer and face the camera.")
        if len(faces) != 1:
            raise DomainError("Please check in one at a time; exactly one face is required.")
        region = faces[0]["facial_area"]
        if min(region["w"], region["h"]) < 80:
            raise DomainError("Face is too small. Move closer.")
        crop = faces[0]["face"]
        gray = cv2.cvtColor(crop.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        if cv2.Laplacian(gray, cv2.CV_64F).var() < 40:
            raise DomainError("Image is blurry. Hold still and improve the lighting.")
        if gray.mean() < 40 or gray.mean() > 225:
            raise DomainError("Lighting is too dark or bright. Use even light.")
        # Both enrollment and live recognition use this identical detection/alignment path.
        result = self.deepface.represent(img_path=crop, model_name="Facenet512",
                                         detector_backend="skip", enforce_detection=False,
                                         align=False, normalization="base")
        return normalize(result[0]["embedding"])

def match(embedding, templates, threshold, margin):
    probe = np.asarray(embedding)
    distances = {}
    for student_id, vector in templates:
        distance = float(1 - np.dot(probe, np.asarray(vector)))
        distances[student_id] = min(distances.get(student_id, 2.0), distance)
    ranked = sorted(distances.items(), key=lambda item: item[1])
    if not ranked or ranked[0][1] > threshold:
        return None
    if len(ranked) > 1 and ranked[1][1] - ranked[0][1] < margin:
        return None
    return ranked[0][0]

class Confirmation:
    def __init__(self, observations, window):
        self.observations = observations
        self.window = window
        self.history = deque()
        self.student_id = None

    def reset(self):
        self.history.clear()
        self.student_id = None

    def observe(self, student_id, timestamp=None):
        timestamp = time.monotonic() if timestamp is None else timestamp
        if student_id is None:
            self.reset()
            return False
        if student_id != self.student_id:
            self.reset()
            self.student_id = student_id
        while self.history and timestamp - self.history[0] > self.window:
            self.history.popleft()
        # Ignore rapid replay observations. Browser normally sends 1 frame/sec.
        if self.history and timestamp - self.history[-1] < 0.5:
            return False
        self.history.append(timestamp)
        return len(self.history) >= self.observations
