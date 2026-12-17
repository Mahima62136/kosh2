# Kosh backend

Python workspace managed by uv. Each service in `services/` is a separate project with its own
`pyproject.toml` and Dockerfile. They share one `uv.lock` and the `libs/kosh-common` library.

## Setup
    uv sync --all-packages --group dev --group e2e

## Tests
    uv run pytest libs/kosh-common/tests
    uv run pytest services/_template/tests

## Local infrastructure
    docker compose up -d
    # Postgres: 5433 (one database and role per service)  Jaeger UI: http://localhost:16686
    # RabbitMQ: 15672 (management)  MinIO console: 9011  Redis: 6380  Traefik: 8081 (dashboard 8082)
    # Host ports differ from the old Kosh stack (5432, 6379, 9000-9001, 80, 8080) so both can run.

Development passwords are in `docker-compose.yml` and are not for shared servers.
