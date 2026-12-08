# 📍 RoomRadar
Live availability and booking for campus study rooms and labs.

**Problem:** Students waste time walking around campus searching for a free room, and double bookings cause conflicts.
**Solution:** One page that shows what's free right now, blocks overlapping bookings, and lets you book in plain English.

## Features
- Live Free / Occupied status with filters (type, status, seats)
- Booking form with automatic double-booking prevention
- Smart Booking: "lab for 4 people tomorrow 3 to 5 pm" (Claude AI, with offline fallback)
- My Bookings with cancel

## Project structure
```
roomradar/
├── app.py            # UI (Streamlit)
├── database.py       # SQLite + booking rules
├── ai_parser.py      # natural-language parsing
├── requirements.txt
└── .streamlit/config.toml
```

## Run locally
```
pip install -r requirements.txt
streamlit run app.py
```
Optional AI: set `ANTHROPIC_API_KEY` (environment variable or `.streamlit/secrets.toml`). Without it, the rule-based parser is used.

## Deploy (free)
1. Push this folder to a GitHub repo.
2. Go to share.streamlit.io, click New app, choose the repo and `app.py`.
3. (Optional) Settings > Secrets: `ANTHROPIC_API_KEY = "your-key"`.

## Future scope
Login (college email), QR check-in, auto-release of no-shows, admin analytics, notifications.
