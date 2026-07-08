"""
AI layer for HealthSync AI.

Two things live here:

1. A real *agentic* chatbot: when ANTHROPIC_API_KEY is set, chat() gives Claude
   a set of tools (log a dose, check pharmacy stock, pull today's schedule,
   get a risk assessment) and lets the model decide when to call them. Tool
   calls are executed for real against the database — this isn't just a
   conversation, it performs the action and reports back what it did.

2. A deterministic fallback for every one of those same actions, used when no
   API key is configured, so the "execution" behavior works in offline demo
   mode too (via simple keyword matching instead of a model deciding).

To go live with real Claude tool-use:
  1. Put ANTHROPIC_API_KEY=sk-ant-... in backend/.env
  2. Restart the server.
"""
import os
import json
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()

_client = None
if ANTHROPIC_API_KEY:
    try:
        import anthropic
        _client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    except Exception:
        _client = None


SYSTEM_PROMPT = (
    "You are HealthSync AI's in-app assistant. You help patients manage their "
    "medication schedule and general wellness questions in plain, warm language. "
    "You have tools to look up today's medications, mark a dose as taken/"
    "skipped/snoozed, check pharmacy stock, and pull the patient's AI risk "
    "assessment — use them whenever the patient's message calls for one of "
    "those actions, rather than just describing what you would do. You are "
    "NOT a doctor: for anything about dosage changes, symptoms, or "
    "emergencies, tell the patient clearly to contact their doctor or "
    "pharmacist rather than guessing. Keep replies short — 2-4 sentences."
)

