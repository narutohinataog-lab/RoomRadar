"""Turns a sentence like 'lab for 4 people tomorrow 3 to 5 pm' into booking details.

Uses Claude when an API key is available; otherwise falls back to a rule-based
parser, so the app works offline and never breaks during a demo.
"""
import json
import re
from datetime import date, timedelta

ROOM_TYPES = ["Study Room", "Computer Lab", "Seminar Hall", "Meeting Room"]


def _to_24(hour: int, minute: int, meridiem):
    if meridiem == "pm" and hour < 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    return hour, minute


def _rule_based(text: str, today: date) -> dict:
    t = text.lower()

    cap = re.search(r"(\d+)\s*(?:people|persons|students|members|seats|pax|of us)", t)
    capacity = int(cap.group(1)) if cap else 1

    room_type = None
    for keyword, name in [("lab", "Computer Lab"), ("study", "Study Room"),
                          ("seminar", "Seminar Hall"), ("hall", "Seminar Hall"),
                          ("meeting", "Meeting Room")]:
        if keyword in t:
            room_type = name
            break

    day = today
    iso = re.search(r"\d{4}-\d{2}-\d{2}", t)
    if "tomorrow" in t:
        day = today + timedelta(days=1)
    elif iso:
        day = date.fromisoformat(iso.group(0))

    tm = re.search(
        r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:to|-|–|until|till)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not tm:
        return {"error": "Couldn't find a time range. Try: 'lab for 4 people tomorrow 3 to 5 pm'."}

    sh, sm, sap, eh, em, eap = (tm.group(i) for i in range(1, 7))
    sh, eh, sm, em = int(sh), int(eh), int(sm or 0), int(em or 0)
    sap, eap = sap or eap, eap or sap
    if not sap and sh < 8:           # '3 to 5' with no am/pm -> assume afternoon
        sap = eap = "pm"
    sh, sm = _to_24(sh, sm, sap)
    eh, em = _to_24(eh, em, eap)
    if (eh, em) <= (sh, sm) and not eap:
        eh += 12

    return {
        "room_type": room_type, "capacity": capacity, "date": day.isoformat(),
        "start": f"{sh:02d}:{sm:02d}", "end": f"{eh:02d}:{em:02d}", "source": "rule-based",
    }


def _with_llm(text: str, today: date, api_key: str) -> dict:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    prompt = (
        f"Today is {today.isoformat()}. Extract a campus room booking request from the text.\n"
        f"Reply with ONLY JSON, no markdown: "
        f'{{"room_type": one of {ROOM_TYPES} or null, "capacity": integer (default 1), '
        f'"date": "YYYY-MM-DD", "start": "HH:MM" 24h, "end": "HH:MM" 24h}}\n'
        f'If no time range is given, reply {{"error": "short explanation"}}.\n\nText: {text}'
    )
    msg = client.messages.create(
        model="claude-sonnet-4-6", max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = "".join(b.text for b in msg.content if b.type == "text")
    data = json.loads(re.sub(r"```json|```", "", raw).strip())
    data["source"] = "AI"
    return data


def parse_request(text: str, today: date, api_key: str = None) -> dict:
    if not text.strip():
        return {"error": "Please type your request first."}
    if api_key:
        try:
            return _with_llm(text, today, api_key)
        except Exception:
            pass                       # any failure -> use the offline parser
    return _rule_based(text, today)
