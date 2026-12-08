"""Database layer for RoomRadar (SQLite). No Streamlit code lives here."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "roomradar.db"
FMT = "%Y-%m-%dT%H:%M"          # bookings are stored as sortable ISO strings
MAX_HOURS = 4                    # longest allowed booking

ROOM_TYPES = ["Study Room", "Computer Lab", "Seminar Hall", "Meeting Room"]

# Sample campus data (replace with your own rooms)
SEED_ROOMS = [
    ("Study Room A1", "Study Room", 6, "Library, Floor 1"),
    ("Study Room A2", "Study Room", 4, "Library, Floor 1"),
    ("Study Room B1", "Study Room", 8, "Library, Floor 2"),
    ("CS Lab 1", "Computer Lab", 40, "Block C, Floor 1"),
    ("CS Lab 2", "Computer Lab", 30, "Block C, Floor 2"),
    ("Electronics Lab", "Computer Lab", 25, "Block D, Floor 1"),
    ("Seminar Hall", "Seminar Hall", 120, "Main Block"),
    ("Meeting Room M1", "Meeting Room", 10, "Admin Block"),
]


def to_str(dt: datetime) -> str:
    return dt.strftime(FMT)


def to_dt(s: str) -> datetime:
    return datetime.strptime(s, FMT)


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, isolation_level=None)  # manual transactions
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                type TEXT NOT NULL,
                capacity INTEGER NOT NULL,
                location TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL REFERENCES rooms(id),
                user_name TEXT NOT NULL,
                purpose TEXT,
                start_ts TEXT NOT NULL,
                end_ts TEXT NOT NULL
            );
            """
        )
        if conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO rooms (name, type, capacity, location) VALUES (?,?,?,?)",
                SEED_ROOMS,
            )


def get_rooms():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM rooms ORDER BY type, name")]


def room_status(now: datetime):
    """Return every room with a live status: Free or Occupied (plus a detail line)."""
    now_s = to_str(now)
    result = []
    with connect() as conn:
        for room in get_rooms():
            current = conn.execute(
                "SELECT user_name, end_ts FROM bookings "
                "WHERE room_id=? AND start_ts<=? AND end_ts>?",
                (room["id"], now_s, now_s),
            ).fetchone()
            nxt = conn.execute(
                "SELECT start_ts FROM bookings WHERE room_id=? AND start_ts>? "
                "ORDER BY start_ts LIMIT 1",
                (room["id"], now_s),
            ).fetchone()
            if current:
                room["status"] = "Occupied"
                room["detail"] = f"Until {to_dt(current['end_ts']):%H:%M} · booked by {current['user_name']}"
            else:
                room["status"] = "Free"
                if nxt and to_dt(nxt["start_ts"]).date() == now.date():
                    room["detail"] = f"Free until {to_dt(nxt['start_ts']):%H:%M}"
                else:
                    room["detail"] = "Free for the rest of the day"
            result.append(room)
    return result


def find_available_rooms(start: datetime, end: datetime, capacity: int = 1, room_type=None):
    """Rooms that fit the group size/type and have no overlapping booking."""
    query = (
        "SELECT * FROM rooms WHERE capacity>=? "
        "AND id NOT IN (SELECT room_id FROM bookings WHERE start_ts<? AND end_ts>?)"
    )
    params = [capacity, to_str(end), to_str(start)]
    if room_type:
        query += " AND type=?"
        params.append(room_type)
    query += " ORDER BY capacity"   # smallest suitable room first
    with connect() as conn:
        return [dict(r) for r in conn.execute(query, params)]


def create_booking(room_id: int, user: str, start: datetime, end: datetime,
                   purpose: str, now: datetime):
    """Validate and save a booking. Returns (success, message)."""
    user = user.strip()
    if not user:
        return False, "Please enter your name."
    if end <= start:
        return False, "End time must be after start time."
    if end <= now:
        return False, "That time slot is already over."
    if (end - start).total_seconds() > MAX_HOURS * 3600:
        return False, f"Bookings can be at most {MAX_HOURS} hours."

    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")   # lock so two users can't grab the same slot
        # Overlap rule: new_start < existing_end AND new_end > existing_start
        clash = conn.execute(
            "SELECT user_name, start_ts, end_ts FROM bookings "
            "WHERE room_id=? AND start_ts<? AND end_ts>?",
            (room_id, to_str(end), to_str(start)),
        ).fetchone()
        if clash:
            conn.execute("ROLLBACK")
            return False, (f"Slot clashes with an existing booking "
                           f"({to_dt(clash['start_ts']):%H:%M}–{to_dt(clash['end_ts']):%H:%M}).")
        conn.execute(
            "INSERT INTO bookings (room_id, user_name, purpose, start_ts, end_ts) VALUES (?,?,?,?,?)",
            (room_id, user, purpose.strip(), to_str(start), to_str(end)),
        )
        conn.execute("COMMIT")
    return True, "Booking confirmed!"


def cancel_booking(booking_id: int, user: str) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM bookings WHERE id=? AND lower(user_name)=lower(?)",
            (booking_id, user.strip()),
        )
        return cur.rowcount > 0


def get_bookings(now: datetime, user: str = None):
    """Upcoming/ongoing bookings, optionally for one user."""
    query = (
        "SELECT b.id, r.name AS room, b.user_name, b.purpose, b.start_ts, b.end_ts "
        "FROM bookings b JOIN rooms r ON r.id=b.room_id WHERE b.end_ts>?"
    )
    params = [to_str(now)]
    if user:
        query += " AND lower(b.user_name)=lower(?)"
        params.append(user.strip())
    query += " ORDER BY b.start_ts"
    with connect() as conn:
        return [dict(r) for r in conn.execute(query, params)]
