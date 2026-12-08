"""RoomRadar: live campus room & lab availability with smart booking."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st

import database as db
from ai_parser import parse_request

TIMEZONE = ZoneInfo("Asia/Kolkata")   # servers often run in UTC, so fix local time

st.set_page_config(page_title="RoomRadar", page_icon="📍", layout="wide")

st.markdown(
    """
    <style>
    .rr-card {border:1px solid rgba(128,128,128,.3); border-radius:12px;
              padding:14px 16px; margin-bottom:12px;}
    .rr-badge {color:#fff; padding:2px 10px; border-radius:999px;
               font-size:.75rem; font-weight:600; float:right;}
    .rr-sub {opacity:.7; font-size:.85rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def setup():
    db.init_db()
    return True


setup()


def now_local() -> datetime:
    return datetime.now(TIMEZONE).replace(tzinfo=None, second=0, microsecond=0)


def get_api_key():
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        return os.getenv("ANTHROPIC_API_KEY")


def fmt_range(start_ts: str, end_ts: str) -> str:
    s, e = db.to_dt(start_ts), db.to_dt(end_ts)
    return f"{s:%a %d %b} · {s:%H:%M}–{e:%H:%M}"


def room_card(room: dict) -> None:
    color = "#16a34a" if room["status"] == "Free" else "#dc2626"
    st.markdown(
        f"""<div class="rr-card" style="border-left:6px solid {color}">
        <span class="rr-badge" style="background:{color}">{room['status']}</span>
        <b>{room['name']}</b><br>
        <span class="rr-sub">{room['type']} · {room['capacity']} seats · {room['location']}</span><br>
        <span class="rr-sub">{room['detail']}</span></div>""",
        unsafe_allow_html=True,
    )


def next_quarter(dt: datetime) -> datetime:
    return (dt + timedelta(minutes=15 - dt.minute % 15)).replace(second=0)


# ---------- Sidebar ----------
now = now_local()
with st.sidebar:
    st.title("📍 RoomRadar")
    st.caption("Find and book free study rooms & labs on campus.")
    user_name = st.text_input("Your name", placeholder="e.g. Aarav Sharma")
    st.divider()
    st.caption(f"Local time: {now:%a %d %b, %H:%M}")
    st.caption("Tip: use the same name to view or cancel your bookings.")

st.title("📍 RoomRadar")
st.caption("Stop wandering around campus. See what's free right now and book in seconds.")

tab_live, tab_book, tab_ai, tab_mine = st.tabs(
    ["🟢 Live Status", "📝 Book a Room", "✨ Smart Booking", "📅 My Bookings"]
)

# ---------- Tab 1: live status ----------
with tab_live:
    rooms = db.room_status(now)
    free = sum(r["status"] == "Free" for r in rooms)
    c1, c2, c3 = st.columns(3)
    c1.metric("Free now", free)
    c2.metric("Occupied", len(rooms) - free)
    c3.metric("Upcoming bookings", len(db.get_bookings(now)))

    f1, f2, f3 = st.columns(3)
    type_filter = f1.selectbox("Room type", ["All"] + db.ROOM_TYPES)
    status_filter = f2.selectbox("Status", ["All", "Free", "Occupied"])
    min_cap = f3.number_input("Minimum seats", 1, 200, 1)

    shown = [r for r in rooms
             if (type_filter == "All" or r["type"] == type_filter)
             and (status_filter == "All" or r["status"] == status_filter)
             and r["capacity"] >= min_cap]
    if not shown:
        st.info("No rooms match these filters.")
    cols = st.columns(2)
    for i, room in enumerate(shown):
        with cols[i % 2]:
            room_card(room)

# ---------- Tab 2: manual booking ----------
with tab_book:
    all_rooms = db.get_rooms()
    names = {f"{r['name']} ({r['type']}, {r['capacity']} seats)": r["id"] for r in all_rooms}
    with st.form("booking_form"):
        choice = st.selectbox("Room", list(names))
        day = st.date_input("Date", value=now.date(), min_value=now.date())
        t1, t2 = st.columns(2)
        default_start = next_quarter(now)
        start_t = t1.time_input("Start time", value=default_start.time(), step=900)
        end_t = t2.time_input("End time", value=(default_start + timedelta(hours=1)).time(), step=900)
        purpose = st.text_input("Purpose (optional)", placeholder="Group study, project meeting…")
        submitted = st.form_submit_button("Book room", type="primary")
    if submitted:
        ok, msg = db.create_booking(
            names[choice], user_name, datetime.combine(day, start_t),
            datetime.combine(day, end_t), purpose, now)
        (st.success if ok else st.error)(msg)

# ---------- Tab 3: smart booking ----------
with tab_ai:
    st.write("Describe what you need in plain English.")
    query = st.text_area(
        "Your request",
        placeholder="Need a lab for 4 people tomorrow from 3 to 5 pm",
        label_visibility="collapsed")
    if st.button("Find rooms", type="primary"):
        st.session_state["ai_result"] = parse_request(query, now.date(), get_api_key())

    result = st.session_state.get("ai_result")
    if result:
        if "error" in result:
            st.warning(result["error"])
        else:
            start = datetime.fromisoformat(f"{result['date']}T{result['start']}")
            end = datetime.fromisoformat(f"{result['date']}T{result['end']}")
            st.info(
                f"Understood ({result['source']}): **{result.get('room_type') or 'Any room'}**, "
                f"**{result['capacity']}** people, {start:%a %d %b}, "
                f"{start:%H:%M}–{end:%H:%M}")
            matches = db.find_available_rooms(
                start, end, int(result["capacity"]), result.get("room_type"))
            if not matches:
                st.error("No free rooms match that request. Try a different time or room type.")
            for room in matches:
                a, b = st.columns([4, 1])
                a.markdown(f"**{room['name']}** · {room['capacity']} seats · {room['location']}")
                if b.button("Book", key=f"ai_book_{room['id']}"):
                    ok, msg = db.create_booking(
                        room["id"], user_name, start, end, "Smart booking", now)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.session_state.pop("ai_result", None)

# ---------- Tab 4: my bookings ----------
with tab_mine:
    if not user_name.strip():
        st.info("Enter your name in the sidebar to see and cancel your bookings.")
    else:
        mine = db.get_bookings(now, user_name)
        if not mine:
            st.write("You have no upcoming bookings.")
        for b in mine:
            a, c = st.columns([4, 1])
            a.markdown(f"**{b['room']}** · {fmt_range(b['start_ts'], b['end_ts'])}"
                       + (f"  \n_{b['purpose']}_" if b["purpose"] else ""))
            if c.button("Cancel", key=f"cancel_{b['id']}"):
                db.cancel_booking(b["id"], user_name)
                st.rerun()
    with st.expander("All upcoming bookings on campus"):
        rows = [{"Room": b["room"], "When": fmt_range(b["start_ts"], b["end_ts"]),
                 "Booked by": b["user_name"]} for b in db.get_bookings(now)]
        st.dataframe(rows, use_container_width=True, hide_index=True) if rows else st.write("Nothing booked yet.")
