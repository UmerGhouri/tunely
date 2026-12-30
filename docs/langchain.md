# LangChain apps

Already built your RAG app or agent with LangChain? Keep it. Give Tunely a function that builds your
chain from a config, and Tunely compares every version side by side: same chunked, interleaved runs,
running estimates with ranges, Interactive Control, automation agent and hard time and spend limits as
the built-in RAG pipeline.

```bash
pip install "tunely-ai[langchain] @ git+https://github.com/ayeshashafqat-netizen/tunely"
```

## Example

```python
from tunely import Experiment, GridSearch, Budget, AutoPilot, Goal
from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough

PROMPTS = {
    "plain": "Answer using the context.\n\n{context}",
    "strict": "Answer only from the context. If it is not there, say you don't know.\n\n{context}",
}

def build(config, shared):
    # Built once per chunk size and reused by every config with that chunk size.
    store = shared("vector_store", config["chunk_size"], lambda: make_vector_store(config["chunk_size"]))
    retriever = store.as_retriever(search_kwargs={"k": config["top_k"]})
    prompt = ChatPromptTemplate.from_messages([("system", PROMPTS[config["prompt"]]), ("human", "{question}")])
    llm = ChatAnthropic(model=config["model"], max_tokens=512)
    to_text = RunnableLambda(lambda docs: "\n\n".join(d.page_content for d in docs))
    return {"context": retriever | to_text, "question": RunnablePassthrough()} | prompt | llm | StrOutputParser()

configs = GridSearch({
    "chunk_size": [256, 512],
    "top_k": [3, 6],
    "prompt": ["plain", "strict"],
    "model": ["claude-haiku-5-5", "claude-sonnet-5-5"],
})                                                          # 16 versions of your chain

data = [
    {"question": "How long is the warranty?", "answer": "Two years from delivery.", "relevant": ["policy-12"]},
    # ...
]

exp = Experiment("support-bot")
handle = exp.run_langchain(
    configs, build, data, num_chunks=4,
    pricing={"claude-haiku-5-5": {"input": 0.10, "output": 0.50},
             "claude-sonnet-5-5": {"input": 2.00, "output": 10.00}},
    budget=Budget(max_cost_usd=5, max_minutes=20),
    automation=AutoPilot([Goal("answer_f1"), Goal("cost_per_sample", "min")]),
    background=True,
)
import tunely.notebook as tn
tn.panel(exp)                     # live leaderboard + Stop / Resume / Clone / Delete
results = handle.wait()
results.best()["config"]
```

Clones from the panel or `exp.clone(run_id, {"top_k": 8})` call `build` with the changed config, so
anything your `build` reads from the config can be tuned live.

## What you provide

| Argument | What it is |
|---|---|
| `build(config)` or `build(config, shared)` | Returns a LangChain Runnable (a chain, an agent, a graph: anything with `.invoke`). Called once per config. |
| `shared(stage, key, builder)` | Builds an expensive piece (vector store, index, model) once for every config that asks for the same `stage` and `key`. Listed under *Shared work*. |
| `data` | A `RagDataset`, a list of question strings, or a list of dicts with `question` and optional `answer` (reference), `relevant` (document ids) and `id`. |
| `input_key` / `input_fn` | How a question is passed in. Default: the question string. `input_key="input"` passes `{"input": question}` (e.g. `create_retrieval_chain`). `input_fn(question, config)` for anything else. |
| `output_fn` | How to read the answer when the default can't: return `answer` or `(answer, documents)`. The default understands strings, messages, and dicts with `answer` / `output` / `result` / `text`. |
| `pricing` | USD per 1M tokens, per model name (`{"claude-haiku-5-5": {"input": ..., "output": ...}}`) or one price for all (`{"input": ..., "output": ...}`). Without it, LiteLLM's price table is used. |
| `judge` | Optional LLM grader through Tunely, e.g. `{"model": "anthropic/claude-sonnet-5-5", "pricing": {...}}`. Adds `judge_correct`. |
| `metric_fn` | `metric_fn(question, answer, reference, documents, config, output) -> {name: number}`. |
| `errors` | `"raise"` (default) marks the run failed on the first exception; `"record"` counts failures in `error_rate` and keeps going. |
| `concurrency`, `question_concurrency` | Versions running at the same time, and questions in flight per version. |

## Metrics

| Metric | When |
|---|---|
| `answer_f1` | The question has a reference answer |
| `judge_correct` | `judge=` is set and there is a reference answer |
| `recall@5`, `recall@10`, `ndcg@10`, `mrr@10` | The question lists `relevant` ids and your documents carry ids (`metadata["id"]`, or `Document.id`; change the key with `doc_id_key=`) |
| `docs_retrieved`, `llm_calls`, `latency_s` | Always |
| `error_rate` | With `errors="record"` |
| `cost_per_sample`, `seconds_per_sample` | Always (added by the engine) |

Retrieved documents are captured from your retrievers through LangChain callbacks, so plain LCEL chains
need no changes. If your chain returns them (`context` / `source_documents` in a dict output), those are
used instead.

## How spend limits work with your chain

Tunely attaches a callback to every question. Before each chat-model or LLM call your chain makes, it
reserves the call's worst-case cost: a deliberately high estimate of the prompt tokens plus the model's
`max_tokens` (or `default_max_tokens=4096` if the model sets none, so set `max_tokens` on your models to
keep reservations tight). If the reservation does not fit the spend limit, the call is stopped before it
is sent. Afterwards the reservation is settled at the token usage the provider reported. If a model
reports no usage, the worst case is charged.

Under a spend limit, a model with no known price is refused until you add it to `pricing`. What is *not*
metered: calls LangChain does not report as LLM calls, such as embedding API calls while building a
vector store, and tools that spend money on their own. Leave a margin for those, or build vector stores
before the experiment.

[Tutorial 6](https://github.com/ayeshashafqat-netizen/tunely/blob/main/notebooks/06_langchain.ipynb)
runs this end to end on FiQA in Colab.