TOOLS = [
    {
        "name": "get_today_medications",
        "description": "Get the patient's medication schedule and status for today.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "log_medication_action",
        "description": "Mark a specific scheduled medication as taken, skipped, or snoozed for the patient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "medicine_name": {"type": "string", "description": "Name of the medicine, e.g. Metformin"},
                "action": {"type": "string", "enum": ["take", "skip", "snooze"]},
            },
            "required": ["medicine_name", "action"],
        },
    },
    {
        "name": "check_pharmacy_stock",
        "description": "Check current stock level and days-remaining forecast for a medicine.",
        "input_schema": {
            "type": "object",
            "properties": {"medicine_name": {"type": "string"}},
            "required": ["medicine_name"],
        },
    },
    {
        "name": "get_risk_assessment",
        "description": "Get the patient's current AI-calculated health risk band and contributing factors.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


# ---------------------------------------------------------------------------
# Tool execution — real DB actions shared by both Claude tool-use and mock mode
# ---------------------------------------------------------------------------

def _find_log_by_medicine(db, patient_id, medicine_name):
    from models import MedicationLog, MedicationSchedule, Medicine

    logs = (
        db.query(MedicationLog)
        .join(MedicationSchedule, MedicationLog.schedule_id == MedicationSchedule.id)
        .join(Medicine, MedicationSchedule.medicine_id == Medicine.id)
        .filter(MedicationLog.patient_id == patient_id)
        .filter(Medicine.name.ilike(f"%{medicine_name}%"))
        .all()
    )
    if not logs:
        return None
    pending = [l for l in logs if l.status == "pending"]
    return pending[0] if pending else logs[0]


def execute_tool(name: str, tool_input: dict, db, patient_id: int) -> dict:
    from models import Patient, Medicine, MedicationLog

    if name == "get_today_medications":
        logs = db.query(MedicationLog).filter(MedicationLog.patient_id == patient_id).all()
        meds = [
            {"medicine": log.schedule.medicine.name, "time": log.scheduled_time, "status": log.status}
            for log in logs
        ]
        return {"medications": meds}

    if name == "log_medication_action":
        med_name = tool_input.get("medicine_name", "")
        action = tool_input.get("action", "")
        mapping = {"take": "taken", "skip": "skipped", "snooze": "snoozed"}
        if action not in mapping:
            return {"success": False, "message": "Invalid action."}
        log = _find_log_by_medicine(db, patient_id, med_name)
        if not log:
            return {"success": False, "message": f"No scheduled medication found matching '{med_name}'."}
        log.status = mapping[action]
        db.commit()
        return {
            "success": True,
            "message": f"{log.schedule.medicine.name} marked as {mapping[action]}.",
            "log_id": log.id,
        }

    if name == "check_pharmacy_stock":
        med_name = tool_input.get("medicine_name", "")
        med = db.query(Medicine).filter(Medicine.name.ilike(f"%{med_name}%")).first()
        if not med:
            return {"success": False, "message": f"No medicine found matching '{med_name}'."}
        forecast = predict_inventory(med.stock, med.daily_usage_rate, med.reorder_point)
        return {"success": True, "medicine": med.name, "stock": med.stock, **forecast}

    if name == "get_risk_assessment":
        patient = db.query(Patient).get(patient_id)
        return risk_score(patient)

    return {"success": False, "message": f"Unknown tool '{name}'."}


# ---------------------------------------------------------------------------
# Chat entry point
# ---------------------------------------------------------------------------

def chat(message: str, patient_context: dict, db=None, patient_id=None):
    """Returns (reply_text, source, actions).
    source is 'claude' or 'mock'. actions is a list of {tool, input, result}
    describing anything actually executed against the database.
    """
    if _client and db is not None and patient_id is not None:
        try:
            return _claude_agentic_chat(message, patient_context, db, patient_id)
        except Exception:
            reply, actions = _mock_chat(message, patient_context, db, patient_id)
            return reply, "mock", actions

    reply, actions = _mock_chat(message, patient_context, db, patient_id)
    return reply, "mock", actions


def _claude_agentic_chat(message, ctx, db, patient_id):
    context_str = (
        f"Patient: {ctx.get('name')}, condition: {ctx.get('condition')}, "
        f"health score: {ctx.get('health_score')}/100."
    )
    messages = [{"role": "user", "content": f"{context_str}\n\nPatient asks: {message}"}]
    actions = []

    for _ in range(4):  # cap tool-use round-trips
        resp = _client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})

        tool_uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
        if not tool_uses:
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            return text.strip(), "claude", actions

        tool_results = []
        for tu in tool_uses:
            result = execute_tool(tu.name, tu.input, db, patient_id)
            actions.append({"tool": tu.name, "input": tu.input, "result": result})
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tu.id,
                "content": json.dumps(result),
            })
        messages.append({"role": "user", "content": tool_results})

    return "I ran into trouble completing that — could you try rephrasing?", "claude", actions


