import cv2
import numpy as np
import pytest
from app.services.attendance import DomainError
from app.services.recognition import Confirmation, Recognizer, decode_frame, decode_base64, match, normalize
from conftest import vector

def test_match_requires_threshold_and_margin():
    assert match(vector(),[(1,vector())],.30,.05) == 1
    assert match(vector(1),[(1,vector())],.30,.05) is None
    assert match(vector(),[(1,vector()),(2,vector())],.30,.05) is None
    assert match(vector(),[],.30,.05) is None
    assert match(vector(),[(1,vector()),(1,vector())],.30,.05) == 1

def test_confirmation_repeated_stable_time_window():
    c = Confirmation(3,8)
    assert not c.observe(1,0)
    assert not c.observe(1,.1) # replay ignored
    assert not c.observe(1,1)
    assert c.observe(1,2)
    assert not c.observe(None,3)
    assert not c.observe(1,4)
    assert not c.observe(1,15) # expired history
    assert not c.observe(2,16) # identity changed
    assert not c.observe(2,17)
    assert c.observe(2,18)

@pytest.mark.parametrize("value",[[],[0]*512,[float("nan")]*512,[1]*128])
def test_invalid_embedding_rejected(value):
    with pytest.raises(DomainError):
        normalize(value)

def test_decode_valid_frame_and_reject_bad_header_or_dimensions():
    image = np.full((480,640,3),128,dtype=np.uint8)
    ok,encoded = cv2.imencode(".jpg",image)
    assert ok and decode_frame(encoded.tobytes()).shape == (480,640,3)
    for data in (b"",b"not-jpeg",b"x"*600001,b"\xff\xd8broken"):
        with pytest.raises(DomainError):
            decode_frame(data)
    _,large = cv2.imencode(".jpg",np.zeros((1300,100,3),np.uint8))
    with pytest.raises(DomainError, match="1280"):
        decode_frame(large.tobytes())
    with pytest.raises(DomainError):
        decode_base64("***")

@pytest.mark.parametrize("case",["zero","multiple","tiny","blur","dark"])
def test_real_quality_path_rejects_invalid_samples(case):
    class Pipeline:
        def extract_faces(self,**kwargs):
            if case == "zero":
                raise ValueError("no face")
            face = np.random.default_rng(1).integers(80,200,(100,100,3),dtype=np.uint8)
            if case == "blur":
                face[:]=128
            if case == "dark":
                face=np.random.default_rng(1).integers(0,30,(100,100,3),dtype=np.uint8)
            faces = [{"face":face,"facial_area":{"w":40 if case=="tiny" else 100,"h":100}}]
            return faces*2 if case=="multiple" else faces
    model=Recognizer()
    model.status="ready"
    model.deepface=Pipeline()
    _,jpeg=cv2.imencode(".jpg",np.full((480,640,3),128,dtype=np.uint8))
    with pytest.raises(DomainError):
        model.embed(jpeg.tobytes())

def test_model_unavailable_is_recoverable():
    with pytest.raises(DomainError, match="Manual attendance"):
        Recognizer().embed(b"frame")
