from database import SessionLocal, engine, Base
from models import (
    Patient, Doctor, Medicine, MedicationSchedule, MedicationLog,
    Prescription, HospitalStat, SupplyChainNode
)


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    if db.query(Patient).first():
        db.close()
        return  # already seeded

    # Patients
    p1 = Patient(name="Ravi Kumar", age=58, condition="Type 2 Diabetes",
                 health_score=82, sleep_score=80, exercise_score=60,
                 water_score=70, blood_pressure="128/84", heart_rate=76,
                 risk_level="Medium")
    p2 = Patient(name="Anjali Rao", age=34, condition="Hypertension",
                 health_score=91, sleep_score=88, exercise_score=75,
                 water_score=85, blood_pressure="118/76", heart_rate=68,
                 risk_level="Low")
    p3 = Patient(name="Suresh Iyer", age=71, condition="Heart Disease",
                 health_score=58, sleep_score=50, exercise_score=30,
                 water_score=55, blood_pressure="148/92", heart_rate=104,
                 risk_level="High")
    db.add_all([p1, p2, p3])
    db.flush()

    # Doctors
    d1 = Doctor(name="Dr. Priya Menon", specialty="Endocrinology")
    d2 = Doctor(name="Dr. Arjun Nair", specialty="Cardiology")
    db.add_all([d1, d2])
    db.flush()

    # Medicines
    m1 = Medicine(name="Metformin", dosage="500 mg", stock=120,
                  daily_usage_rate=6, reorder_point=40, expiry="2027-03-01")
    m2 = Medicine(name="Amlodipine", dosage="5 mg", stock=25,
                  daily_usage_rate=4, reorder_point=30, expiry="2026-11-15")
    m3 = Medicine(name="Atorvastatin", dosage="20 mg", stock=200,
                  daily_usage_rate=5, reorder_point=50, expiry="2027-06-20")
    m4 = Medicine(name="Aspirin", dosage="75 mg", stock=15,
                  daily_usage_rate=3, reorder_point=25, expiry="2026-09-10")
    db.add_all([m1, m2, m3, m4])
    db.flush()

    # Schedules
    s1 = MedicationSchedule(patient_id=p1.id, medicine_id=m1.id,
                             time_of_day="08:00", instructions="Take after breakfast")
    s2 = MedicationSchedule(patient_id=p1.id, medicine_id=m3.id,
                             time_of_day="20:00", instructions="Take after dinner")
    s3 = MedicationSchedule(patient_id=p2.id, medicine_id=m2.id,
                             time_of_day="09:00", instructions="Take with water")
    s4 = MedicationSchedule(patient_id=p3.id, medicine_id=m4.id,
                             time_of_day="08:30", instructions="Take after breakfast")
    s5 = MedicationSchedule(patient_id=p3.id, medicine_id=m2.id,
                             time_of_day="21:00", instructions="Take before bed")
    db.add_all([s1, s2, s3, s4, s5])
    db.flush()

    # Logs (today)
    db.add_all([
        MedicationLog(patient_id=p1.id, schedule_id=s1.id, scheduled_time="08:00", status="taken"),
        MedicationLog(patient_id=p1.id, schedule_id=s2.id, scheduled_time="20:00", status="pending"),
        MedicationLog(patient_id=p2.id, schedule_id=s3.id, scheduled_time="09:00", status="taken"),
        MedicationLog(patient_id=p3.id, schedule_id=s4.id, scheduled_time="08:30", status="skipped"),
        MedicationLog(patient_id=p3.id, schedule_id=s5.id, scheduled_time="21:00", status="pending"),
    ])

    # Prescriptions
    db.add_all([
        Prescription(patient_id=p1.id, doctor_id=d1.id, medicine_name="Metformin",
                     dosage="500 mg", notes="Twice daily with meals."),
        Prescription(patient_id=p3.id, doctor_id=d2.id, medicine_name="Aspirin",
                     dosage="75 mg", notes="Monitor for bleeding."),
    ])

    # Hospital stats
    db.add_all([
        HospitalStat(metric="beds_total", value=180),
        HospitalStat(metric="beds_occupied", value=142),
        HospitalStat(metric="icu_total", value=24),
        HospitalStat(metric="icu_occupied", value=19),
        HospitalStat(metric="doctors_on_duty", value=37),
        HospitalStat(metric="patients_today", value=256),
        HospitalStat(metric="avg_waiting_minutes", value=28),
        HospitalStat(metric="ambulances_available", value=6),
    ])

    # Supply chain
    db.add_all([
        SupplyChainNode(stage="Manufacturer", medicine_name="Amlodipine",
                         units_in_transit=500, status="On Time", eta_days=5),
        SupplyChainNode(stage="Distributor", medicine_name="Amlodipine",
                         units_in_transit=500, status="Delayed", eta_days=3),
        SupplyChainNode(stage="Warehouse", medicine_name="Aspirin",
                         units_in_transit=800, status="Shortage Risk", eta_days=1),
        SupplyChainNode(stage="Pharmacy", medicine_name="Metformin",
                         units_in_transit=300, status="On Time", eta_days=1),
    ])

    db.commit()
    db.close()
    print("Seed data created.")


if __name__ == "__main__":
    seed()
