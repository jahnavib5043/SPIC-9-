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

## Real-Time Cross-Device Sync (Web + Mobile)
- **Single Source of Truth**: Both the web app and the Flutter mobile app use the same FastAPI REST API, the same JWT auth, and the same server database.
- **Delta Sync & Offline Queue**:
  - `GET /api/sync/changes?cursor=<n>` returns paginated initial snapshots (without cursor) or delta updates (`updated_at`, `deleted_at` soft deletes, `client_uuid`).
  - `POST /api/sync/push` replays offline mutations with `Idempotency-Key` / `client_uuid` deduplication and last-write-wins conflict reporting.
- **Live WebSocket Events**: `/ws/events?token=<jwt>` pushes `{entity, id, action, updated_at}` strictly to the authenticated user's connected devices. Web and mobile fall back to 30-second polling if the socket is unavailable.

### Running Backend for a Real Phone (LAN / Wi-Fi / Hotspot)
1. Start Uvicorn bound to all interfaces with **one worker** (required for in-memory WebSocket pub/sub when Redis is not configured):
   ```bash
   uvicorn main:app --app-dir PayPilot/backend --host 0.0.0.0 --port 8000 --workers 1
   ```
2. Find your PC's LAN IP (`ipconfig` on Windows, e.g., `10.100.175.57`), and ensure Windows Firewall allows incoming TCP on port `8000`.
3. In the Flutter app (debug/dev builds), enter `http://<YOUR_PC_LAN_IP>:8000` in the **Server address** field on the login screen (or pass `--dart-define=API_BASE_URL=http://<YOUR_PC_LAN_IP>:8000`). For Android emulator, use `http://10.0.2.2:8000`.
4. Alternatively, over USB with USB Debugging enabled:
   ```bash
   adb reverse tcp:8000 tcp:8000
   ```
   and use `http://127.0.0.1:8000` (mobile) or `http://localhost:8000` (Chrome PWA).

### Production Deployment (Backend + Managed MySQL + HTTPS + CORS)
1. **Database**: Provision a managed MySQL 8+ instance (e.g., AWS RDS, Azure Database for MySQL, DigitalOcean Managed MySQL, or PlanetScale) and set `DATABASE_URL=mysql+pymysql://<user>:<pass>@<host>:3306/paypilot` in `.env`.
2. **Secrets & CORS**:
   - Set a strong `SECRET_KEY` (never leave empty in production).
   - Set `ALLOWED_ORIGINS=https://app.yourdomain.com` (exact web origin, comma-separated if multiple).
3. **HTTPS**: Terminate TLS at a reverse proxy (Nginx, Caddy, Cloudflare, or managed PaaS) so both REST (`https://`) and WebSockets (`wss://`) are encrypted.
4. **Workers & Redis Pub/Sub**:
   - **Single worker**: Run `uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1` (no Redis required).
   - **Multiple workers**: Install `redis` (`pip install redis`) and set `REDIS_URL=redis://localhost:6379/0` in `.env` so WebSocket events broadcast across all workers.
5. **Release Flutter Build**:
   ```bash
   cd PayPilot/frontend
   flutter build apk --release --dart-define=API_BASE_URL=https://api.yourdomain.com
   ```
   *(The dev "Server address" field is automatically hidden in release builds, and `AppConfig` enforces HTTPS.)*

### Optional: Firebase Cloud Messaging (FCM) Setup
1. Create a Firebase project and add your Android (`com.example.frontend` / your applicationId) and iOS apps; download `google-services.json` (`android/app/`) and `GoogleService-Info.plist` (`ios/Runner/`).
2. Add `firebase_core` and `firebase_messaging` to `PayPilot/frontend/pubspec.yaml`.
3. Set `FCM_SERVER_KEY` in `PayPilot/backend/.env` and register device FCM tokens per user.
4. Send silent data-only messages (`{"type": "sync"}`) on mutations to wake the app for delta sync, and show local notifications only for items needing review (`sms_queue` `PENDING`) or budget alerts.

