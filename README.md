# Qahwa Backend

Qahwa is a quiz API for hosts running a two-player game. Hosts create sessions from question-bank topics, open questions, reveal answers, record who won each question, adjust scores, and view the scoreboard.

## Architecture

The backend is a Django application with Django REST Framework and PostgreSQL. The `game` service functions implement session and scoring rules. Views and serializers handle HTTP requests and validation. Redis backs the cache and can serve as the Celery broker. A Celery worker sends verification email through SMTP.

```mermaid
flowchart LR
    Client[Quiz client] --> API[Django REST Framework]
    API --> Accounts[Host accounts and verification]
    API --> Bank[Question bank]
    API --> Game[Game services]
    Accounts --> DB[(PostgreSQL)]
    Bank --> DB
    Bank --> Cache[(Redis cache)]
    Game --> DB
    Accounts --> Broker[Celery broker]
    Broker --> Worker[Celery worker]
    Worker --> SMTP[SMTP]
```

| Path | Responsibility |
| --- | --- |
| `apps/accounts/` | Host accounts, registration, verification and JWT login |
| `apps/bank/` | Question, topic and category models and topic listing |
| `apps/game/` | Session lifecycle, questions, judging, score adjustments and scoreboard |
| `core/` | Shared exceptions, permissions, constants and pagination |
| `config/` | URL routing, settings, worker configuration and email template |
| `requirements/` | Shared, development and production dependency lists |

## Local setup

Install Docker with Compose, or use Python 3.13 with PostgreSQL and Redis. Compose defines PostgreSQL 16 and Redis 7.

```sh
git clone https://github.com/elm0hamady/Qahwa-backend.git
cd Qahwa-backend
```

1. Copy `.env.example` to `.env`. On PowerShell, use `Copy-Item .env.example .env`.
2. Set `DJANGO_SETTINGS_MODULE=config.settings.dev` in `.env` and fill in the settings below. For Compose, set `DB_HOST=db`, use `redis://redis:6379/1` for `REDIS_URL`, and `redis://redis:6379/0` for `CELERY_BROKER_URL`. Use local-only database and SMTP configuration.
3. Start the containers, apply migrations and run the game test suite.

```sh
docker compose config --quiet
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py test apps.game.tests
```

Local settings can be selected explicitly with `DJANGO_SETTINGS_MODULE=config.settings.dev`. Install the development requirements when using that module, as it adds Django Silk. To run directly with Python after provisioning the database and cache, use `python -m pip install -r requirements/dev.txt`, then `python manage.py migrate --settings=config.settings.dev` and `python manage.py runserver --settings=config.settings.dev`. Run a Celery worker with the same environment when testing email verification.

### Environment settings

| Setting | Purpose |
| --- | --- |
| `SECRET_KEY` | Django signing secret. Generate a separate value for each environment. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL database and connection settings |
| `REDIS_URL`, `CELERY_BROKER_URL` | Cache and worker broker connection URLs |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | SMTP credentials and sender settings for verification email |
| `DJANGO_SETTINGS_MODULE` | Explicit development or production settings selection |
| `ALLOWED_HOSTS`, `FRONTEND_URL`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Deployment host, frontend verification link and permitted origins |
| `PORT` | Gunicorn listen port for `Dockerfile.prod` |

The checked-in example covers basic database and Django settings. Supply Redis, broker and email configuration for the associated flows. Keep credentials in local environment files or the deployment platform's secret store.

## API

Swagger UI is at `/api/docs/` and the OpenAPI schema is at `/api/schema/`. Use `Authorization: Bearer <access-token>` for game endpoints. Email verification activates registered hosts before sign-in. Game views require authentication and use host ownership checks for session resources. The topic list permits anonymous requests.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/register/` | Register a host and queue verification email |
| GET | `/api/verify-email/{uid}/{token}/` | Verify email and activate the host |
| POST | `/api/token/`, `/api/token/refresh/` | Obtain and refresh JWTs |
| GET | `/api/topics/` | List question-bank topics |
| POST | `/api/sessions/` | Create a game session |
| GET, DELETE | `/api/sessions/current/` | Retrieve or abandon the current session |
| GET | `/api/sessions/{public_id}/questions/` | List session questions |
| POST | `/api/session-questions/{public_id}/open/` | Open a question |
| POST | `/api/session-questions/{public_id}/answer/` | Retrieve the answer for an opened question |
| POST | `/api/session-questions/{public_id}/judge/` | Record the judging result |
| POST | `/api/players/{player_id}/adjust-score/` | Apply a manual score adjustment |
| GET | `/api/sessions/{public_id}/scoreboard/` | Retrieve the session scoreboard |

## Testing and deployment

`apps/game/tests.py` covers session validation and creation, insufficient question inventory, opening questions, and judging. Use a disposable PostgreSQL instance and a database role allowed to create the Django test database. Separately verify registration, email delivery, and API ownership with test accounts.

The production Dockerfile collects static files and starts Gunicorn. Run migrations as a release step and run a Celery worker separately with `celery -A config worker --loglevel=info` using production settings. Configure PostgreSQL, Redis, SMTP, and TLS for the target environment. Production settings trust `X-Forwarded-Proto` for the original protocol. Configure the edge proxy to set this header and validate with `python manage.py check --deploy --settings=config.settings.prod` using staging configuration.

The service layer keeps quiz rules callable independently of the HTTP views. UUIDs identify sessions and session questions in URLs, while authenticated ownership controls access. Verification email uses a worker so the HTTP process can delegate delivery. Keep verification links, JWTs, SMTP credentials, and environment files out of logs and commits.
