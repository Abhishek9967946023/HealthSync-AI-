"""
Core data model for HealthSync AI.
Kept intentionally compact — one table per real-world entity mentioned
in the product brief, enough to drive every screen in the frontend.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text
)
from sqlalchemy.orm import relationship
from database import Base


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    age = Column(Integer)
    condition = Column(String)          # e.g. "Type 2 Diabetes"
    health_score = Column(Integer, default=80)
    sleep_score = Column(Integer, default=75)
    exercise_score = Column(Integer, default=60)
    water_score = Column(Integer, default=70)
    blood_pressure = Column(String, default="120/80")
    heart_rate = Column(Integer, default=72)
    risk_level = Column(String, default="Low")  # Low / Medium / High

    schedules = relationship("MedicationSchedule", back_populates="patient")
    logs = relationship("MedicationLog", back_populates="patient")
    prescriptions = relationship("Prescription", back_populates="patient")


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    specialty = Column(String)

    prescriptions = relationship("Prescription", back_populates="doctor")


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    dosage = Column(String)             # "500 mg"
    stock = Column(Integer, default=0)
    daily_usage_rate = Column(Float, default=1.0)  # units consumed per day (all patients)
    reorder_point = Column(Integer, default=30)
    expiry = Column(String, default="")


class MedicationSchedule(Base):
    __tablename__ = "medication_schedules"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    medicine_id = Column(Integer, ForeignKey("medicines.id"))
    time_of_day = Column(String)        # "08:00"
    instructions = Column(String)       # "Take after breakfast"

    patient = relationship("Patient", back_populates="schedules")
    medicine = relationship("Medicine")


class MedicationLog(Base):
    __tablename__ = "medication_logs"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    schedule_id = Column(Integer, ForeignKey("medication_schedules.id"))
    scheduled_time = Column(String)
    status = Column(String, default="pending")  # pending / taken / skipped / snoozed
    logged_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="logs")
    schedule = relationship("MedicationSchedule")


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    doctor_id = Column(Integer, ForeignKey("doctors.id"))
    medicine_name = Column(String)
    dosage = Column(String)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    patient = relationship("Patient", back_populates="prescriptions")
    doctor = relationship("Doctor", back_populates="prescriptions")


class HospitalStat(Base):
    __tablename__ = "hospital_stats"

    id = Column(Integer, primary_key=True, index=True)
    metric = Column(String)   # "beds_total", "beds_occupied", "icu_total", ...
    value = Column(Integer)


class SupplyChainNode(Base):
    __tablename__ = "supply_chain_nodes"

    id = Column(Integer, primary_key=True, index=True)
    stage = Column(String)     # Manufacturer / Distributor / Warehouse / Hospital / Pharmacy
    medicine_name = Column(String)
    units_in_transit = Column(Integer, default=0)
    status = Column(String, default="On Time")  # On Time / Delayed / Shortage Risk
    eta_days = Column(Integer, default=2)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    role = Column(String)      # "user" or "assistant"
    content = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
