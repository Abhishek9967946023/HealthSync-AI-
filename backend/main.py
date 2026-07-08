import asyncio
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db, engine, Base, SessionLocal
import models
import schemas
import ai_service
import iot_service
from seed import seed

Base.metadata.create_all(bind=engine)
seed()

app = FastAPI(title="HealthSync AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"status": "HealthSync AI backend running"}


# ---------- PATIENT ----------

@app.get("/api/patients")
def list_patients(db: Session = Depends(get_db)):
    patients = db.query(models.Patient).all()
    return [schemas.PatientOut.model_validate(p) for p in patients]


@app.get("/api/patient/{patient_id}/dashboard")
def patient_dashboard(patient_id: int, db: Session = Depends(get_db)):
    patient = db.query(models.Patient).get(patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")

    today_logs = (
        db.query(models.MedicationLog)
        .filter(models.MedicationLog.patient_id == patient_id)
        .all()
    )
    logs_out = []
    for log in today_logs:
        schedule = db.query(models.MedicationSchedule).get(log.schedule_id)
        medicine = db.query(models.Medicine).get(schedule.medicine_id)
        logs_out.append({
            "log_id": log.id,
            "time": log.scheduled_time,
            "status": log.status,
            "medicine": medicine.name,
            "dosage": medicine.dosage,
            "instructions": schedule.instructions,
        })

    risk = ai_service.risk_score(patient)

    return {
        "patient": schemas.PatientOut.model_validate(patient),
        "today_medicines": sorted(logs_out, key=lambda x: x["time"]),
        "risk": risk,
    }


@app.post("/api/patient/log/{log_id}/action")
def log_action(log_id: int, body: schemas.LogActionRequest, db: Session = Depends(get_db)):
    log = db.query(models.MedicationLog).get(log_id)
    if not log:
        raise HTTPException(404, "Log not found")

    mapping = {"take": "taken", "skip": "skipped", "snooze": "snoozed"}
    if body.action not in mapping:
        raise HTTPException(400, "Invalid action")

    log.status = mapping[body.action]
    db.commit()
    return {"log_id": log.id, "status": log.status}


# ---------- AI CHATBOT ----------

@app.post("/api/chat", response_model=schemas.ChatResponse)
def chat(body: schemas.ChatRequest, db: Session = Depends(get_db)):
    patient = db.query(models.Patient).get(body.patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")

    context = {
        "name": patient.name,
        "condition": patient.condition,
        "health_score": patient.health_score,
    }
    reply, source, actions = ai_service.chat(body.message, context, db=db, patient_id=patient.id)

    db.add(models.ChatMessage(patient_id=patient.id, role="user", content=body.message))
    db.add(models.ChatMessage(patient_id=patient.id, role="assistant", content=reply))
    db.commit()

    return {"reply": reply, "ai_source": source, "actions": actions}


@app.get("/api/chat/{patient_id}/history")
def chat_history(patient_id: int, db: Session = Depends(get_db)):
    msgs = (
        db.query(models.ChatMessage)
        .filter(models.ChatMessage.patient_id == patient_id)
        .order_by(models.ChatMessage.created_at)
        .all()
    )
    return [{"role": m.role, "content": m.content} for m in msgs]


# ---------- DOCTOR ----------

@app.get("/api/doctor/patients")
def doctor_patients(db: Session = Depends(get_db)):
    patients = db.query(models.Patient).all()
    result = []
    for p in patients:
        risk = ai_service.risk_score(p)
        result.append({
            **schemas.PatientOut.model_validate(p).model_dump(),
            "risk": risk,
        })
    return result


@app.get("/api/doctor/patient/{patient_id}")
def doctor_patient_detail(patient_id: int, db: Session = Depends(get_db)):
    patient = db.query(models.Patient).get(patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    prescriptions = (
        db.query(models.Prescription)
        .filter(models.Prescription.patient_id == patient_id)
        .all()
    )
    presc_out = []
    for pr in prescriptions:
        doctor = db.query(models.Doctor).get(pr.doctor_id)
        presc_out.append({
            "medicine_name": pr.medicine_name,
            "dosage": pr.dosage,
            "notes": pr.notes,
            "doctor": doctor.name if doctor else "Unknown",
        })
    return {
        "patient": schemas.PatientOut.model_validate(patient),
        "risk": ai_service.risk_score(patient),
        "prescriptions": presc_out,
    }


@app.post("/api/doctor/prescription")
def create_prescription(body: schemas.PrescriptionCreate, db: Session = Depends(get_db)):
    presc = models.Prescription(**body.model_dump())
    db.add(presc)
    db.commit()
    db.refresh(presc)
    return {"id": presc.id, "status": "created"}


# ---------- PHARMACY ----------

@app.get("/api/pharmacy/inventory")
def pharmacy_inventory(db: Session = Depends(get_db)):
    medicines = db.query(models.Medicine).all()
    result = []
    for m in medicines:
        forecast = ai_service.predict_inventory(m.stock, m.daily_usage_rate, m.reorder_point)
        result.append({
            **schemas.MedicineOut.model_validate(m).model_dump(),
            "forecast": forecast,
        })
    return result


# ---------- HOSPITAL ----------

@app.get("/api/hospital/dashboard")
def hospital_dashboard(db: Session = Depends(get_db)):
    stats = db.query(models.HospitalStat).all()
    return {s.metric: s.value for s in stats}


# ---------- SUPPLY CHAIN ----------

@app.get("/api/supply-chain")
def supply_chain(db: Session = Depends(get_db)):
    nodes = db.query(models.SupplyChainNode).all()
    return [
        {
            "stage": n.stage,
            "medicine_name": n.medicine_name,
            "units_in_transit": n.units_in_transit,
            "status": n.status,
            "eta_days": n.eta_days,
        }
        for n in nodes
    ]


# ---------- IoT / WEARABLES (simulated device feed) ----------

@app.get("/api/patient/{patient_id}/wearable/history")
def wearable_history(patient_id: int, db: Session = Depends(get_db)):
    patient = db.query(models.Patient).get(patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    iot_service.init_patient(patient_id, patient.heart_rate, patient.blood_pressure)
    return iot_service.get_history(patient_id)


@app.websocket("/ws/wearable/{patient_id}")
async def wearable_feed(websocket: WebSocket, patient_id: int):
    await websocket.accept()

    db = SessionLocal()
    patient = db.query(models.Patient).get(patient_id)
    db.close()
    if not patient:
        await websocket.close(code=4004)
        return

    iot_service.init_patient(patient_id, patient.heart_rate, patient.blood_pressure)

    try:
        # Send recent history immediately so the chart isn't empty on connect
        await websocket.send_json({"type": "history", "readings": iot_service.get_history(patient_id)})

        while True:
            await asyncio.sleep(2)
            reading = iot_service.tick(patient_id)
            await websocket.send_json({"type": "reading", "reading": reading})
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await websocket.close()
        except Exception:
            pass
