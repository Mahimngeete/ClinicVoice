# ClinicVoice: AI Virtual Clinic Receptionist

ClinicVoice is a browser-based voice receptionist for a clinic. Patients talk (or type) to book, look up, reschedule or cancel appointments. A language model (Google Gemini) runs the conversation, but every booking action goes through validated backend code, and staff can review everything in an admin dashboard.

> **Demo project.** All clinic, doctor and patient data is fictional, and the assistant gives no medical advice. Do not enter real patient information.

![Receptionist page during a conversation](docs/screenshots/receptionist.png)

## Contents

- [Problem](#problem) · [Features](#features) · [Technology stack](#technology-stack) · [Architecture](#architecture) · [Project structure](#project-structure)
- [Getting started](#getting-started) · [Configuration](#configuration) · [Database](#database) · [Example usage](#example-usage) · [Screenshots](#screenshots)
- [API](#api) · [Testing](#testing) · [Security and privacy](#security-and-privacy) · [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations) · [Future improvements](#future-improvements) · [Contributing](#contributing) · [License](#license)

## Problem

Clinics spend much of their front-desk time on routine calls: which slots are free, book me in, move my appointment. A language model can hold that conversation naturally, but on its own it can also invent free slots, or claim a booking that never happened.

ClinicVoice separates the two jobs: **the model handles the conversation, and ordinary code makes the decisions.** The model can only act through a small set of tools, and the backend validates every call.

## Features

- **Voice conversation in the browser**, with a live transcript and a text box as an alternative.
- **Book, look up, reschedule and cancel** appointments, and answer questions about doctors and clinic hours.
- **Real availability only**: slots are computed from each doctor's schedule and existing bookings.
- **No double bookings**: enforced by a unique database index, even under concurrent requests.
- **Confirmation and identity checks** enforced in code, not just in the prompt.
- **Admin dashboard**: appointments, doctors, transcripts, conversation summaries and a timeline of every agent step.
- **Latency tracking** (average, p50, p95, max) for speech, LLM and tool stages.
- **Model fallback**: if the main Gemini model is unavailable or rate-limited, the next configured one is tried.

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 19, React Router 7, Vite 8, Tailwind CSS 4 (JavaScript) |
| Backend | Python, FastAPI, Uvicorn |
| Database | SQLite with SQLAlchemy 2 |
| Language model | Google Gemini API with function calling, called over HTTP with `httpx` |
| Speech-to-text | Browser Web Speech API |
| Text-to-speech | Browser `speechSynthesis` |
| Tests and linting | pytest, Ruff |

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (React)"]
        Mic[Microphone] --> STT[Web Speech STT]
        TTS[speechSynthesis]
        Admin[Admin dashboard]
    end
    subgraph Backend["FastAPI backend"]
        Orch[Agent orchestrator]
        Tools[Guarded tools]
        Sched[Scheduling service]
        Rest[Admin REST API]
    end
    STT -- text --> Orch
    Orch -- reply --> TTS
    Orch <-- function calling --> Gemini[Gemini API]
    Orch --> Tools --> Sched
    Admin -- bearer token --> Rest --> Sched
    Sched --> DB[(SQLite)]
```

How one turn works:

1. The browser transcribes speech and sends the text to `POST /api/conversations/{id}/messages`.
2. The orchestrator calls Gemini with the system prompt, the conversation history and the tool declarations.
3. If Gemini asks for a tool, the backend runs it, returns the result to Gemini, and repeats (at most 6 rounds per turn).
4. The final text goes back to the browser, which speaks it sentence by sentence.
5. LLM calls, tool calls and browser speech timings are written to the `agent_events` table.

### Agent tools

| Tool | Purpose |
|---|---|
| `get_doctors` | Active doctors, specializations and schedules |
| `get_clinic_information` | Name, address, hours and services |
| `check_availability` | Free and taken slots for a doctor and date, with the next available days if none are free |
| `book_appointment` | Creates a booking and returns an ID such as `CV-1001` |
| `get_appointment` | Looks up the patient's own booking |
| `cancel_appointment` | Cancels a booking and frees the slot |
| `reschedule_appointment` | Moves a booking, keeping the same doctor |
| `end_conversation` | Signals that the conversation is over |

### Booking safety

These rules are enforced in code:

- **Availability check first.** Booking and rescheduling are rejected unless `check_availability` ran for that doctor and date in the same conversation.
- **Explicit confirmation.** Booking, cancelling and rescheduling are rejected unless the patient's latest message clearly says yes. A message containing "no", "wait" or "change" does not count.
- **No double bookings.** A partial unique index on doctor, date and time covers active bookings only, so a cancelled slot can be booked again.
- **Identity check.** Lookup, cancel and reschedule need both the appointment ID and the patient's name. A wrong name and a wrong ID get the same answer, so callers can't find out which IDs exist.
- **Confirmations match the database.** Appointment IDs and the on-screen booking card come from the tool result. If the model fails right after a booking is saved, the backend confirms the booking itself.

## Project structure

```
.
├── backend/
│   ├── app/
│   │   ├── main.py             FastAPI app, CORS and startup
│   │   ├── config.py           Settings from .env, clinic timezone
│   │   ├── auth.py             Admin password, signed tokens, login throttling
│   │   ├── database.py         SQLAlchemy engine and sessions
│   │   ├── models.py           Database tables
│   │   ├── seed.py             Table creation and demo data
│   │   ├── agent/              Prompt, Gemini client, tools, conversation loop
│   │   ├── routers/            REST endpoints
│   │   └── services/           Scheduling rules
│   ├── scripts/                Live end-to-end conversation scenarios
│   ├── tests/                  pytest suite
│   ├── .env.example
│   ├── requirements.txt        Runtime dependencies
│   └── requirements-dev.txt    Runtime + test and lint dependencies
├── frontend/
│   └── src/
│       ├── pages/              Landing, receptionist and admin pages
│       ├── components/         Shared UI
│       ├── hooks/              Voice agent state and admin data loading
│       ├── speech/             Speech-to-text and text-to-speech wrappers
│       └── api.js              HTTP client
└── docs/screenshots/
```

## Getting started

### Prerequisites

- Python 3.11 or newer (developed and tested on 3.15)
- Node.js 20.19+ or 22.12+ (tested on 26)
- A free [Gemini API key](https://aistudio.google.com/apikey)
- Chrome or Edge for voice input; other browsers can use the text box

### 1. Backend

From the repository root, on Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS or Linux:

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `GEMINI_API_KEY`, `ADMIN_PASSWORD` and `SECRET_KEY` (see [Configuration](#configuration)). Then start the server:

```powershell
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python` here and below.

### 2. Frontend

In a second terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

### 3. Open the app

| Page | URL |
|---|---|
| Landing page | http://localhost:5173 |
| Receptionist | http://localhost:5173/receptionist |
| Admin dashboard | http://localhost:5173/admin (log in with `ADMIN_PASSWORD`) |
| Interactive API docs | http://localhost:8000/docs |

### Production build

`npm run build` writes static files to `frontend/dist`, and `npm run preview` serves them locally. The frontend calls `/api` on its own origin, so a deployment needs a web server that serves `dist`, falls back to `index.html` for unknown paths, and forwards `/api` to the backend. Microphone access also requires HTTPS outside localhost. No deployment configuration is included.

## Configuration

Settings are read from `backend/.env`. Restart the backend after changing them.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `GEMINI_API_KEY` | Yes | – | Without it, the receptionist can only reply that the system is unavailable |
| `GEMINI_MODEL` | No | `gemini-3.1-flash-lite` | Main model; it must support function calling |
| `GEMINI_FALLBACK_MODELS` | No | none (two are set in `.env.example`) | Comma-separated models to try next |
| `ADMIN_PASSWORD` | For the dashboard | – | Admin login is disabled while empty |
| `SECRET_KEY` | Recommended | random on each start | Signs admin tokens. If empty, admins are logged out on restart |
| `DATABASE_URL` | No | `sqlite:///./clinicvoice.db` | Relative SQLite paths start from `backend/` |
| `FRONTEND_ORIGIN` | No | `http://localhost:5173` | Origin allowed by CORS |
| `CLINIC_TIMEZONE` | No | `Asia/Kolkata` | IANA timezone name |

Generate a `SECRET_KEY` with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

## Database

There is nothing to set up. On first start the backend creates `backend/clinicvoice.db` and adds three fictional doctors. All of them take a lunch break from 1:00 PM to 2:00 PM.

| ID | Doctor | Specialization | Days | Hours | Slot |
|---|---|---|---|---|---|
| 1 | Dr. Ananya Sharma | General Physician | Mon–Sat | 9:00–17:00 | 30 min |
| 2 | Dr. Rahul Mehta | Dentist | Mon–Fri | 10:00–18:00 | 30 min |
| 3 | Dr. Priya Verma | Dermatologist | Tue, Thu, Sat | 11:00–16:00 | 20 min |

Tables: `doctors`, `patients`, `appointments`, `conversations` and `agent_events`. Appointments can be booked up to 60 days ahead.

To reset the data, stop the backend and delete `clinicvoice.db` along with any `clinicvoice.db-wal` and `clinicvoice.db-shm` files. To change the demo doctors or clinic details, edit `backend/app/seed.py`; doctors are only added when the table is empty.

## Example usage

An illustrative conversation; the model's wording varies:

> **Patient:** I'd like to see a dentist on Monday morning.
> **Receptionist:** Dr. Rahul Mehta has 10:00, 10:30 and 11:00 AM free on Monday. Which would you like?
> **Patient:** 10:30, please. My name is Alex Johnson, no phone number.
> **Receptionist:** That's Dr. Rahul Mehta on Monday at 10:30 AM for Alex Johnson. Shall I book it?
> **Patient:** Yes, please.
> **Receptionist:** You're booked. Your appointment ID is CV-1001.

The availability endpoint is public, so you can try it directly (use a date from today onwards):

```bash
curl "http://localhost:8000/api/availability?doctor_id=1&date=YYYY-MM-DD"
```

## Screenshots

All data shown is fictional.

| Admin overview | Conversation detail |
|---|---|
| ![Admin overview](docs/screenshots/admin-overview.png) | ![Conversation transcript, summary and agent timeline](docs/screenshots/conversation-detail.png) |
| **Appointments** | **Performance** |
| ![Appointments table](docs/screenshots/appointments.png) | ![Latency by pipeline stage](docs/screenshots/performance.png) |

## API

Endpoints marked *admin* need an `Authorization: Bearer <token>` header with a token from `POST /api/admin/login`. Full request and response schemas are at `/docs` while the backend is running.

| Method and path | Access | Notes |
|---|---|---|
| `GET /api/health` | Public | Status and whether an LLM key is configured |
| `POST /api/admin/login` | Public | Returns a token valid for 12 hours |
| `GET /api/doctors`, `GET /api/doctors/{id}` | Public | `?include_inactive=true` lists all doctors |
| `PATCH /api/doctors/{id}` | *admin* | Activate or deactivate a doctor |
| `GET /api/availability` | Public | Parameters: `doctor_id`, `date` |
| `GET /api/appointments` | *admin* | Filters: `status`, `doctor_id`, `date`, `search` |
| `POST /api/appointments` | *admin* | Create a booking |
| `GET /api/appointments/{id}` | *admin* | |
| `POST /api/appointments/{id}/cancel` | *admin* | |
| `POST /api/appointments/{id}/reschedule` | *admin* | |
| `POST /api/conversations` | Public | Starts a conversation and returns its `session_id` |
| `POST /api/conversations/{id}/messages` | Session | One patient turn |
| `POST /api/agent/chat` | Session | Same as above, with `conversation_id` in the body |
| `POST /api/conversations/{id}/events` | Session | Browser timing events |
| `POST /api/conversations/{id}/end` | Session | Ends the conversation and creates the summary |
| `DELETE /api/conversations/{id}` | Session or *admin* | Patients pass `?session_id=…` |
| `GET /api/conversations`, `GET /api/conversations/{id}` | *admin* | |
| `GET /api/metrics/overview`, `GET /api/metrics/latency` | *admin* | |
| `POST /api/agent/tool` | *admin* | Debugging: runs a tool directly, without the confirmation and availability guards |

*Session* endpoints need the `session_id` returned when the conversation started.

## Testing

Run these from `backend/`:

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

The tests use a temporary database and a scripted fake LLM, so they need no API key or network access. They cover scheduling rules, 20 threads competing for one slot, the agent's guards, LLM failures, admin authentication, privacy checks and input validation. The frontend has no automated tests; `npm run build` checks that it compiles.

### Live scenarios

`scripts/run_scenarios.py` holds 20 scripted conversations with the real Gemini API and checks most results against the database. With the backend running:

```powershell
.venv\Scripts\python scripts\run_scenarios.py --delay 4
```

- It creates bookings and conversations **in the database the backend is using**, so point `DATABASE_URL` at a throwaway file first.
- It uses your Gemini quota. Increase `--delay` if you hit rate limits, or run a few with `--only 1,5,12`.
- Model replies vary between runs, so an occasional failure needs reading rather than assuming a bug. The full report is written to `scripts/scenario_report.json`.

## Security and privacy

- Secrets stay in `backend/.env`, which Git ignores, and are never sent to the browser.
- ClinicVoice does not record or receive audio, but the browser's speech service may process it remotely. Chrome, for example, uses a Google service.
- Text transcripts are stored in the database, and conversation text is sent to the Gemini API.
- The assistant is instructed to ask only for a name, an optional phone number, and appointment details. Patients can delete their conversation after it ends; this does not delete the appointment itself.
- Five wrong admin passwords from one address within a minute block further attempts until the minute passes.

This is a demo, not a system for real patient data. See the limitations below.

## Troubleshooting

| Problem | What to check |
|---|---|
| "Cannot reach the ClinicVoice server" or a 500 error on every request | The backend isn't running on port 8000 |
| Every reply is "I'm having trouble with our system" | Open the conversation in the admin dashboard: its agent timeline shows the exact error. Usual causes are a missing or invalid `GEMINI_API_KEY`, a rate limit, or a retired model name |
| "ADMIN_PASSWORD is not set" | Set it in `backend/.env` and restart the backend |
| "Too many failed attempts" | Wait one minute |
| Logged out after every backend restart | Set `SECRET_KEY` |
| The microphone doesn't work | Use Chrome or Edge, allow microphone access, and open the site on `localhost` or over HTTPS |
| Port 8000 or 5173 is in use | Stop the other process. The backend port is also set in `frontend/vite.config.js` |

## Known limitations

- Admin access is a single shared password, with no user accounts or roles. Login throttling is kept in memory, per process, and by network address, so clients behind one proxy share a limit.
- Patient endpoints have no rate limiting, so a public deployment could have its Gemini quota used up.
- The confirmation check looks for an English "yes" in the patient's latest message. It does not verify that the details read back match the details booked.
- The assistant can't be interrupted by voice while it is speaking; tap the microphone to skip ahead.
- Speech recognition and the assistant's prompts are set up for English (`en-IN`).
- Replies are not streamed.
- There are no database migrations. Schema changes need a new database.

## Future improvements

- Interrupting the assistant by voice, and streaming replies
- Hindi and Hinglish support
- Other speech providers, such as Whisper or Sarvam
- Phone calls through a telephony provider, and appointment reminders
- User accounts for staff, and rate limiting on patient endpoints
- Frontend tests and continuous integration

## Contributing

1. Fork the repository and create a branch for your change.
2. Keep the change focused, and add a test for any behavior you change.
3. Run the tests, the linter and `npm run build`.
4. Open a pull request that explains what changed and why.

Never commit `.env` files, databases or real patient data.

## License

No license has been chosen yet, so all rights are reserved by default. Contact the repository owner before reusing this code.
