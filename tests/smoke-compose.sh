#!/usr/bin/env bash
set -euo pipefail

# Use a unique Compose project and its own volume, never the normal project.
project="taskflow-smoke-$$"
export POSTGRES_USER=taskflow
export POSTGRES_PASSWORD=taskflow
export POSTGRES_DB=taskflow_smoke
export DATABASE_URL=postgresql+psycopg://taskflow:taskflow@db:5432/taskflow_smoke
export LOG_LEVEL=INFO

compose() {
    docker compose --env-file .env.example --project-name "$project" "$@"
}

cleanup() {
    local result=$?
    if (( result != 0 )); then
        compose logs --no-color || true
    fi
    # Only the isolated smoke-test project's volume is removed.
    compose down -v --remove-orphans || { if (( result == 0 )); then result=1; fi; }
    exit "$result"
}
trap cleanup EXIT

base=http://127.0.0.1:8000
wait_for_api() {
    for attempt in $(seq 1 60); do
        if curl -fsS --max-time 2 "$base/health" 2>/dev/null | python -c 'import json, sys; assert json.load(sys.stdin) == {"status": "ok"}' 2>/dev/null; then
            return 0
        fi
        sleep 2
    done
    echo "API health check timed out" >&2
    return 1
}

compose up --build -d
wait_for_api
curl -fsS --max-time 10 "$base/docs" > /dev/null
id=$(curl -fsS --max-time 10 -X POST "$base/v1/projects" \
    -H 'Content-Type: application/json' \
    -d '{"name":"Compose persistence check"}' | python -c 'import json, sys; data=json.load(sys.stdin); assert data["name"] == "Compose persistence check"; print(data["id"])')

# Remove containers but preserve their named volume, then start again.
compose down
compose up -d --no-build
wait_for_api
curl -fsS --max-time 10 "$base/v1/projects/$id" | python -c 'import json, sys; assert json.load(sys.stdin)["name"] == "Compose persistence check"'
echo "Compose smoke test passed: health, docs, write, restart, persistence"
