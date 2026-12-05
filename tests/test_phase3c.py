import pytest
from analyze_complaints import classify_issues
from refresh_data import classify_vehicle

@pytest.mark.parametrize("text,label", [
    ("The brake pedal was getting lower and spongy.", "Brake pedal / booster problem"),
    ("The driver found a soft brake pedal.", "Brake pedal / booster problem"),
    ("My power steering went out.", "Steering assist / control failure"),
    ("The door would not regularly catch with normal closing of the door.", "Door / latch malfunction"),
    ("The engine stalled while driving.", "Engine stalls / loses power"),
    ("The vehicle lost engine power.", "Engine stalls / loses power"),
])
def test_specific_phrase(text,label):
    assert label in classify_issues(text)[0]

def test_steering_power_is_not_engine_power():
    labels,_,_=classify_issues("Power steering went out. The hose came loose and lost power.")
    assert "Steering assist / control failure" in labels
    assert "Engine stalls / loses power" not in labels

def test_commercial_nameplate_scope():
    assert classify_vehicle("CHEVROLET","LOW CAB FORWARD 3500")==("Chevrolet Low Cab Forward","Box-truck capable chassis")
    assert classify_vehicle("RAM","3500")== (None,None)
    assert classify_vehicle("FORD","F-53")== (None,None)
