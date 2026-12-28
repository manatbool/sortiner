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
cp .env.example .env      # then fill in real values
uvicorn app.main:app --reload --port 8001
```

Endpoints: `GET /api/health`, `GET /api/shifts/current`.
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
