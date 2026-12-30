# Deploying Tunely with Docker

Everything needed to run Tunely in containers lives in this folder. Commands are run from the
**repository root**.

```
deploy/
├── docker-compose.yml          # api + web (+ optional demo)
├── .env.example                # copy to .env and edit
├── docker/
│   ├── Dockerfile              # api image: builds the dashboard, installs the Python package
│   └── Dockerfile.dockerignore
└── nginx/
    ├── Dockerfile              # web image: website + reverse proxy for the dashboard
    ├── Dockerfile.dockerignore
    ├── default.conf            # port 80 website, port 8080 dashboard/API
    └── 40-dashboard-auth.sh    # turns on the dashboard login at start-up
```

| Container | What it does | Reached at |
|---|---|---|
| `api` | FastAPI server and built dashboard (`uvicorn tunely.server.asgi:app`). State in the `tunely-data` volume (`/data`). | only through `web` |
| `web` | nginx: serves the website and proxies the dashboard and `/api`, with an optional login | `WEBSITE_PORT` (80), `DASHBOARD_PORT` (8851) |
| `demo` | optional simulated experiment writing to the same volume | profile `demo` |

## Run it on your computer

Needs Docker Desktop (Windows/macOS) or Docker Engine with the Compose plugin (Linux).

```bash
cp deploy/.env.example deploy/.env       # Windows PowerShell: Copy-Item deploy/.env.example deploy/.env
# edit deploy/.env: set DASHBOARD_PASSWORD; on Windows/macOS, WEBSITE_PORT=8088 avoids clashes on port 80
docker compose -f deploy/docker-compose.yml up -d --build
```

- Website: http://localhost (or the `WEBSITE_PORT` you chose)
- Dashboard: http://localhost:8851, with the user and password from `deploy/.env`

Fill the dashboard with a live, steerable experiment:

```bash
docker compose -f deploy/docker-compose.yml --profile demo up -d demo
```

Everyday commands:

```bash
docker compose -f deploy/docker-compose.yml ps                 # what is running
docker compose -f deploy/docker-compose.yml logs -f api        # follow the server log
docker compose -f deploy/docker-compose.yml up -d --build      # rebuild after a code change
docker compose -f deploy/docker-compose.yml down               # stop (data is kept)
docker compose -f deploy/docker-compose.yml down -v            # stop and delete all experiment data
```

## Running your own experiments in Docker

The server never runs experiments. The engine runs wherever your experiment code runs and shares the
SQLite state with the server. Inside Docker, run your script in a container that mounts the same
volume. Build the api image with the extras your experiment needs first, e.g. `TUNELY_EXTRAS=rag,tracking`
in `deploy/.env`, then:

```bash
docker compose -f deploy/docker-compose.yml run --rm \
  -v "$PWD/experiments:/work" api python /work/my_experiment.py
```

API keys from `deploy/.env` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `HF_TOKEN`) are available inside
the container. Fine-tuning needs an NVIDIA GPU and is not part of this setup: run it on a GPU machine or
in Colab.

## Deploying to a Hostinger VPS (when you are ready)

1. **Create the VPS.** In hPanel choose an Ubuntu 24.04 template (Hostinger also offers one with Docker
   preinstalled). 2 GB RAM is enough for the server and demo. Note the IP address and log in:
   `ssh root@YOUR_VPS_IP`.
2. **Install Docker**, if the template didn't include it:
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
3. **Get the code and configure it:**
   ```bash
   git clone https://github.com/ayeshashafqat-netizen/tunely.git && cd tunely
   cp deploy/.env.example deploy/.env && nano deploy/.env     # set a strong DASHBOARD_PASSWORD
   ```
4. **Open the firewall** for SSH and the two ports (also check the firewall in hPanel):
   ```bash
   ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 8851/tcp && ufw enable
   ```
5. **Start it:** `docker compose -f deploy/docker-compose.yml up -d --build`. The containers restart on
   their own after a crash or a reboot.
6. **Update later:** `git pull && docker compose -f deploy/docker-compose.yml up -d --build`.

### Domain and HTTPS

To use a domain such as `tunely.example.com`, point an `A` record at the VPS IP in Hostinger's DNS
settings. Then put HTTPS in front, for example by installing Caddy or certbot on the host to terminate TLS
and forward to ports 80 and 8851. Until then, the dashboard login is sent without encryption, so use a
password you don't use anywhere else.

## Configuration reference

| Variable | Default | Meaning |
|---|---|---|
| `WEBSITE_PORT` | `80` | host port for the website |
| `DASHBOARD_PORT` | `8851` | host port for the dashboard and API |
| `DASHBOARD_USER`, `DASHBOARD_PASSWORD` | empty | dashboard login; **set both on any public server** |
| `TUNELY_EXTRAS` | empty | extra Python packages for the api image, e.g. `rag,tracking` |
| `TUNELY_CORS_ORIGINS` | empty | browser origins allowed to call the API directly |
| `TUNELY_LIVE_AFTER_S` | `10` | seconds without a heartbeat before an experiment shows as not responding |
| `DEMO_SECONDS_PER_SAMPLE` | `0.2` | demo speed; higher is slower and easier to watch |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `HF_TOKEN` | empty | keys for experiments run in containers |
