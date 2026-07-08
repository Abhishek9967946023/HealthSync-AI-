from pydantic import BaseModel
from typing import Optional


class MedicineOut(BaseModel):
    id: int
    name: str
    dosage: str
    stock: int
    daily_usage_rate: float
    reorder_point: int
    expiry: str

    class Config:
        from_attributes = True


class ScheduleOut(BaseModel):
    id: int
    time_of_day: str
    instructions: str
    medicine: MedicineOut

    class Config:
        from_attributes = True


class LogOut(BaseModel):
    id: int
    scheduled_time: str
    status: str
    schedule: ScheduleOut

    class Config:
        from_attributes = True


class PatientOut(BaseModel):
    id: int
    name: str
    age: int
    condition: str
    health_score: int
    sleep_score: int
    exercise_score: int
    water_score: int
    blood_pressure: str
    heart_rate: int
    risk_level: str

    class Config:
        from_attributes = True


class LogActionRequest(BaseModel):
    action: str  # "take" | "skip" | "snooze"


class ChatRequest(BaseModel):
    patient_id: int
    message: str


class ChatResponse(BaseModel):
    reply: str
    ai_source: str  # "claude" | "mock"
    actions: list = []


class PrescriptionCreate(BaseModel):
    patient_id: int
    doctor_id: int
    medicine_name: str
    dosage: str
    notes: Optional[str] = ""
