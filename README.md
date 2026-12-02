# Qahwa Backend

Qahwa is a Django REST API for host-led, two-player trivia. A host selects four topics, starts a session, opens questions, reveals answers, records winners, and adjusts scores. The API also provides a public topic catalog and asynchronous verification email for new host accounts.

## Architecture

```mermaid
flowchart LR
    Client[Quiz client] --> API[Django REST Framework]
    API --> Accounts[Host accounts]
    API --> Bank[Question bank]
    API --> Game[Session and scoring services]
    Accounts --> DB[(PostgreSQL)]
    Bank --> DB
    Game --> DB
    API --> Cache[(Redis cache and throttle counters)]
    Accounts --> Broker[Celery broker]
    Broker --> Worker[Celery worker]
    Worker --> Mail[Email backend]
```

| Path | Responsibility |
| --- | --- |
| `apps/accounts/` | Host registration, email verification, and JWT sign-in |
| `apps/bank/` | Topics, questions, answers, and media managed through Django admin |
| `apps/game/` | Session lifecycle, question assignment, judging, and scoring |
| `core/` | Shared constants, exceptions, and other API helpers |
| `config/` | URL routing, Django settings, Celery, and email templates |
| `requirements/` | Shared, development, and production Python dependencies |

The application uses Python 3.13, Django, Django REST Framework, PostgreSQL, Redis, Celery, Simple JWT, and drf-spectacular. The development stack uses Docker Compose with PostgreSQL 16 and Redis 7. The production image runs Gunicorn and serves collected static assets through WhiteNoise.

## Run locally

Install Docker with Compose. Clone the backend repository and copy the environment template.

```sh
git clone https://github.com/elm0hamady/Qahwa-backend.git
cd Qahwa-backend
cp .env.example .env
```

On PowerShell, use `Copy-Item .env.example .env`. Set `SECRET_KEY` in `.env` to a unique random value. Quote local secrets containing dollar signs with single quotes in the Compose environment file. Keep the Compose service names `db` and `redis` in the connection settings.

```sh
docker compose config --quiet
docker compose up -d --wait db redis
docker compose build web celery_worker
docker compose run --rm web python manage.py migrate
docker compose up -d web celery_worker
docker compose exec web python manage.py createsuperuser
```

The API is available on `http://127.0.0.1:8000`. Use `/admin/` to add categories, topics, and questions. A topic is eligible when it has at least two questions at each difficulty (100, 300, and 500). A new session uses four distinct eligible topics.

The development worker prints verification emails to its console. Inspect them with `docker compose logs celery_worker` and use the URL through the configured frontend, or take the UID and token from the link and call the configured API verification route below. Use disposable accounts for local testing.

For native Python, provision PostgreSQL and Redis, set the connection hosts to `127.0.0.1`, and use an activated Python 3.13 virtual environment. The database and role must already exist. From the repository root, run:

```sh
python -m pip install -r requirements/dev.txt
python manage.py migrate --settings=config.settings.dev
python manage.py runserver --settings=config.settings.dev
```

Start `celery -A config worker --loglevel=info` in a separate terminal with `DJANGO_SETTINGS_MODULE=config.settings.dev` in the process environment.

## Environment

| Setting | Purpose |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | Select `config.settings.dev` or `config.settings.prod`. Management commands and the worker default to production. |
| `SECRET_KEY` | Django signing secret. Use a distinct random value for each environment. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection. Host and port default to `localhost` and `5432`. |
| `REDIS_URL` | Django cache and API throttle storage. Defaults to `redis://127.0.0.1:6379/1`. |
| `CELERY_BROKER_URL` | Broker connection, required at startup. Redis uses a separate database in the Compose example. Certificate validation is required for `rediss://` connections. |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT` | Console email in development and SMTP with STARTTLS in production by default. SMTP defaults to `smtp.gmail.com:587`. |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Production SMTP credentials and sender address. |
| `FRONTEND_URL` | Base URL in account verification emails. Required in production. |
| `ALLOWED_HOSTS` | Comma-separated list of Django hostnames. Required in production. |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Comma-separated browser origins, including scheme. CSRF trusted origins are configured in production. |
| `PROXY_SSL_HEADER`, `SECURE_SSL_REDIRECT` | Production HTTPS detection and redirects. Defaults are `HTTP_X_FORWARDED_PROTO` and `True`. |
| `PORT` | Gunicorn listen port in the production image. Defaults to `8000`. |

## API and authentication

Swagger UI is available at `/api/docs/` and the OpenAPI document at `/api/schema/`. Register a host, verify its email, then obtain an access and refresh token. Send `Authorization: Bearer <access-token>` on game requests. Game views scope resources to the authenticated host. The topic list is public.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/register/` | Register a host and queue the verification email |
| GET | `/api/verify-email/{uid}/{token}/` | Activate a host account |
| POST | `/api/token/`, `/api/token/refresh/` | Obtain or refresh JWTs |
| GET | `/api/topics/` | Browse eligible topics by category or search text |
| POST | `/api/sessions/` | Start a session for two players |
| GET, DELETE | `/api/sessions/current/` | Retrieve or abandon the active session |
| GET | `/api/sessions/{public_id}/questions/` | List assigned questions |
| POST | `/api/session-questions/{public_id}/open/` | Open a question |
| POST | `/api/session-questions/{public_id}/answer/` | Retrieve the answer to an opened question |
| POST | `/api/session-questions/{public_id}/judge/` | Record a winner or mark the question without a winner |
| POST | `/api/players/{player_id}/adjust-score/` | Adjust a score by +100 or −100 |
| GET | `/api/sessions/{public_id}/scoreboard/` | Read the current scores |

## Checks

```sh
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py test
```

Use a disposable PostgreSQL database and a role that can create Django's test database. Tests cover registration, activation, broker failure, and the core session and scoring rules. CI runs the checks using PostgreSQL and Redis services. To run linting locally:

```sh
python -m pip install ruff==0.17.6
ruff check apps config core manage.py
```

## Deployment and security

Build the application image with `docker build -f Dockerfile.prod -t qahwa-backend .`. Supply environment settings at runtime from the deployment platform's secret store. Run `python manage.py migrate --noinput --settings=config.settings.prod` as a release step. Run the same image with `celery -A config worker --loglevel=info` as a separate worker service. The default web command collects static files before starting Gunicorn. Uploaded question media needs persistent storage and a media-serving configuration at the deployment boundary.

Run `python manage.py check --deploy --fail-level WARNING --settings=config.settings.prod` using staging configuration. The reverse proxy must overwrite the configured HTTPS indicator before passing a request upstream. Review the HSTS policy before enabling the application on a new domain. Configure access logging so verification URLs and bearer tokens are redacted. Keep Redis private and monitor its availability because the API stores throttle counters there. See [SECURITY.md](SECURITY.md) for private reporting.

## Engineering decisions

- Django apps separate host identity, question inventory, and game state. The game service layer keeps domain rules callable independently of HTTP views.
- A PostgreSQL constraint permits one active session per host. Host-ownership checks authorize reads and mutations, and public UUIDs identify sessions and questions in routes.
- Scores combine points from judged questions with an atomic database update for manual adjustments.
- Registration queues verification email through Celery and returns an error if the broker cannot accept the task. The console backend supports local testing without SMTP credentials.
