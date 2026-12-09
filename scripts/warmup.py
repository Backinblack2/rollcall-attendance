from app.services.recognition import Recognizer
from pathlib import Path
import os

if __name__ == "__main__":
    recognizer = Recognizer()
    recognizer.warmup()
    print("Facenet512 and OpenCV detector ready.")
    root = Path(os.getenv("DEEPFACE_HOME", str(Path.home()))) / ".deepface/weights"
    print(f"Model cache: {root}")
    for weight in root.glob("*"):
        print(f"{weight.name}: {weight.stat().st_size:,} bytes")
