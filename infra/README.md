# infra: Docker images and docker compose

> **Honest status:** these files were written and their YAML was syntax-checked with Python,
> but they were **not run** on the author's machine, because Docker is not installed there.
> Treat the first `docker compose up` as the real test (see "First run checklist" below).
> Without Docker, everything still runs locally from `.venv` (see the root `README.md`).

## Files

| File | What it is |
|---|---|
| `docker-compose.yml` | The full stack (this folder). The root `docker-compose.yml` only `include`s it, so `docker compose up` works from the repo root. |
| `docker/Dockerfile.python` | **The shared Python image** (Python 3.12-slim, `pip install -e ".[live,postgres]"`). Multi-stage: a Node stage builds `apps/web/dist` and copies it in, so the API can serve the UI. Used by api, worker, gigsim, the 3 MCP servers and seed. Default command = the API. |
| `docker/Dockerfile.api`, `.worker`, `.gigsim`, `.mcp` | One small Dockerfile per service (the assignment asks for one per service). Each is `FROM gigbid-python:local` plus that service's port, health check and command, exactly the same command compose uses. `Dockerfile.mcp` picks the server with `--build-arg MCP_SERVER=portfolio|marketplace|workspace`. |
| `docker/Dockerfile.web` | Node build -> nginx. Serves the React build and proxies `/api` to the API. |
| `docker/nginx.conf` | nginx config: SPA fallback to `index.html`, `/api` proxy with SSE-friendly settings (`proxy_buffering off`, 1 h read timeout). |
| `../.dockerignore` | Keeps `.env`, `.venv`, `node_modules`, `apps/web/dist`, generated `data/processed` files out of the images. |

**Why one shared image?** All Python services use the same code and the same dependencies.
One image means one build, one cache and the same versions everywhere; each service only
changes the start command. The per-service Dockerfiles are thin wrappers on top of it.

## Services and ports

| Service | Image / command | Port (host -> container) | Health check |
|---|---|---|---|
| `web` | nginx + built React app | **8080** -> 80 | `GET /` |
| `api` | `uvicorn apps.api.main:app` (also serves the UI at `/`) | **8000** -> 8000 | `GET /api/health` |
| `worker` | `arq worker.tasks.WorkerSettings` | - | none (restarted if it exits) |
| `gigsim` | `uvicorn gigsim.app:app` (fake marketplace) | 8081 -> 8081 | `GET /v1/health` |
| `mcp-portfolio` | `python -m mcp_servers.portfolio.server --http` | internal 8101 (`/mcp`) | TCP port open |
| `mcp-marketplace` | `python -m mcp_servers.marketplace.server --http` (bearer `MARKETPLACE_MCP_TOKEN`) | internal 8102 (`/mcp`) | TCP port open |
| `mcp-workspace` | `python -m mcp_servers.workspace.server --http` | internal 8103 (`/mcp`) | TCP port open |
| `seed` | `python -m apps.api.seed` (one-shot: reviewer user + persona) | - | must exit with code 0 |
| `postgres` | `pgvector/pgvector:pg16` (db/user/pass `gigbid` by default) | internal 5432 | `pg_isready` |
| `redis` | `redis:7-alpine` | internal 6379 | `redis-cli ping` |
| `ollama` | `ollama/ollama` (**profile `open` only**) | internal 11434 | `ollama list` |

Start order (enforced with `depends_on` conditions): postgres healthy -> seed finished ->
redis + gigsim + MCP servers healthy -> api healthy -> web. The worker waits for the same things
as the api except the web.

Volumes: `pgdata` (Postgres), `ollama` (downloaded models), `gigbid-data` (mounted at
`/app/data/processed`: audit log, GigSim SQLite, workspace, LLM cache). On the first start
Docker copies the committed input JSON files from the image into the empty `gigbid-data`
volume. After you change those inputs, run `docker compose down -v` (deletes ALL volumes,
including the database) or update the volume by hand.

## How to run

```bash
# 1. from the repo root: create your .env (compose refuses to start without it)
cp .env.example .env
#    then set real values for GIGBID_SECRET_KEY, GIGBID_TOKEN_KEY, MARKETPLACE_MCP_TOKEN and
#    REVIEWER_PASSWORD (commands to generate keys are in .env.example)

# 2. build and start everything (fake LLM, $0)
docker compose up --build            # or: docker compose -f infra/docker-compose.yml up --build

# 3. open the app
#    http://localhost:8080   (nginx)     or   http://localhost:8000   (API serving the UI)

# useful
docker compose ps                    # health of every service
docker compose logs -f api worker    # follow logs
docker compose down                  # stop (data is kept in volumes)
docker compose down -v               # stop AND delete all data volumes
```

Inside compose the API and worker always use `GIGBID_MCP_TRANSPORT=http`, the three
`*_MCP_URL`s point at the MCP containers (`http://mcp-portfolio:8101/mcp` ...),
`GIGSIM_BASE_URL=http://gigsim:8081`, `REDIS_URL=redis://redis:6379/0` and a Postgres
`DATABASE_URL`. These are set in the compose file and win over `.env`. Everything else
(tokens, keys, `GIGBID_LLM`, `OPEN_LLM_*`) comes from `.env`.

Postgres credentials default to `gigbid` and are read with `${POSTGRES_USER:-gigbid}` style
defaults when compose reads the file. To change them, export `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_DB` in your shell before `docker compose up` (the same values
are used to build the API's `DATABASE_URL`, so they always match).

## The `open` profile (open-weight model with Ollama)

The default stack uses the fake LLM, so `docker compose up` does not download any model.
To use a real open model locally:

```bash
# in .env
GIGBID_LLM=open
OPEN_LLM_BASE_URL=http://ollama:11434/v1
OPEN_LLM_API_KEY=ollama            # Ollama ignores the key, but the client needs some value

docker compose --profile open up --build -d
docker compose exec ollama ollama pull qwen3:8b      # ~5 GB, stored in the `ollama` volume
```

Model names come from `agent/config.yaml` (`models.profiles.open`). They must match the names
the server knows: Ollama uses tags like `qwen3:8b`, so update the config to the tags you pulled.
A GPU is strongly recommended; on CPU an 8B model is slow. Without a GPU, use a hosted
open-model provider instead (see `docs/DEPLOY.md`).

## First run checklist (because this was not tested with Docker)

1. `docker compose config` prints the merged config without errors.
2. `docker compose build` finishes (web build: `npm ci` + `npm run build`; Python: `pip install`).
3. `docker compose up` -> `docker compose ps` shows postgres, redis, gigsim, MCP servers and
   api as `healthy` and `seed` as `exited (0)`.
4. `curl http://localhost:8000/api/health` and `curl http://localhost:8081/v1/health` answer.
5. Open http://localhost:8080, log in with `REVIEWER_EMAIL` / `REVIEWER_PASSWORD`.
6. If an MCP server is not healthy, check `docker compose logs mcp-marketplace` (a missing
   `MARKETPLACE_MCP_TOKEN` in `.env` stops it).

Needs Docker Compose **v2.20+** (for `include` in the root file) and **v2.24+** (for the
`required:` key of `env_file`).
