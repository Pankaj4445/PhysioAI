# PhysioAI

PhysioAI connects physiotherapists and their patients for appointment booking, prescribed exercise plans, recovery tracking, and clinician-supervised AI assistance.

## Run locally

Install Docker and Docker Compose v2. From the repository root, run:

```sh
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m scripts.ingest_knowledge
```

Open [PhysioAI](http://localhost:3000) or [the API schema](http://localhost:3000/api/openapi.json). The Compose stack uses Nginx, FastAPI, an ARQ worker, PostgreSQL 16 with pgvector, and Redis. Alembic runs before the API and worker start. PostgreSQL, Redis, and generated video files use named volumes.

The database migration adds twelve shared exercises to the clinician’s library, including for existing accounts. Register a doctor and a patient, or create two synthetic accounts:

```sh
docker compose exec backend python -m scripts.seed_demo_users
```

The seed command prints the password for newly created accounts. Existing accounts keep their passwords. Supply the same `--password` if you need repeatable credentials for a disposable environment.

1. Sign in as a doctor. Enter a specialization, registration number, clinic, and weekly availability in **Profile**. Availability, blocked dates, and appointment times use UTC.
2. Sign in as a patient and request an available appointment. The doctor confirms it to establish the care relationship. Pending visits appear in the appointments list. Tele-rehab is an appointment type and uses the clinic’s own meeting arrangements.
3. Open the patient from the doctor’s directory. Select or add exercises, review an AI suggestion if desired, and approve the plan. Assigning a new plan archives the prior active plan for that doctor and patient. Historical plans remain readable.
4. Request a video from a prescribed exercise. The worker picks up queued requests within approximately 15 seconds. The default provider serves a local MP4 demonstration with playback metadata. No external credentials are required.
5. As the patient, open the plan, log exercises and symptoms, and try the Physio chatbot. The doctor can review progress and high pain reports. Use synthetic information in shared development environments.
6. As a doctor, open **Clinical knowledge** at `/doctor/knowledge-entry`. Save a de-identified condition, protocol, case, or rule. The entry and its index update together, and the page shows when indexing has completed. Editing replaces its indexed text. Archiving removes its chunks from retrieval.

To stop the services while retaining data, use `docker compose down`.

## Architecture

- FastAPI routers validate input and delegate appointment booking, authentication, treatment plans, and clinical knowledge operations to services. Async SQLAlchemy uses a pooled PostgreSQL connection. API responses carry request IDs, and request failures use problem JSON.
- Argon2 protects passwords. Short-lived JWTs are held in memory by the browser. A same-site, HTTP-only cookie carries the rotating refresh token. PostgreSQL stores refresh digests, and Redis supports rate limiting and revocation.
- Appointment updates lock the doctor and appointment rows in a consistent order. PostgreSQL exclusion constraints reject overlapping active bookings for either participant. Appointment confirmation grants access to the patient record, and the clinical API scopes reads and writes to the established care relationship.
- Hybrid retrieval combines vector cosine search, PostgreSQL full-text and trigram candidates, and reciprocal rank fusion. External LLM mode reranks the top candidates using the selected model. Mock mode uses a deterministic token-overlap reranker. Search supports category, region, and severity filters. Doctor-authored chunks are scoped to their author and the author’s assigned patients.
- ARQ handles video and optional appointment email delivery. PostgreSQL tracks video status and provides a durable queue for SMTP notifications. The video worker reconciles unqueued jobs and marks stalled jobs as failed. Appointment emails omit clinical details.
- The React application uses Vite, TypeScript, Tailwind CSS, Radix Dialog, TanStack Query, Zustand, React Router, Recharts, and Lucide icons.

## Knowledge ingestion

The default command indexes the cited JSON summaries under `backend/data/seed_knowledge`. They cover assessment, rehabilitation progression, professional standards, red flags, and exercise references. The HCPC source is a UK example. Review sources for the jurisdiction, clinical population, and intended use.

```sh
docker compose exec backend python -m scripts.ingest_knowledge \
  --category course_material --region lumbar \
  https://www.nice.org.uk/guidance/ng59/chapter/Recommendations
docker compose cp ./guide.pdf backend:/tmp/guide.pdf
docker compose exec backend python -m scripts.ingest_knowledge --category exercise /tmp/guide.pdf
```

The operator-only command accepts HTTP(S) HTML and PDFs, local PDFs, Markdown, text, and JSON arrays. JSON rows require `title` and `body` and can specify `category`, `source`, `region`, and `severity`. Use `--print-json` to review extracted text before indexing. Re-running ingestion with the same content and embedding provider skips existing chunks. Only index materials you are authorized to use. Changing the embedding provider requires re-indexing curated sources and resaving doctor-contributed entries before they can appear in the new index.

## Provider configuration

| Variable | Options and behavior |
| --- | --- |
| `AI_PROVIDER` | `mock`, `openai`, `gemini`, `anthropic`, or `ollama`. Set `AI_MODEL` to a compatible streaming chat model. Hosted providers use `AI_API_KEY`. Set `OLLAMA_URL` to the internal Ollama endpoint. Ollama requests omit the hosted-provider key. |
| `EMBEDDING_PROVIDER` | `mock` uses deterministic local feature hashing. `openai` uses 384-dimensional embeddings and requires `EMBEDDING_API_KEY`. |
| `REPLICATE_API_KEY` and `REPLICATE_MODEL_VERSION` | Together they enable a Replicate model version that accepts a text `prompt` and returns an MP4 URL or a list of URLs. Omit both to use the bundled demonstration. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM` | Optional SMTP over TLS. Set `SMTP_USERNAME` and `SMTP_PASSWORD` when authentication is required. The worker retries failed notifications with backoff. Delivery is at least once. |

Local Ollama generates the final response in one model call. Hybrid retrieval still supplies citations and reranks locally by token overlap. Set `OLLAMA_NUM_THREAD` to limit generation threads (default 4) or `OLLAMA_TIMEOUT_SECONDS` to adjust the local request budget (default 120 seconds).

Mock chat and plan drafts exercise the full workflow with fixed guidance and retrieved citations. Hosted models can receive clinical context and de-identified knowledge entries. Use real patient data only with approved infrastructure and provider agreements. Doctors review and approve all treatment plans. Keyword-based red-flag matching covers common urgent phrases and requires clinical validation before use in care.

## Development and verification

Run the API and worker against disposable PostgreSQL with pgvector and Redis. The default backend connection strings target local ports 5432 and 6379. Use `COOKIE_SECURE=false` for local development over HTTP.

```sh
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run python -m scripts.ingest_knowledge
COOKIE_SECURE=false MEDIA_DIR=/tmp/physio-media uv run uvicorn app.main:app --port 8002
```

In separate terminals:

```sh
cd backend
MEDIA_DIR=/tmp/physio-media uv run arq app.core.worker.WorkerSettings
```

```sh
cd frontend
npm ci
npm run dev -- --port 3000
```

The interactive OpenAPI page is at `/api/docs` when serving the API directly. The application exposes JSON OpenAPI at `/api/openapi.json`.

```sh
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest -q
PHYSIO_TEST_URL=http://127.0.0.1:8002 PHYSIO_TEST_WORKER=1 uv run pytest -q
```

The live test creates synthetic users and exercises using the running API. It checks competing bookings, cross-doctor and cross-patient access, plan and progress records, knowledge edits and archival, clinical citations, chat history, symptom escalation, video authorization and byte ranges, and refresh rotation. Run against a disposable database with mock providers. Omit `PHYSIO_TEST_WORKER` to run the workflow without waiting for video generation.

```sh
cd frontend
npm run lint
npm run format:check
npm run build
```

## Deployment

Set `ENVIRONMENT=production`, configure HTTPS and secure cookies, set a unique random `JWT_SECRET` and strong database credentials, and restrict `CORS_ORIGINS` to the service origins. Configure `DOCTOR_REGISTRATION_CODE` to allow invited doctor signup. The service blocks doctor self-registration in production when this code is unset. The Compose front end publishes only on loopback by default. Put an HTTPS ingress in front of it, preserve streaming responses, and rate-limit by client IP at the ingress. FastAPI trusts forwarded headers only for configured proxy addresses.

Review clinical content, retention and consent obligations, license verification, access auditing, backups, incident response, and monitored operations before using the system with real patients. Compose provides a single-host baseline. Multiple API or worker hosts need private Redis and PostgreSQL connectivity and shared protected media storage. Validate the external provider models and SMTP integration with the deployment’s credentials and synthetic data before enabling them for users.
