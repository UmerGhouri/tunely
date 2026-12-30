# Tunely

**Run hundreds of RAG and fine-tuning configurations at once on the same hardware, steer them live, and get the best one back.**

Tunely is an open-source AI experimentation engine. From a notebook you define a search over RAG options
(chunking, retrieval, top-k, reranking, prompts, models) or training options (base model, LoRA settings,
learning rate, trainer). Tunely runs every config side by side on small chunks of data, scores each one
after every chunk with running estimates and confidence ranges, and lets you stop, resume or clone any run
while it trains. An automation agent prunes losers and explores around winners, and it never exceeds your
time and spend limits.

```bash
pip install "tunely-ai[rag,tracking]"     # RAG on CPU
pip install "tunely-ai[all]"              # + fine-tuning, multi-GPU
tunely start                              # server + dashboard
tunely doctor                             # check this machine
```

The package is named `tunely-ai` on PyPI, but you still `import tunely`. To install the latest code from GitHub instead,
use `pip install "tunely-ai[rag] @ git+https://github.com/UmerGhouri/tunely"`.

```python
from tunely import Experiment, GridSearch, Budget, AutoPilot, Goal
from tunely.rag import load_beir

fiqa = load_beir("fiqa", max_queries=200, max_docs=4000)
configs = GridSearch({
    "chunker":   [{"method": "recursive", "chunk_size": s, "chunk_overlap": 32} for s in (256, 512, 1024)],
    "retriever": ["bm25", "dense", "hybrid"],
    "top_k":     [3, 5, 8],
    "reranker":  [None, "cross-encoder/ms-marco-MiniLM-L-6-v2"],
    "generator": {"model": "anthropic/claude-opus-5-5", "max_tokens": 2048,
                  "pricing": {"input": 4.0, "output": 20.0}},
})                                                                   # 54 configs

results = Experiment("fiqa").run_evals(
    configs, fiqa, num_chunks=8,
    budget=Budget(max_cost_usd=5, max_minutes=30),
    automation=AutoPilot([Goal("ndcg@10"), Goal("cost_per_sample", "min")]),
)
results.best()
```

No API key or GPU? `tunely demo` runs a simulated sweep of 64 setups (sampled from 162 options) you can watch
and steer in the dashboard. In a notebook, start a run with `background=True` and call
`tunely.notebook.panel(exp)` for a live leaderboard with Stop / Resume / Clone / Delete buttons.

## What it does

| | |
|---|---|
| **Multi-config spec** | `GridSearch` / `RandomSearch` over nested dicts. Hundreds of configs take a few lines. |
| **RAG evals** (`run_evals`) | Chunking (LangChain splitters), BM25 + FAISS dense + hybrid fusion, cross-encoder rerankers, any LLM through LiteLLM or an open model on your own GPU (`local/<model>`, vLLM or Transformers), LLM-as-judge. Retrieval metrics (nDCG, recall, MRR) come from the answer key; add your own prompt and scores with `prompt_fn` / `metric_fn`. |
| **Your LangChain app** (`run_langchain`) | Keep your chain or agent; Tunely builds every version from a config, compares them on your questions, captures retrieved documents through callbacks, and meters every LLM call against your spend limit before it is sent. |
| **Fine-tuning** (`run_fit`) | SFT, DPO and GRPO with LoRA through Hugging Face TRL + PEFT. |
| **Hyperparallel engine** | The data is split into chunks, and every config runs chunk 1 before any config runs chunk 2. On a GPU, configs take turns: one base model stays loaded, each config has its own LoRA adapter inside it, and optimizer state follows each run. With several GPUs, Ray runs one worker per GPU. |
| **Shared work** | Chunking, indexes, embedding and reranker models, base models and tokenizers are built once per experiment and reused by every config that needs them. Reuse is counted and shown. |
| **Interactive Control** | Stop, resume, clone-with-changes or warm-start any run from the dashboard, the in-notebook panel, or code. Each op takes effect within a second. |
| **Automation agent** | Ranked goals, CI-based stopping of clear losers, exploration around winners, an optional target, and a reason for every decision in the audit log. Hard time and spend limits are enforced below the agent. |
| **Dashboard and tracking** | Live leaderboard with 95% ranges, an IC Ops panel, a Pareto view that re-ranks without re-running, the audit log and shared-work stats. Every run is mirrored to MLflow. |

## How the limits are guaranteed

