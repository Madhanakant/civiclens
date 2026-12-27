# CivicLens

Citizens report public infrastructure problems. Authorities verify, prioritise, assign and resolve them.

## What works, and what is not verified

| Area | State |
|---|---|
| Accounts, roles, reporting, photos, workflow, notifications, feedback | Works; covered by API and browser tests |
| Text classification | **Demo mode**: keyword rules, not a model |
| Photo classification | **Demo mode does not analyse photos.** CLIP and LLM-vision adapters are written but have not been run against a real model |
| LLM text classification | Adapter tested with mocked HTTP only |
| Server voice transcription (Whisper) | Written, never run. Off by default |
| Browser dictation | Uses the browser's speech API; not covered by tests |
| Semantic similarity (embeddings) | Written, never run. Default is word/trigram matching, which compares wording, not meaning |
| Image similarity | Perceptual hash and colour histogram; a weak signal, not object recognition |
| Map tiles | Not seen during development (network blocked); markers and clustering were |
| Docker | Configuration written; images have not been built or run |
| S3 storage | Written, never run |

## Architecture

```
React (Vite, TS, Tailwind, Leaflet, Recharts)
        |  /api
FastAPI  api/        HTTP, validation, permissions
         services/   workflow, duplicate review, audit
         ai/         providers (swappable), analysis, priority, duplicates
         storage.py  image validation, local or S3
        |
PostgreSQL (SQLAlchemy, Alembic)
```

Tables: `users`, `departments`, `reports`, `issue_clusters`, `ai_analyses`, `assignments`, `status_history`,
`notifications`, `feedback`, plus `duplicate_suggestions` and `audit_logs`. The schema is in
`backend/app/models.py`; the migration is in `backend/alembic/versions/`.

## Run with Docker

```bash
cp .env.example .env              # set JWT_SECRET and POSTGRES_PASSWORD
docker compose up --build -d
docker compose exec backend python -m app.cli seed-demo                        # optional demo data
docker compose exec backend python -m app.cli create-admin you@example.com "Your Name"
```

Open http://localhost:8080. API docs are at http://localhost:8080/api/docs.

## Run locally

Needs Python 3.11+ (developed on 3.13), Node 22.12+ and PostgreSQL 16.

```bash
# database (once), in psql as a superuser
#   create user civiclens password 'civiclens' createdb;
#   create database civiclens owner civiclens;
#   create database civiclens_test owner civiclens;

cp .env.example .env              # set JWT_SECRET
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.cli seed-demo       # optional
uvicorn app.main:app --reload

# second terminal
cd frontend
npm ci
npm run dev                       # http://localhost:5173
```

API docs: http://localhost:8000/api/docs.

### Demo accounts (only after `seed-demo`)

Password `DemoPass123` for `admin@`, `officer@`, `citizen@` and `neighbour@demo.civiclens.app`.
These passwords are public. Never seed a real deployment (`APP_ENV=production` refuses).

## Deploy on Vercel

Uses Vercel Services (beta). `vercel.json` builds the frontend and API, runs the migrations and creates the first admin.

1. Push this folder to a GitHub repository and import it in Vercel.
2. In the project's **Storage** tab, add a PostgreSQL database (for example Neon). It must provide `DATABASE_URL`.
3. Add environment variables: `JWT_SECRET` (32+ random characters), `STORAGE_BACKEND=database`,
   `APP_ENV=production`, `ADMIN_EMAIL` and `ADMIN_PASSWORD`.
4. Redeploy. Sign in as the admin, then remove `ADMIN_PASSWORD` from the variables.

Uploads are limited to 4.5 MB per request, so the browser shrinks photos first. Rate limits are per instance.
Never run `seed-demo` against a public site. Preview deployments share the database unless you give them their own.

## Environment variables

All are listed with defaults in `.env.example`. The important ones:

| Variable | Purpose |
|---|---|
| `JWT_SECRET` | Signs login tokens. Required, 32+ characters |
| `DATABASE_URL` | PostgreSQL connection (Compose sets its own) |
| `POSTGRES_PASSWORD` | Database password for Compose |
| `APP_ENV` | `production` blocks demo seeding |
| `CORS_ORIGINS` | Browser origins allowed to call the API directly |
| `IMAGE_PROVIDER`, `TEXT_PROVIDER`, `TRANSCRIPTION_PROVIDER`, `SIMILARITY_PROVIDER` | Choose AI adapters |
| `LLM_API_KEY`, `LLM_MODEL` | Anthropic API, for `llm` providers |
| `CONFIDENCE_THRESHOLD` | Below this a result is flagged uncertain |
| `DUPLICATE_RADIUS_M`, `DUPLICATE_THRESHOLD` | Duplicate detection |
| `STORAGE_BACKEND`, `UPLOAD_DIR`, `S3_BUCKET` | Where photos go |

