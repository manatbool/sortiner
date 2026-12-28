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

### Roll call

Supervisor and foreman only. All three need an active shift. Statuses: `PENDING`, `PRESENT`, `ABSENT`.

`GET /api/roll-call` returns every active laser, packing, forklift and crane person:

```json
[
  {
    "id": "7f3c1a9e-0000-4000-8000-000000000001",
    "displayName": "Elena Morales",
    "role": "PACKER",
    "areaIds": ["7f3c1a9e-0000-4000-8000-0000000000a1"],
    "status": "PRESENT",
    "markedAt": "2026-12-15T07:04:12-05:00",
    "markedBy": "Tomas Herrera"
  },
  {
    "id": "7f3c1a9e-0000-4000-8000-000000000002",
    "displayName": "Jorge Paredes",
    "role": "FORKLIFT_OPERATOR",
    "areaIds": [],
    "status": "PENDING",
    "markedAt": null,
    "markedBy": null
  }
]
```

`PUT /api/roll-call/{staffId}` marks one person and returns that person, in the shape above.

```json
{ "status": "ABSENT", "reason": "Left early" }
```

`reason` (1 to 200 characters) is required to change an existing mark. Sending the same status again changes nothing.

`POST /api/roll-call/mark-present` marks the listed pending people present and returns the full list. People already marked are skipped.

```json
{ "staffIds": ["7f3c1a9e-0000-4000-8000-000000000001", "7f3c1a9e-0000-4000-8000-000000000002"] }
```

| Status | Body | When |
|---|---|---|
| 401 | `{"detail": "Not authenticated"}` | missing or invalid token |
| 403 | `{"detail": "Forbidden"}` | not a supervisor or foreman |
| 404 | `{"detail": "Not found"}` | a person is unknown or not on the roll call; nobody is marked |
| 409 | `{"detail": "No active shift"}` | the plant is closed |
| 409 | `{"detail": "Already marked"}` | someone else marked first; reload the list. In a bulk call, the other people are still marked |
| 422 | `{"detail": "Invalid request"}` | bad input, or a change without a reason |

A night shift belongs to the date it ends: Tuesday 23:00 to Wednesday 07:00 is Wednesday's roll call. Every change is also written to the `events` collection.

### Orders, skids and lasers

| Endpoint | Access | Notes |
|---|---|---|
| `POST /api/orders` | supervisor, foreman | 201 |
| `GET /api/orders`, `GET /api/orders/{id}` | laser operator, supervisor, foreman | |
| `POST /api/orders/{id}/start` | laser operator, supervisor, foreman | `WAITING` to `CUTTING`; `LASER` orders only |
| `POST /api/orders/{id}/finish` | laser operator, supervisor, foreman | `CUTTING` to `CUT_DONE`; frees the laser |
| `POST /api/orders/{id}/skids` | laser operator, supervisor, foreman | 201; order must be `CUTTING` or `CUT_DONE` |
| `GET /api/orders/{id}/skids`, `GET /api/skids/{id}` | laser operator, supervisor, foreman | |
| `GET /api/lasers/status` | laser operator, supervisor, foreman | |

`POST /api/orders` (`line`: `LASER`, `PRESS`; `priority`: `LOW`, `NORMAL`, `HIGH`; `thickness` in mm):

```json
{ "orderNo": "SO-2001", "customer": "Example Fabrication", "material": "Mild steel",
  "thickness": 3.0, "line": "LASER", "priority": "NORMAL" }
```

Response (also returned by get, start and finish; the list is an array of these):

```json
{ "id": "7f3c1a9e-0000-4000-8000-000000000010", "orderNo": "SO-2001",
  "customer": "Example Fabrication", "material": "Mild steel", "thickness": 3.0,
  "line": "LASER", "priority": "NORMAL", "status": "WAITING",
  "packingMode": null, "laserId": null }
```

`POST /api/orders/{id}/start` (`laserId` from `GET /api/areas?type=LASER`; `packingMode`: `IN_LINE`, `TABLE`):

```json
{ "laserId": "7f3c1a9e-0000-4000-8000-0000000000a1", "packingMode": "TABLE" }
```

`POST /api/orders/{id}/finish` takes no body.

`POST /api/orders/{id}/skids`:

```json
{ "label": "SO-2001-A", "piecesPerPackage": 50, "container": "SKID",
  "paper": ["TOP", "BOTTOM"], "cornerProtectors": true, "stretchFilm": true,
  "weightClass": "MEDIUM", "handling": "NORMAL", "skeleton": "LIGHT", "needsCrane": false }
```

- `container`: `SMALL_BOX`, `MEDIUM_BOX`, `LARGE_BOX`, `SKID`, `CROSSBLOCKS_ONLY`
- `paper`: any of `TOP`, `BOTTOM`, `FINAL_WRAP`, each once; `[]` means no paper
- `weightClass`: `LIGHT`, `MEDIUM`, `HEAVY`; `handling`: `EASY`, `NORMAL`, `HARD`; `skeleton`: `NONE`, `LIGHT`, `HEAVY`
- `needsCrane` (optional, default `false`) is allowed only when the order is `TABLE`

Response (also returned by `GET /api/skids/{id}`; `GET /api/orders/{id}/skids` returns an array of these):

```json
{ "id": "7f3c1a9e-0000-4000-8000-000000000020",
  "orderId": "7f3c1a9e-0000-4000-8000-000000000010", "label": "SO-2001-A",
  "piecesPerPackage": 50, "container": "SKID", "paper": ["TOP", "BOTTOM"],
  "cornerProtectors": true, "stretchFilm": true, "weightClass": "MEDIUM",
  "handling": "NORMAL", "skeleton": "LIGHT", "needsCrane": false,
  "status": "CAPTURED", "packingMode": "TABLE" }
```

`GET /api/lasers/status` (one entry per active laser):

```json
[
  { "laserId": "7f3c1a9e-0000-4000-8000-0000000000a1", "code": "L1", "name": "Laser 1",
    "order": { "id": "7f3c1a9e-0000-4000-8000-000000000010", "orderNo": "SO-2001",
               "priority": "NORMAL", "packingMode": "TABLE" },
    "operator": "Nadia Kowalski" },
  { "laserId": "7f3c1a9e-0000-4000-8000-0000000000a2", "code": "L2", "name": "Laser 2",
    "order": null, "operator": null }
]
```

Errors: 401, 403, 404 `Not found`, 422 `Invalid request`, and 409 with `Order number already exists`, `Label already exists`, `Not a laser order`, `Order already started`, `Laser busy`, `Order is not cutting` or `Order not started`.

Creating, starting, finishing and adding skids also work outside a shift; the event then has `shiftDate` and `shiftId` null and `outsideShift` true.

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
