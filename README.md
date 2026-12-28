# Sortiner

Staff coordination web app for a steel laser-cutting and bending plant. All data is fictional.

## Structure

```
backend/
  app/            config, db, repositories/ (only layer that touches MongoDB), services/, routes/
  tests/          pytest (no database needed)
  seed.py         idempotent sample data
  server.py       re-exports app.main:app for the hosting process runner
frontend/         React: src/theme, src/lib, src/pages, src/components
prototypes/       approved visual spec (read-only)
```

## Backend

```
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # fill in real values; delete optional lines to use their defaults
uvicorn app.main:app --reload --port 8001
```

Endpoints:

| Endpoint | Access | Returns |
|---|---|---|
| `GET /api/health` | public | `{"status": "ok"}` |
| `GET /api/shifts/current` | public | current shift or next opening |
| `GET /api/roles` | public | `id`, `code`, `name`, `accessType` (`EMPLOYEE_NO_PIN` or `PIN_ONLY`) |
| `POST /api/auth/login` | public | `token`, `expiresAt`, `staff` (`id`, `displayName`, `role`) |
| `GET /api/auth/me` | signed in | `id`, `displayName`, `role` |
| `GET /api/areas?type=` | signed in | `id`, `code`, `name`, `type`, `active` |
| `GET /api/staff?role=&areaId=` | supervisor, foreman | `id`, `displayName`, `role`, `areaIds`, `active` |
| `GET /api/staff/{staffId}` | supervisor, foreman | one staff member, or 404 |
| `PUT /api/staff/{staffId}/pin` | supervisor | 204; body `{"pin": ...}`; 409 if the PIN is taken in that group |

Filters are optional. A value that does not exist in the data returns 422.

### Sign-in

- Login body is `{employeeNo, pin}` or `{terminalGroup, pin}` (`PACKING`, `FORKLIFT`, `CRANE`), as set by the role's access type.
- PINs are 4 to 6 digits, stored only as argon2 hashes.
- Send the token as `Authorization: Bearer <token>`. Resetting a PIN ends that person's sessions.
- After too many failures the employee number (or terminal group) is locked for that client address.

| Variable | Default | Purpose |
|---|---|---|
| `JWT_SECRET` | none | signs tokens; at least 32 characters, required outside development |
| `SESSION_TTL_MINUTES` | 480 | session lifetime |
| `LOGIN_MAX_FAILURES` | 5 | failures before locking |
| `LOGIN_LOCKOUT_MINUTES` | 15 | lock duration |
| `TRUSTED_PROXY_COUNT` | 0 | proxies in front of the app; the client address is then read from `X-Forwarded-For` |

In development a missing `JWT_SECRET` is replaced by a temporary one, so sessions end on restart.

### Setting PINs

The seed creates no PINs. Set the first one locally:

```
cd backend
python set_pin.py          # asks for employee number and PIN, both hidden
```

Outside development it refuses unless run with `--force`, and then asks for confirmation.


When `APP_ENV=development`, `?at=2026-12-15T23:30` simulates the clock (no offset means plant time; encode `+` as `%2B`).

## Seed and tests

```
cd backend
python seed.py            # add --force to run when APP_ENV=production
pytest
```

The plant timezone lives in the `plant_settings` collection. Change its `timezone` field to any IANA name; re-seeding keeps your value.

## Frontend

```
cd frontend
cp .env.example .env      # set REACT_APP_BACKEND_URL
yarn install
yarn start
```