## Turning on real AI

- **Hosted LLM:** set `IMAGE_PROVIDER=llm`, `TEXT_PROVIDER=llm`, `LLM_API_KEY`. Report text and photos are then sent
  to that provider, so tell your users.
- **Local models:** `pip install -r requirements-ai.txt` (Docker: `INSTALL_AI=1`), install ffmpeg for audio, then set
  the providers to `huggingface`. Models download on first use.
- **Another model:** add a class with the same method to `app/ai/providers.py` and select it in the factory.

A failing provider never blocks a report: the citizen sees a warning and can pick the category.
Test any real model with the evaluation below before trusting it.

## Priority and severity

Priority (0-100) = severity 55 + issue hazard 15 + age 12 + distinct reporters 10 (log scale, capped) + confidence 8.
Critical is 75+, high 55+, medium 35+. Severity 80+ is never ranked below high. Severity is a category base value
plus keyword modifiers. Every part is shown on the report page. These weights are starting guesses; agree them
with the departments that will use them. Run `python -m app.cli reprioritize` daily so that age is reflected.

## Tests and evaluation

```bash
cd backend && pytest                       # needs the civiclens_test database; it is wiped
python -m eval.run_eval text               # accuracy, precision, recall, threshold sweep
IMAGE_PROVIDER=llm python -m eval.run_eval image path/to/labelled_images
cd ../frontend && npm test && npm run build
```

Browser test (from the project root, with the app running on freshly seeded data and `RATE_LIMIT_ENABLED=false`):

```bash
pip install playwright && playwright install chromium
python e2e/run_e2e.py
```

The 20 bundled text cases score 0.60 accuracy with the keyword rules: what they answer is right, but they miss
paraphrases. The set is tiny and written alongside the rules, so it is a smoke test, not a measure of real accuracy.
Replace it with labelled reports from your area.

## Security notes and limits

- Passwords use bcrypt. Tokens expire and are revoked on logout, password change and role change.
- The token is kept in `localStorage`; any script injection could read it. For higher assurance, move to
  httpOnly cookies with CSRF protection and add a Content Security Policy.
- Photos are re-encoded, which removes EXIF and GPS data. Faces and number plates are **not** blurred.
- The public map omits names, text and photos and rounds coordinates to about 11 m.
- Rate limits are in memory, per process. Use Redis if you run several.
- Not included: email verification, password reset, push or email notifications, account deletion, data retention.

## Production checklist

1. Serve behind HTTPS (a TLS proxy in front of port 8080). Browsers require it for location and microphone.
   If you add a proxy, configure nginx to take the client address from it, or all users share one rate limit.
2. Set `APP_ENV=production` and strong secrets, and do not seed demo data.
3. Back up the `dbdata` and `uploads` volumes.
4. Use a tile provider that permits your traffic; the public OpenStreetMap tile server has a usage policy.
5. Add the features listed as not included that your privacy and legal requirements call for.

## API

Interactive docs are at `/api/docs`; a static copy is in `docs/openapi.json`. Send `Authorization: Bearer <token>`.
Errors look like `{"error": {"code": "...", "message": "..."}}`.

| Endpoint | Who |
|---|---|
| `POST /api/auth/register`, `/login` | anyone |
| `GET/PATCH /api/auth/me`, `POST /api/auth/password`, `/logout` | signed in |
| `GET /api/public/stats`, `/map`, `/config` | anyone |
| `POST /api/reports` (multipart), `GET /api/reports`, `/api/reports/{id}` | signed in (citizens see their own) |
| `PATCH /api/reports/{id}/category`, `POST .../feedback` | owner or staff (feedback: owner) |
| `POST /api/reports/{id}/status`, `/assign`, `/proof` | officer of that department, or admin |
| `GET /api/duplicates`, `POST /api/duplicates/{id}/review` | staff |
| `POST /api/ai/preview`, `/transcribe` | signed in |
| `GET /api/analytics`, `/departments`, `/officers` | staff |
| `/api/admin/...` | admin |

Officers can view all reports, and change those that are unassigned or in their own department.