Every paid action reserves its worst-case cost before it runs. For an LLM call that is a deliberately high
prompt-token estimate plus `max_tokens` at list price; for a GPU chunk it is the projected time at your
hourly rate. If the reservation doesn't fit, the action never starts. Afterwards the reservation is settled
at the real cost. No chunk starts unless its projected time fits in the time left, and running chunks are
cut at the deadline. Models without a known price are refused under a spend limit until you give
`"pricing"`.

## Tutorials (free Colab)

| Notebook | What it shows |
|---|---|
| [01 RAG on FiQA](notebooks/01_rag_fiqa.ipynb) | 100+ RAG pipelines, live steering, agent, Pareto view (CPU) |
| [02 SFT](notebooks/02_sft.ipynb) | 4 LoRA configs sharing one T4 (about 5 minutes) |
| [03 DPO](notebooks/03_dpo.ipynb) | Preference tuning, warm start from SFT |
| [04 GRPO on GSM8K](notebooks/04_grpo_gsm8k.ipynb) | RL with verifiable rewards on maths problems |
| [05 Local model on a GPU](notebooks/05_local_model_gpu.ipynb) | RAG with Qwen2.5-0.5B on the Colab GPU, own prompt and metric, $0 |
| [06 Your LangChain app](notebooks/06_langchain.ipynb) | 16 versions of a LangChain RAG chain on FiQA, live panel, spend limit |

`tunely init` copies all six into a local folder.

## Speed

`python benchmarks/speed.py` compares Tunely with running configs one by one. In a simulated RAG sweep
(40 configs, 160 questions, 10 ms per API call, 0.5 s index builds) Tunely picked a winner **~21× faster**.
The gain comes from three things: parallel API calls, building each index once instead of once per config,
and stopping clear losers early (30 of 40 were stopped). See [docs/benchmark.md](docs/benchmark.md) for
how to reproduce it and what it does and does not measure.

## Architecture

```
notebook ─► Experiment API ─► Engine (in the notebook process)
                               ├─ config builder (GridSearch / RandomSearch)
                               ├─ data chunker
                               ├─ shared-work cache
                               ├─ chunk scheduler ─► WorkerPool (threads | Ray, one actor per GPU)
                               │                     └─ RagWorker / FitWorker / your Worker
                               ├─ online aggregation (running means, 95% ranges)
                               └─ controller: IC Ops queue + AutoPilot + budget guard
                                        │
                     SQLite (~/.tunely/tunely.db) ◄──► tunely start: FastAPI + React dashboard
                                        │
                                     MLflow
```

The engine runs where your code is, so datasets and metric functions never need to be serialised. The
server only reads state and queues IC Ops commands, so either side can restart on its own.

## Project layout

```
src/tunely/              Python package (public API in __init__.py)
├── core/                engine, scheduler, agent, budget, metrics, search spaces
├── storage/             SQLite state and MLflow tracking
├── runtime/             multi-GPU Ray pool, simulated worker
├── rag/  fit/  integrations/             RAG, fine-tuning and LangChain workers
├── cli.py  notebook.py  demo.py  settings.py
└── server/              FastAPI server
    ├── app.py           builds the app (no endpoints here)
    ├── asgi.py          entry point for uvicorn in production
    ├── config.py        settings from environment variables
    ├── deps.py          shared dependencies (store, experiment lookup)
    ├── schemas.py       request bodies
    ├── services.py      logic behind the endpoints
    └── routers/         health, experiments, ops, insights, dashboard
frontend/dashboard/      React dashboard (built into src/tunely/server/static)
frontend/website/        landing page
deploy/                  Docker, nginx and VPS deployment
docs/  notebooks/  tests/  benchmarks/
```

New to the code? Read the [developer guide](docs/development.md).

## Run with Docker

```bash
cp deploy/.env.example deploy/.env      # set DASHBOARD_PASSWORD
docker compose -f deploy/docker-compose.yml up -d --build
```

Website on port 80, dashboard on port 8851. See [deploy/README.md](deploy/README.md) for the demo,
running your own experiments in containers, and deploying to a VPS.

**Setting it up on the shared machine?** Follow [INSTALL.md](INSTALL.md): step-by-step install for Linux and
Windows, daily operation, backups and ownership.

**Publishing a new version to PyPI?** Follow [docs/releasing.md](docs/releasing.md).

## Development

```bash
python -m venv .venv && .venv/Scripts/pip install -e ".[dev,rag,tracking]"   # Windows (bin/ on Linux/macOS)
pytest
cd frontend/dashboard && npm install && npm run build   # builds into src/tunely/server/static
mkdocs serve                                      # docs
```

Apache 2.0.
