"""
Simulated IoT / wearable device feed.

There's no real hardware here — this models the shape of a real integration
(a smartwatch or bedside monitor streaming vitals) so the rest of the product
(live dashboard, alerts, history) can be built and demoed against it today.

Swap-in path to real hardware: replace `tick()`'s random walk with whatever
reads your actual device/gateway (BLE, MQTT, a vendor SDK, etc.) and keep the
same return shape — nothing downstream (websocket route, frontend) needs to
change.

State is kept in-process, per patient_id, in memory (resets on server
restart) — enough for a live demo, not meant as a durable time-series store.
"""
import random
import time
from collections import deque

_MAX_HISTORY = 40

_state = {}      # patient_id -> current reading dict
_history = {}     # patient_id -> deque of recent readings


def _clamp(value, low, high):
    return max(low, min(high, value))


def init_patient(patient_id: int, baseline_hr: int, baseline_bp: str):
    if patient_id in _state:
        return
    try:
        systolic, diastolic = [int(x) for x in baseline_bp.split("/")]
    except Exception:
        systolic, diastolic = 120, 80

    reading = {
        "heart_rate": baseline_hr,
        "systolic": systolic,
        "diastolic": diastolic,
        "spo2": 97,
        "steps": random.randint(1200, 4000),
        "battery": 100,
        "signal": "strong",
        "timestamp": time.time(),
    }
    _state[patient_id] = reading
    _history[patient_id] = deque([reading], maxlen=_MAX_HISTORY)


def get_history(patient_id: int):
    return list(_history.get(patient_id, []))


def tick(patient_id: int):
    """Advance one simulated reading via a bounded random walk."""
    prev = _state.get(patient_id)
    if prev is None:
        init_patient(patient_id, 72, "120/80")
        prev = _state[patient_id]

    heart_rate = _clamp(prev["heart_rate"] + random.randint(-3, 3), 48, 140)
    systolic = _clamp(prev["systolic"] + random.randint(-2, 2), 90, 180)
    diastolic = _clamp(prev["diastolic"] + random.randint(-2, 2), 55, 115)
    spo2 = _clamp(prev["spo2"] + random.choice([-1, 0, 0, 0, 1]), 90, 100)
    steps = prev["steps"] + random.randint(0, 12)
    battery = _clamp(prev["battery"] - random.choice([0, 0, 0, 1]), 0, 100)
    signal = random.choices(["strong", "weak"], weights=[0.92, 0.08])[0]

    reading = {
        "heart_rate": heart_rate,
        "systolic": systolic,
        "diastolic": diastolic,
        "spo2": spo2,
        "steps": steps,
        "battery": battery,
        "signal": signal,
        "timestamp": time.time(),
    }

    _state[patient_id] = reading
    _history.setdefault(patient_id, deque(maxlen=_MAX_HISTORY)).append(reading)

    alerts = []
    if heart_rate > 120 or heart_rate < 50:
        alerts.append("Heart rate outside normal range")
    if systolic >= 160 or diastolic >= 100:
        alerts.append("Blood pressure spike detected")
    if spo2 < 93:
        alerts.append("Low SpO2 reading")
    reading = {**reading, "alerts": alerts}

    return reading
