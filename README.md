# HealthSync AI — Full Stack MVP

A working slice of the platform described in the brief: **Patient app, Doctor portal,
Pharmacy inventory with AI forecasting, Hospital dashboard, and Supply Chain tracking**,
all backed by a real FastAPI + SQLite backend and a single colorful React frontend.

The AI layer (chatbot + risk scoring + inventory forecasting) runs in **offline mock
mode** out of the box — no key needed to try everything. Drop in an Anthropic API key
and the chatbot instantly starts using real Claude responses instead.

---

## 1. Run the backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

On first run this automatically creates `healthsync.db` (SQLite) and seeds it with
3 sample patients, 2 doctors, 4 medicines, schedules, prescriptions, hospital stats,
and a supply-chain pipeline.

Visit **http://localhost:8000/docs** for the interactive API explorer (Swagger UI) —
every endpoint listed below is live there.

### Enable real AI (optional)

```bash
cp .env.example .env
# then edit .env and add:
# ANTHROPIC_API_KEY=sk-ant-your-key-here
```

Restart the server. The `/api/chat` endpoint will now give Claude a set of
**tools** — logging a dose, checking pharmacy stock, pulling the risk
assessment, fetching today's schedule — and let the model decide when to
call them for real against the database. This isn't just a conversation:
saying "I took my Metformin" actually marks that dose as taken.

If the API call ever fails (bad key, no network), it silently falls back to
mock mode instead of breaking the app. And the mock mode isn't just canned
text either — it runs the same keyword-matched actions for real, so the
whole "execute, don't just describe" behavior works with zero API keys too.
Try (with no key configured): *"I took my Metformin"*, *"how much Aspirin is
left"*, *"what's my risk score"*.

---

## 2. Run the frontend

The frontend is a single static file — no build step. Simplest way to serve it:

```bash
cd frontend
python3 -m http.server 5500
```

Then open **http://localhost:5500** in your browser. It talks to the backend at
`http://localhost:8000` (already configured — see the `API` constant at the top of
`index.html`'s script if you ever move the backend to a different host/port).

Keep both servers running at the same time (backend on 8000, frontend on 5500).

---

## 3. What's inside

### Backend (`/backend`)
| File | Purpose |
|---|---|
| `main.py` | FastAPI app, all routes |
| `models.py` | SQLAlchemy tables: Patient, Doctor, Medicine, MedicationSchedule, MedicationLog, Prescription, HospitalStat, SupplyChainNode, ChatMessage |
| `schemas.py` | Pydantic request/response shapes |
| `ai_service.py` | Agentic AI: `chat()` (with real Claude tool-use + a matching keyword-driven mock executor), `execute_tool()`, `predict_inventory()`, `risk_score()` |
| `seed.py` | Demo data, runs automatically on startup |
| `database.py` | SQLite engine/session (swap the URL for Postgres when you're ready for production) |

### API surface
```
GET  /api/patients
GET  /api/patient/{id}/dashboard
POST /api/patient/log/{log_id}/action        {"action": "take"|"skip"|"snooze"}
POST /api/chat                                {"patient_id": 1, "message": "..."} → {reply, ai_source, actions[]}
GET  /api/chat/{patient_id}/history
GET  /api/doctor/patients
GET  /api/doctor/patient/{id}
POST /api/doctor/prescription
GET  /api/pharmacy/inventory
GET  /api/hospital/dashboard
GET  /api/supply-chain
GET  /api/patient/{id}/wearable/history        recent simulated readings
WS   /ws/wearable/{id}                         live simulated device feed (2s ticks)
```

### Frontend (`/frontend/index.html`)
One file, React (via CDN) + hand-written CSS design system (no Tailwind build step
needed). Five screens behind a sidebar: Patient, Doctor Portal, Pharmacy, Hospital,
Supply Chain. Design tokens: deep teal + coral + amber on a soft mint background,
Space Grotesk for headings, Inter for body, IBM Plex Mono for vitals/data — built to
feel clinical-but-warm rather than sterile.

---

## 4. Where this sits vs. the full brief

This MVP proves the core loop end-to-end — patient adherence → doctor visibility →
pharmacy stock → supply chain → hospital ops → live device vitals — with real,
swappable AI. Not included yet (all straightforward extensions on this same
foundation):

- Real authentication / RBAC (currently open, single-tenant demo)
- OCR prescription scanning, camera-based medicine recognition (YOLO)
- A **real** IoT/wearable integration — `iot_service.py` currently simulates a
  device via a bounded random walk (see below), rather than reading actual
  hardware
- Government public-health dashboard
- Postgres + Docker + CI/CD deployment config

Swap SQLite → Postgres in `database.py`, add JWT auth in `main.py`, and this same
structure scales into those without a rewrite.

### IoT / Wearables (simulated device feed)

`GET /api/patient/{id}/wearable/history` and `WS /ws/wearable/{id}` model what a
real smartwatch/bedside-monitor integration would look like: heart rate, SpO2,
blood pressure, step count, battery, and signal strength, updating every 2 seconds
with a bounded random walk (not pure noise, so it drifts realistically) plus basic
threshold alerts (e.g. "Heart rate outside normal range"). It's shown live on the
Patient dashboard with a connecting/live/reconnecting status indicator and a
heart-rate sparkline.

To wire in a real device: replace the random walk in `iot_service.tick()` with a
read from your actual gateway (BLE, MQTT broker, vendor SDK, etc.) and keep the
same return shape — the websocket route and frontend don't need to change.

State lives in server memory per patient and resets on restart — fine for a demo,
not a durable time-series store. For production, persist readings to a proper
time-series table (or InfluxDB/Timescale) instead.
