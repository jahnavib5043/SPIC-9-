# PayPilot — AI Personal Finance Manager for India

PayPilot is a full-stack AI-powered personal finance manager built for Indian users (`₹`, `en_IN` formatting). Normal deterministic code performs all calculations, database queries, and final decisions; AI is optional and used only to understand messy text, parse receipts, and explain results in friendly words.

## Architecture
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic v2, JWT (`python-jose`), `bcrypt`
- **Database**: MySQL via `DATABASE_URL` with automatic fallback to local SQLite (`paypilot.db`) and non-destructive startup schema migration
- **Web Frontend (PWA)**: Responsive dark-purple HTML/CSS/JS served by FastAPI (`index.html`, `login.html`, `statement.html`, `manifest.json`, `service-worker.js`, `icon.svg`)
- **Mobile App**: Flutter (Provider state management, Material 3 dark purple theme `#6C63FF` / `#00F2FE` / `#1E1E2F` / `#27293D`, Outfit font)

## Backend Setup
1. Create a `.env` file from `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` to set `DATABASE_URL` (optional; falls back to SQLite if MySQL is unreachable), `SECRET_KEY`, and optionally `ANTHROPIC_API_KEY`.
   - **How to set `ANTHROPIC_API_KEY`**: Obtain an API key from the Anthropic Console and set `ANTHROPIC_API_KEY=sk-ant-...` in `.env`. Leave it blank to run 100% on offline rule-based fallbacks.
2. Install dependencies and start the server:
   ```bash
   cd PayPilot/backend
   pip install -r requirements.txt
   uvicorn main:app --reload
   ```
3. Open `http://localhost:8000` in your browser (or install as a PWA).

## Flutter Mobile App Setup
```bash
cd PayPilot/frontend
flutter pub get
flutter run
```
- The Android emulator connects to the backend at `http://10.0.2.2:8000` (configured in `lib/services/api_service.dart`).

### Platform Note on SMS Reading
- **Android only**: Automatic bank/UPI SMS reading is supported only on Android.
- **iOS**: iOS does not allow third-party apps to read SMS; iOS users should use manual transaction entry or bank account linking.
- **Google Play Policy**: Google Play strictly restricts the `READ_SMS` permission. Check Google Play's SMS/Call Log policy and complete the required declaration before publishing.

## Running Tests
```bash
cd PayPilot/backend
pytest
```

