# Installing, running and using Tunely

This guide is for the people who own and run Tunely. It explains how to set it up on the shared machine
(the server everyone uses), how to keep it running, how to use it, and how to hand it over. You do not need to know the code.

- [1. What runs on the shared machine](#1-what-runs-on-the-shared-machine)
- [2. Before you start: access you need](#2-before-you-start-access-you-need)
- [3. Install on the shared machine](#3-install-on-the-shared-machine)
- [4. Day-to-day operation](#4-day-to-day-operation)
- [5. How to use Tunely](#5-how-to-use-tunely)
- [6. Install on your own laptop or in Colab (optional)](#6-install-on-your-own-laptop-or-in-colab-optional)
- [7. Ownership: who holds what](#7-ownership-who-holds-what)
- [8. Troubleshooting](#8-troubleshooting)

---

## 1. What runs on the shared machine

Everything runs on **one machine** inside Docker, so nothing has to be installed on it except Docker and Git.

| Part | What it is | Address on the machine |
|---|---|---|
| Website | The public Tunely page | `http://MACHINE:80` |
| Dashboard + API | Watch and control experiments; the API's interactive docs are at `/docs` | `http://MACHINE:8851` (login required) |
| Experiments | Your Python scripts, started when you need them | write to the same data store |
| Data | All experiments and results, kept in a Docker volume named `tunely_tunely-data` | survives restarts and updates |

Replace `MACHINE` with the machine's IP address or domain name, or `localhost` when you are logged in to it.

**Minimum machine:** 2 CPU cores, 2 GB RAM, 10 GB free disk, Linux (Ubuntu 22.04/24.04 recommended) or
Windows 10/11 with Docker Desktop. Fine-tuning also needs an NVIDIA GPU (see [section 5.8](#58-fine-tuning-needs-an-nvidia-gpu)).

---

## 2. Before you start: access you need

Ask an existing owner for anything you don't have yet.

| What | Why | How to get it |
|---|---|---|
| Login to the shared machine (SSH or Remote Desktop) | To install and update Tunely | Machine admin creates a user for you |
| GitHub access to `ayeshashafqat-netizen/tunely` | To pull updates and publish releases | Owner adds you under **Settings → Collaborators** |
| The `deploy/.env` file contents | Dashboard password and API keys | An owner shares it privately (never by email or chat in plain text; use a password manager) |
| PyPI owner role on `tunely-ai` (only if you publish releases) | To manage the PyPI package | Owner invites you on PyPI under **Manage → Collaborators** |

---

## 3. Install on the shared machine

Do this **once** per machine. Pick the section for the machine's operating system.

### 3a. Linux (Ubuntu)

Log in to the machine, then run:

```bash
# 1. Install Docker and Git (skip if `docker --version` and `git --version` already work)
curl -fsSL https://get.docker.com | sudo sh
sudo apt-get install -y git
sudo usermod -aG docker $USER          # lets you run docker without sudo; log out and back in after this

# 2. Make Docker start automatically when the machine reboots
sudo systemctl enable --now docker

# 3. Get the code (into /opt so it does not belong to one person's home folder)
sudo mkdir -p /opt/tunely && sudo chown $USER /opt/tunely
git clone https://github.com/ayeshashafqat-netizen/tunely.git /opt/tunely
cd /opt/tunely

# 4. Create the settings file and set a strong password
cp deploy/.env.example deploy/.env
nano deploy/.env                       # change DASHBOARD_PASSWORD; save with Ctrl+O, exit with Ctrl+X

# 5. Allow the ports through the firewall (if ufw is used on this machine)
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 8851/tcp && sudo ufw enable

# 6. Build and start everything
docker compose -f deploy/docker-compose.yml up -d --build
```

### 3b. Windows

1. Install **Docker Desktop** from <https://www.docker.com/products/docker-desktop/> and **Git** from
   <https://git-scm.com/download/win>. Restart when asked.
2. Open Docker Desktop → **Settings → General** and tick **Start Docker Desktop when you sign in**.
   Docker Desktop only runs while a user is signed in, so keep that user signed in (lock the screen
   instead of signing out).
3. Open **PowerShell** and run:

   ```powershell
   git clone https://github.com/ayeshashafqat-netizen/tunely.git C:\tunely
   cd C:\tunely
   Copy-Item deploy\.env.example deploy\.env
   notepad deploy\.env       # change DASHBOARD_PASSWORD; if port 80 is busy, set WEBSITE_PORT=8088
   docker compose -f deploy/docker-compose.yml up -d --build
   ```

4. If other computers must reach it, allow the ports in **Windows Defender Firewall → Advanced settings →
   Inbound Rules → New Rule → Port → TCP 80, 8851**.

### 3c. Check that it works

The first build takes 3 to 10 minutes. Then:

```bash
docker compose -f deploy/docker-compose.yml ps
```

Both `api` and `web` should say `Up` (and `api` should say `healthy`). Open in a browser:

- `http://MACHINE` shows the website.
- `http://MACHINE:8851` asks for the login from `deploy/.env` (user `DASHBOARD_USER`, password
  `DASHBOARD_PASSWORD`) and then shows the dashboard.
- `http://MACHINE:8851/docs` shows the API docs, where you can try every endpoint.

To see a live experiment straight away, start the demo:

```bash
docker compose -f deploy/docker-compose.yml --profile demo up -d demo
```

---

## 4. Day-to-day operation

Run all commands from the Tunely folder (`/opt/tunely` on Linux, `C:\tunely` on Windows).

| Task | Command |
|---|---|
| See what is running | `docker compose -f deploy/docker-compose.yml ps` |
| See the server log | `docker compose -f deploy/docker-compose.yml logs -f api` (Ctrl+C to leave) |
| Stop everything (data is kept) | `docker compose -f deploy/docker-compose.yml down` |
| Start again | `docker compose -f deploy/docker-compose.yml up -d` |
| **Update to the latest version** | `git pull` then `docker compose -f deploy/docker-compose.yml up -d --build` |
| Change a setting or password | Edit `deploy/.env`, then `docker compose -f deploy/docker-compose.yml up -d` |

The containers restart on their own after a crash or a reboot. You do not need to start them by hand.

### Back up and restore the data

All experiments live in the `tunely_tunely-data` volume. To back it up to a file in the current folder (Linux):

```bash
docker run --rm -v tunely_tunely-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/tunely-data-$(date +%F).tgz -C /data .
```

To restore a backup (this **replaces** the current data):

```bash
docker compose -f deploy/docker-compose.yml down
docker run --rm -v tunely_tunely-data:/data -v "$PWD":/backup alpine \
  sh -c "rm -rf /data/* && tar xzf /backup/tunely-data-YYYY-MM-DD.tgz -C /data"
docker compose -f deploy/docker-compose.yml up -d
```

> **Careful:** `docker compose -f deploy/docker-compose.yml down -v` deletes **all experiment data**.
> Only use `-v` if you really want to start empty.

---

## 5. How to use Tunely

### 5.1 The idea in one minute

You want to find the best **configuration** for an AI system, for example a chatbot that answers from your
documents (RAG) or a fine-tuned model. A configuration is one choice for every setting: chunk size,
retriever, how many passages to use, which model, learning rate, and so on.

Instead of trying configurations one by one, you give Tunely **all** the options. Tunely:

1. splits your test data into small **chunks**;
2. runs **every** configuration on chunk 1, scores them all, then chunk 2, and so on;
3. shows the scores live, with a range (for example `0.71 [0.65, 0.77]`) that narrows as more data is seen;
4. lets you (or the automatic **agent**) **stop** weak configurations early and **clone** good ones with changes;
5. never goes over the **time and money limits** you set;
6. gives you back the **best configuration** at the end.

| Word | Meaning |
|---|---|
| Experiment | One search, for example "find the best RAG setup for our FAQ" |
| Config / run | One combination of settings; each config becomes one run on the leaderboard |
| Chunk | A slice of the test data; every run is scored after each chunk |
| Metric | A score, for example `ndcg@10` (retrieval quality), `answer_f1`, `cost_per_sample`, `latency_s` |
| Goal | Which metric to optimise and whether higher (`max`) or lower (`min`) is better |
| Budget | Hard limits: maximum spend in USD and maximum minutes |
| AutoPilot | The agent that stops losers and clones winners automatically, and logs why |
| IC Ops | The controls you use while it runs: stop, resume, clone, delete |

### 5.2 Try it with the demo (no code, no API key)

On the shared machine:

```bash
docker compose -f deploy/docker-compose.yml --profile demo up -d demo
```

Open the dashboard at `http://MACHINE:8851`. A simulated experiment with 64 configurations appears and runs
for about 4 minutes. Watch the leaderboard, try the **Stop** and **Clone** buttons, and open the
**Audit log** to see why the agent stopped runs. (On a laptop, run `tunely start` and then `tunely demo`.)

### 5.3 The dashboard

| Part | What it shows and what you can do |
|---|---|
| Experiments list (left) | Every experiment, its status, and spend and time against the limits |
| Leaderboard | Every run ranked by your goal, with its score range, progress and origin (yours, cloned, by the agent) |
| Row buttons | **Stop**, **Resume**, **Clone** (copy with changed settings), **Delete** |
| Live chart | How each leading run's score changes chunk by chunk |
| Pareto view | Compare two metrics, for example quality against cost; the best trade-offs are highlighted |
| Re-rank | Rank by different goals instantly, without running anything again |
| Audit log | Every decision by the agent, a user or the system, with its reason |
| Shared work | What was built once and reused across runs (for example a search index) |

Actions only work while an experiment is **running**. Finished experiments are read-only.

### 5.4 Write your first experiment

An experiment is a short Python script. This one runs fully offline (no API key) so you can check that
everything works. Save it as `experiments/my_first_sweep.py` in the Tunely folder:

```python
from tunely import AutoPilot, Budget, Experiment, Goal, GridSearch
from tunely.rag import toy_dataset            # your data: load_beir("fiqa"), or build a RagDataset

dataset = toy_dataset()

# Every combination of these options becomes one config: 2 x 3 x 2 = 12 configs.
configs = GridSearch({
    "chunker": [{"method": "recursive", "chunk_size": s, "chunk_overlap": 20} for s in (150, 300)],
    "retriever": ["bm25", "dense", "hybrid"],
    "embedding": "hash",                       # offline stand-in; use a sentence-transformers model for real work
    "top_k": [2, 4],
    "generator": {"model": "mock/extractive"}, # offline stand-in; e.g. "anthropic/claude-haiku-4-5" for real work
})

exp = Experiment("my-first-sweep")
results = exp.run_evals(
    configs, dataset, num_chunks=4,
    budget=Budget(max_cost_usd=1, max_minutes=10),     # hard limits, never exceeded
    automation=AutoPilot([Goal("ndcg@10")]),           # let the agent stop losers early
)

print(results)                    # the leaderboard
print(results.best()["config"])   # the winning configuration
```

For real work, change three things: load your own data, use a real embedding model and a real LLM in
`generator` (any model name LiteLLM supports, with its API key in `deploy/.env`), and set a budget you are
comfortable with. Lists mean "try each of these"; single values are the same for every config. To sample
instead of trying every combination, use `RandomSearch(..., n=50)`.

### 5.5 Run it

**On the shared machine** (results appear on the shared dashboard):

1. In `deploy/.env`, set `TUNELY_EXTRAS=rag,tracking` and the API key you use (`ANTHROPIC_API_KEY=...` or
   `OPENAI_API_KEY=...`). Rebuild once: `docker compose -f deploy/docker-compose.yml up -d --build`.
2. Run the script:

   ```bash
   docker compose -f deploy/docker-compose.yml run --rm -v "$PWD/experiments:/work" api python /work/my_first_sweep.py
   ```

   (Windows PowerShell: replace `"$PWD/experiments:/work"` with `"${PWD}\experiments:/work"`.)

**On your laptop:** `tunely start` in one terminal, then `python experiments/my_first_sweep.py` in another
(see [section 6](#6-install-on-your-own-laptop-or-in-colab-optional) to install).

The experiment appears on the dashboard within a few seconds. The terminal prints each run's score after
every chunk, and a summary with the best run at the end.

### 5.6 Steer it while it runs

From the **dashboard**, use the buttons on each leaderboard row. To clone, enter the settings to change, for
example `{"top_k": 8}`.

From **code** or a **notebook**, start the experiment in the background and control it:

```python
handle = exp.run_evals(configs, dataset, num_chunks=8, background=True)

exp.stop(3)                         # stop run #3
exp.resume(3)                       # continue it
exp.clone(5, {"top_k": 8})          # copy run #5 with top_k changed
exp.delete(7)                       # remove run #7
exp.stop_experiment()               # stop everything

results = handle.wait()             # wait for the end
```

In Jupyter or Colab, `import tunely.notebook as tn; tn.panel(exp)` shows a live leaderboard with buttons
inside the notebook.

### 5.7 Read the results

```python
results.best()                                    # best run: its config and all its scores
results.leaderboard(top=5)                        # top 5 runs
results.best(goals=[Goal("cost_per_sample", "min")])   # re-rank by another goal, no re-running
results.pareto({"ndcg@10": "max", "cost_per_sample": "min"})   # best quality/cost trade-offs
results.audit_log()                               # every decision, with its reason
results.to_pandas()                               # everything as a table (needs pandas)
```

The same information is on the dashboard, and in MLflow if `tracking` is installed.

### 5.8 Fine-tuning (needs an NVIDIA GPU)

Fine-tuning works the same way, with training settings instead of RAG settings and `run_fit` instead of
`run_evals`:

```python
from tunely import Experiment, GridSearch
from tunely.fit import load_sft

train, evals = load_sft(n_train=480, n_eval=32)
configs = GridSearch({
    "trainer": "sft",                                   # or "dpo", "grpo"
    "base_model": "HuggingFaceTB/SmolLM2-135M-Instruct",
    "lora": {"r": [8, 32], "alpha": 32, "target_modules": "all-linear"},
    "lr": [5e-5, 2e-4],
})                                                      # 4 configs share one GPU
results = Experiment("my-sft").run_fit(configs, train, evals, num_chunks=6)
```

The easiest place to start is the Colab tutorials in `notebooks/` (02 SFT, 03 DPO, 04 GRPO), which run on a
free Colab GPU.

### 5.9 Use the API directly

Everything the dashboard does is available as a REST API. Open `http://MACHINE:8851/docs` (log in first) for
interactive docs where you can try each call:

| Call | What it does |
|---|---|
| `GET /api/health` | Is the server up |
| `GET /api/experiments` | List experiments |
| `GET /api/experiments/{id}` | One experiment with its leaderboard |
| `POST /api/experiments/{id}/ops` | Stop / resume / clone / delete, e.g. body `{"op": "stop", "run_id": 5}` |
| `GET /api/experiments/{id}/audit` | The audit log |
| `POST /api/experiments/{id}/rank` | Re-rank, e.g. body `{"goals": [{"metric": "accuracy", "direction": "max"}]}` |

### 5.10 Command cheat sheet

| Command | What it does |
|---|---|
| `tunely start` | Start the dashboard and API on this computer (`--detach` to run in the background) |
| `tunely stop` | Stop a background server |
| `tunely status` | Show the server state and recent experiments |
| `tunely demo` | Run a simulated experiment to try the dashboard |
| `tunely init` | Copy the 6 tutorial notebooks into the current folder |
| `tunely doctor` | Check Python, GPU, API keys and installed features |

### 5.11 Learn more

| Topic | Read |
|---|---|
| RAG options and metrics | [docs/rag.md](docs/rag.md) |
| Fine-tuning options and metrics | [docs/fine-tuning.md](docs/fine-tuning.md) |
| The agent, goals and limits | [docs/automation.md](docs/automation.md) |
| Stop / resume / clone in detail | [docs/ic-ops.md](docs/ic-ops.md) |
| Testing your own LangChain chains | [docs/langchain.md](docs/langchain.md) |
| Step-by-step tutorials | `notebooks/01` to `notebooks/06` |

---

## 6. Install on your own laptop or in Colab (optional)

You don't need Docker for personal use. With Python 3.10 or newer:

```bash
pip install "tunely-ai[rag,tracking]"      # RAG; works on a normal laptop
pip install "tunely-ai[all]"               # everything, including fine-tuning (needs an NVIDIA GPU)
tunely doctor                              # checks Python, GPU, API keys and installed features
tunely start                               # dashboard at http://localhost:8851
tunely init                                # copies the 6 tutorial notebooks into the current folder
```

Until the first version is on PyPI, install from GitHub instead:
`pip install "tunely-ai[rag,tracking] @ git+https://github.com/ayeshashafqat-netizen/tunely"`.

In **Google Colab**, run `!pip install -q "tunely-ai[all]"` in the first cell, choose
**Runtime → Change runtime type → GPU**, and open any notebook from the `notebooks/` folder.

---

## 7. Ownership: who holds what

Keep this table up to date whenever owners change. Fill in names, not passwords.

| Item | Where it lives | Current owners |
|---|---|---|
| Source code | GitHub `ayeshashafqat-netizen/tunely` | _fill in_ |
| Python package `tunely-ai` | <https://pypi.org/project/tunely-ai/> | _fill in_ |
| Marketing website | Vercel project `tunely`: <https://tunely-wine.vercel.app> | _fill in_ |
| Shared machine | _IP address or domain_ | _fill in_ |
| `deploy/.env` (passwords, API keys) | Only on the shared machine, plus a copy in the team password manager | _fill in_ |

**Rules for owners**

- Keep **at least two owners** on GitHub, PyPI and the machine, so nobody is locked out if one person leaves.
- `deploy/.env` is never committed to Git (Git is set to ignore it). Share it only through a password manager.
- When someone leaves: remove their GitHub, PyPI and machine access, then change `DASHBOARD_PASSWORD`
  and any API keys they knew.
- To publish a new version on PyPI (first-time setup and every release), follow
  [docs/releasing.md](docs/releasing.md).
- To understand or change the code, start with [docs/development.md](docs/development.md).

### Updating the public website (Vercel)

The marketing website (`frontend/website/`) is hosted on Vercel at <https://tunely-wine.vercel.app>.
The dashboard and API are **not** on Vercel; they run on the shared machine. After changing
`frontend/website/index.html`, publish it from the Tunely folder with Node.js installed:

```bash
npx vercel login                                         # once, with the Vercel account that owns the project
npx vercel link --project tunely --cwd frontend/website  # once per computer
npx vercel deploy --prod --cwd frontend/website
```

To publish automatically on every push instead, open the project on vercel.com → **Settings → Git**, connect
the GitHub repository and set **Root Directory** to `frontend/website`. Add other owners under the Vercel
team's **Members** page.

---

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `docker: command not found` | Docker is not installed or not on the path. Repeat step 1 of section 3. |
| `permission denied ... docker.sock` (Linux) | Log out and back in after `usermod -aG docker`, or prefix the command with `sudo`. |
| `port is already allocated` | Another program uses port 80 or 8851. Set `WEBSITE_PORT=8088` or `DASHBOARD_PORT=8852` in `deploy/.env`, then `up -d`. |
| Dashboard does not ask for a password | `DASHBOARD_USER` or `DASHBOARD_PASSWORD` is empty in `deploy/.env`. Set both, then `up -d`. |
| Page cannot be reached from another computer | Open ports 80 and 8851 in the machine's firewall (and the cloud provider's firewall, if any). |
| `api` shows `unhealthy` | Read the log: `docker compose -f deploy/docker-compose.yml logs api`. |
| Experiment shows "not responding" | Its script stopped or crashed. Check the terminal where you started it. |
| `OpenBLAS error: Memory allocation still failed` | The machine is low on memory. Run with `OPENBLAS_NUM_THREADS=1` set, or close other programs. |
| Out of disk space | `docker system prune` removes old images (it does **not** delete experiment data). |

Still stuck? Open an issue on GitHub with the output of `docker compose -f deploy/docker-compose.yml ps`
and the last lines of the `api` log.