def _mock_chat(message: str, ctx: dict, db, patient_id):
    """Keyword-driven fallback that still performs real actions, no LLM needed."""
    m = message.lower()
    actions = []

    def find_medicine(all_meds):
        return next((med for med in all_meds if med.name.lower() in m), None)

    if db is not None and patient_id is not None:
        from models import Medicine
        all_meds = db.query(Medicine).all()

        action = None
        if any(w in m for w in ["took", "taken", "take "]):
            action = "take"
        elif "skip" in m:
            action = "skip"
        elif "snooze" in m or "later" in m:
            action = "snooze"

        if action:
            matched = find_medicine(all_meds)
            if matched:
                result = execute_tool(
                    "log_medication_action",
                    {"medicine_name": matched.name, "action": action},
                    db, patient_id,
                )
                actions.append({"tool": "log_medication_action",
                                 "input": {"medicine_name": matched.name, "action": action},
                                 "result": result})
                if result.get("success"):
                    return f"Done — {result['message']}", actions
                return result.get("message", "I couldn't find that medication."), actions

        if any(w in m for w in ["stock", "refill", "running out", "how much"]):
            matched = find_medicine(all_meds)
            if matched:
                result = execute_tool("check_pharmacy_stock", {"medicine_name": matched.name}, db, patient_id)
                actions.append({"tool": "check_pharmacy_stock",
                                 "input": {"medicine_name": matched.name}, "result": result})
                note = " I'd suggest reordering soon." if result.get("should_reorder") else " Stock looks healthy."
                return (f"{matched.name}: {result['stock']} units in stock, about "
                        f"{result['days_remaining']} days remaining.{note}"), actions

        if "risk" in m or "how am i doing" in m or "how's my health" in m:
            result = execute_tool("get_risk_assessment", {}, db, patient_id)
            actions.append({"tool": "get_risk_assessment", "input": {}, "result": result})
            factors = ", ".join(result["factors"])
            return (f"Your current risk band is {result['risk_band']} "
                     f"({result['risk_score']}/100). Key factors: {factors}."), actions

        if "today" in m and ("medic" in m or "dose" in m or "schedule" in m):
            result = execute_tool("get_today_medications", {}, db, patient_id)
            actions.append({"tool": "get_today_medications", "input": {}, "result": result})
            if not result["medications"]:
                return "Nothing is scheduled for you today.", actions
            lines = [f"{x['time']} — {x['medicine']} ({x['status']})" for x in result["medications"]]
            return "Today's schedule: " + "; ".join(lines) + ".", actions

    return _mock_reply(message, ctx), actions


def _mock_reply(message: str, ctx: dict) -> str:
    m = message.lower()
    name = ctx.get("name", "there")

    if "forgot" in m or "missed" in m:
        return (
            f"Hi {name}, if you've missed a dose, don't double up without "
            "checking first — the right move depends on the specific "
            "medicine and how much time has passed. Please contact your "
            "doctor or pharmacist to confirm."
        )
    if "side effect" in m or "feel" in m or "sick" in m:
        return (
            f"I hear you, {name}. I can't assess symptoms, but please "
            "reach out to your doctor if anything feels wrong — especially "
            "if it's new or severe."
        )
    return (
        f"Thanks for the message, {name}. I'm running in offline demo mode "
        "right now (no AI key configured), so I rely on keyword matching "
        "rather than a full conversation. Try things like 'I took my "
        "Metformin', 'how much Aspirin is left', or 'what's my risk score' — "
        "those actually execute against your data. Add an ANTHROPIC_API_KEY "
        "to unlock full free-form conversation and tool use."
    )


# ---------------------------------------------------------------------------
# Deterministic forecasting / scoring — no LLM needed for these
# ---------------------------------------------------------------------------

def predict_inventory(stock: int, daily_usage_rate: float, reorder_point: int) -> dict:
    days_remaining = round(stock / daily_usage_rate, 1) if daily_usage_rate > 0 else 999
    suggested_reorder = max(reorder_point * 3, int(daily_usage_rate * 14))
    should_reorder = stock <= reorder_point
    return {
        "days_remaining": days_remaining,
        "should_reorder": should_reorder,
        "suggested_reorder_qty": suggested_reorder,
    }


def risk_score(patient) -> dict:
    score = 0
    factors = []

    if patient.health_score < 60:
        score += 30
        factors.append("Low overall health score")
    if patient.sleep_score < 60:
        score += 15
        factors.append("Poor sleep pattern")
    if patient.exercise_score < 50:
        score += 15
        factors.append("Low physical activity")
    try:
        systolic = int(patient.blood_pressure.split("/")[0])
        if systolic >= 140:
            score += 25
            factors.append("Elevated blood pressure")
    except Exception:
        pass
    if patient.heart_rate > 100 or patient.heart_rate < 50:
        score += 15
        factors.append("Abnormal resting heart rate")

    if score >= 55:
        band = "High"
    elif score >= 25:
        band = "Medium"
    else:
        band = "Low"

    if not factors:
        factors.append("All monitored indicators within normal range")

    return {"risk_band": band, "risk_score": min(score, 100), "factors": factors}
