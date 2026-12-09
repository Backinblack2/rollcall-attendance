"""Verify actual pretrained inference using a synthetic image, without biometric samples."""
import json
from pathlib import Path
import cv2
import numpy as np
from app.services.attendance import DomainError
from app.services.recognition import Recognizer, normalize

def main():
    model=Recognizer()
    model.warmup()
    result=model.deepface.represent(img_path=np.full((160,160,3),128,np.uint8),
        model_name="Facenet512",detector_backend="skip",enforce_detection=False,
        align=False,normalization="base")
    embedding=normalize(result[0]["embedding"])
    assert len(embedding)==512
    _,jpeg=cv2.imencode(".jpg",np.full((480,640,3),128,np.uint8))
    try:
        model.embed(jpeg.tobytes())
    except DomainError as exc:
        assert "No face" in str(exc),str(exc)
    else:
        raise AssertionError("Blank frame must not contain a face")
    output={"status":"passed","model":"Facenet512","synthetic_embedding_dimensions":len(embedding),
            "blank_frame":"rejected as no face",
            "real_face_embedding":"not tested; no consented image supplied",
            "accuracy_calibration":"not performed"}
    Path("reports/MODEL_SMOKE_RESULT.json").write_text(json.dumps(output,indent=2),encoding="utf-8")
    print(json.dumps(output,indent=2))

if __name__ == "__main__":
    main()
