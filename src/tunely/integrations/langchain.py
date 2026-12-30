"""Compare many versions of **your own LangChain app** with Tunely.

You keep your chain. You give Tunely a function that builds it from a config; Tunely builds every
version, runs them side by side on chunks of your questions, scores them with running estimates and
ranges, stops clear losers, and never passes your time and spend limits.

    from tunely import Experiment, GridSearch, Budget, AutoPilot, Goal

    def build(config, shared):
        # expensive pieces are built once and reused by every config that asks for the same key
        store = shared("vector_store", config["chunk_size"], lambda: make_store(config["chunk_size"]))
        retriever = store.as_retriever(search_kwargs={"k": config["top_k"]})
        llm = ChatAnthropic(model=config["model"], max_tokens=512)
        return make_rag_chain(retriever, llm, config["prompt"])      # any Runnable

    configs = GridSearch({"chunk_size": [256, 512], "top_k": [3, 5, 8],
                          "model": ["claude-haiku-5-5", "claude-sonnet-5-5"], "prompt": [P1, P2]})
    data = [{"question": "...", "answer": "...", "relevant": ["doc-7"]}, ...]   # or a RagDataset

    results = Experiment("my-chain").run_langchain(
        configs, build, data, num_chunks=4,
        pricing={"claude-haiku-5-5": {"input": 0.10, "output": 0.50},
                 "claude-sonnet-5-5": {"input": 2.00, "output": 10.00}},
        budget=Budget(max_cost_usd=5, max_minutes=20),
        automation=AutoPilot([Goal("answer_f1"), Goal("cost_per_sample", "min")]))

**Input.** By default each question is passed to ``chain.invoke`` as a plain string. Use
``input_key="input"`` to pass ``{"input": question}`` (e.g. ``create_retrieval_chain``), or
``input_fn(question, config) -> chain input`` for anything else.

**Output.** A string, a message (its text is used) or a dict (``answer`` / ``output`` / ``result`` /
``text``) is understood. Retrieved documents are captured from your retriever automatically (and from
``context`` / ``source_documents`` in a dict output). For anything else pass
``output_fn(output) -> answer`` or ``-> (answer, documents)``.

**Metrics per question:** ``answer_f1`` (with a reference answer), ``judge_correct`` (with
``judge={"model": ...}``), ``recall@5``, ``recall@10``, ``ndcg@10``, ``mrr@10`` (when the data lists
relevant document ids and your documents carry ids in ``metadata["id"]`` or ``Document.id``),
``docs_retrieved``, ``llm_calls``, ``latency_s``, plus anything ``metric_fn`` returns. Tunely adds
``cost_per_sample`` and ``seconds_per_sample``.

**Spend limits.** Every chat-model / LLM call your chain makes is metered through LangChain callbacks:
before the call starts, its worst-case cost (a deliberately high prompt-token estimate plus the model's
``max_tokens``, or ``default_max_tokens`` if it has none) is reserved, and the call is refused if that
does not fit; afterwards the reservation is settled at the reported token usage. If a model reports no
usage, the worst case is charged. Prices come from ``pricing`` or LiteLLM's price table; under a spend
limit a model with no known price is refused. Calls that LangChain does not report as LLM calls (for
example embedding API calls) are not metered.
"""

from __future__ import annotations

import inspect
import logging
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

from ..core.budget import BudgetExhausted
from ..core.worker import ChunkResult, TaskCancelled, TaskContext, Worker
from ..rag.data import Query, RagDataset
from ..rag.scoring import JUDGE_PROMPT, mrr_at, ndcg_at, recall_at, token_f1

log = logging.getLogger("tunely")

BuildFn = Callable[..., Any]
ANSWER_KEYS = ("answer", "output", "result", "text", "response", "content")
DOC_KEYS = ("context", "source_documents", "documents", "docs")


# --------------------------------------------------------------------------- data


def to_queries(data: Any) -> list[Query]:
    """A ``RagDataset``, a list of strings, or a list of dicts -> ``Query`` objects.

    Dict keys: ``question`` (or ``query`` / ``input`` / ``text``), optional ``answer`` (or
    ``reference`` / ``ground_truth``), optional ``relevant`` (list of document ids, or
    ``{id: grade}``), optional ``id``.
    """
    if isinstance(data, RagDataset):
        return list(data.queries)
    out: list[Query] = []
    for i, item in enumerate(data):
        if isinstance(item, Query):
            out.append(item)
        elif isinstance(item, str):
            out.append(Query(id=str(i), text=item))
        elif isinstance(item, dict):
            text = next((item[k] for k in ("question", "query", "input", "text") if item.get(k)), None)
            if text is None:
                raise ValueError(f"item {i} has no 'question' (or 'query' / 'input' / 'text') key: {item!r}")
            answer = next((item[k] for k in ("answer", "reference", "ground_truth") if item.get(k)), None)
            rel = item.get("relevant") or {}
            if not isinstance(rel, dict):
                rel = {str(d): 1.0 for d in rel}
            out.append(Query(id=str(item.get("id", i)), text=str(text), answer=answer,
                             relevant={str(k): float(v) for k, v in rel.items()}))
        else:
            raise TypeError(f"item {i}: expected a string or a dict, got {type(item).__name__}")
    if not out:
        raise ValueError("no questions to evaluate")
    return out


# --------------------------------------------------------------------------- output parsing


def message_text(msg: Any) -> str:
    """Text of a LangChain message (handles content blocks)."""
    text = getattr(msg, "text", None)
    if isinstance(text, str):  # langchain-core >= 1.0: a property
        return str(text)
    if callable(text):  # langchain-core < 1.0: a method
        text = text()
        if isinstance(text, str):
            return text
    content = getattr(msg, "content", msg)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content)


def _is_document(x: Any) -> bool:
    return hasattr(x, "page_content") and hasattr(x, "metadata")


def default_output(output: Any) -> tuple[str, list | None]:
    """``(answer, documents or None)`` from what a chain returned."""
    if isinstance(output, str):
        return output, None
    if isinstance(output, dict):
        answer = next((output[k] for k in ANSWER_KEYS if k in output), None)
        docs = next((output[k] for k in DOC_KEYS if isinstance(output.get(k), list)), None)
        if docs is not None and not all(_is_document(d) for d in docs):
            docs = None
        if answer is None:
            raise ValueError(f"cannot find the answer in the chain's output keys {sorted(output)}; "
                             "pass output_fn=lambda out: out['<your key>']")
        return (answer if isinstance(answer, str) else message_text(answer)), docs
    if hasattr(output, "content"):
        return message_text(output), None
    raise ValueError(f"cannot read an answer from a {type(output).__name__}; pass output_fn=")


def doc_id(doc: Any, key: str) -> str | None:
    meta = getattr(doc, "metadata", None) or {}
    value = meta.get(key)
    if value is None:
        value = getattr(doc, "id", None)
    return None if value is None else str(value)


# --------------------------------------------------------------------------- pricing


def _known_price(model: str) -> tuple[float, float] | None:
    try:
        import litellm

        info = litellm.get_model_info(model)
        return float(info.get("input_cost_per_token") or 0.0), float(info.get("output_cost_per_token") or 0.0)
    except Exception:  # noqa: BLE001 — not installed, or the model is unknown to it
        return None


class Prices:
    """USD per token for each model name LangChain reports."""

    def __init__(self, pricing: dict | None):
        pricing = pricing or {}
        if pricing and set(pricing) <= {"input", "output"}:
            self.default: dict | None = pricing
            self.by_model: dict = {}
        else:
            self.default = pricing.get("*")
            self.by_model = {k: v for k, v in pricing.items() if k != "*"}
        self._warned: set[str] = set()
        self._lock = threading.Lock()

    def get(self, model: str, spend_limited: bool) -> tuple[float, float]:
        p = self.by_model.get(model)
        if p is None:
            for name, value in self.by_model.items():  # "claude-haiku-5-5" also matches "anthropic/claude-haiku-5-5"
                if model.endswith(name) or name.endswith(model):
                    p = value
                    break
        if p is None:
            p = self.default
        if p is not None:
            return float(p.get("input", 0)) / 1e6, float(p.get("output", 0)) / 1e6
        known = _known_price(model) if model else None
        if known is not None:
            return known
        if spend_limited:
            raise BudgetExhausted(
                f"no price known for model {model or '(unnamed)'!r}, so the spend limit cannot be enforced; "
                f"pass pricing={{{model!r}: {{'input': <$ per 1M tokens>, 'output': <$ per 1M tokens>}}}}")
        with self._lock:
            if model not in self._warned:
                self._warned.add(model)
                log.warning("no price known for model %r; its calls are counted as $0", model)
        return 0.0, 0.0


# --------------------------------------------------------------------------- callbacks


def _handler_class():
    from langchain_core.callbacks import BaseCallbackHandler

    class TunelyCallbacks(BaseCallbackHandler):
        """Meters every LLM call of one question and records what the retrievers returned."""

        raise_error = True  # a refused reservation must stop the call

        def __init__(self, ctx: TaskContext, prices: Prices, default_max_tokens: int):
            self.ctx = ctx
            self.prices = prices
            self.default_max_tokens = default_max_tokens
            self.spend_limited = ctx.budget.money_left() is not None
            self.calls: dict[UUID, tuple[Any, float, float, float]] = {}
            self.documents: list = []
            self.llm_calls = 0
            self.lock = threading.Lock()

        # ---- reservations
        def _start(self, run_id: UUID, texts: list[str], kwargs: dict) -> None:
            self.ctx.check()
            params = kwargs.get("invocation_params") or {}
            meta = kwargs.get("metadata") or {}
            model = str(meta.get("ls_model_name") or params.get("model") or params.get("model_name")
                        or params.get("model_id") or "")
            in_price, out_price = self.prices.get(model, self.spend_limited)
            max_tokens = (params.get("max_tokens") or params.get("max_completion_tokens")
                          or params.get("max_output_tokens") or params.get("num_predict")
                          or meta.get("ls_max_tokens") or self.default_max_tokens)
            prompt_bound = int((sum(len(t) for t in texts) // 3 + 1) * 1.1) + 64
            worst = prompt_bound * in_price + int(max_tokens) * out_price
            reservation = self.ctx.budget.reserve(worst)
            with self.lock:
                self.calls[run_id] = (reservation, in_price, out_price, worst)
                self.llm_calls += 1

        def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
            texts = [message_text(m) for batch in messages for m in batch]
            self._start(run_id, texts, kwargs)

        def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
            self._start(run_id, list(prompts), kwargs)

        def on_llm_end(self, response, *, run_id, **kwargs):
            with self.lock:
                call = self.calls.pop(run_id, None)
            if call is None:
                return
            reservation, in_price, out_price, worst = call
            pt = ct = 0
            reported = False
            for gens in response.generations:
                for g in gens:
                    usage = getattr(getattr(g, "message", None), "usage_metadata", None)
                    if usage:
                        pt += int(usage.get("input_tokens") or 0)
                        ct += int(usage.get("output_tokens") or 0)
                        reported = True
            if not reported:
                usage = (response.llm_output or {}).get("token_usage") or (response.llm_output or {}).get("usage")
                if usage:
                    pt = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
                    ct = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
                    reported = True
            cost = pt * in_price + ct * out_price if reported else worst
            self.ctx.budget.settle(reservation, cost)

        def on_llm_error(self, error, *, run_id, **kwargs):
            with self.lock:
                call = self.calls.pop(run_id, None)
            if call is not None:
                self.ctx.budget.settle(call[0], 0.0)

        def release(self) -> None:
            """Release reservations of calls that never reported back."""
            with self.lock:
                pending, self.calls = list(self.calls.values()), {}
            for reservation, *_ in pending:
                self.ctx.budget.settle(reservation, 0.0)

        # ---- retrieval
        def on_retriever_end(self, documents, *, run_id, **kwargs):
            with self.lock:
                self.documents.extend(documents)

    return TunelyCallbacks


# --------------------------------------------------------------------------- worker


class LangChainWorker(Worker):
    """Runs a LangChain Runnable built by ``build(config)`` or ``build(config, shared)``."""

    name = "langchain"

    def __init__(self, build: BuildFn, *, input_key: str | None = None,
                 input_fn: Callable[[str, dict], Any] | None = None,
                 output_fn: Callable[[Any], Any] | None = None, pricing: dict | None = None,
                 judge: dict | None = None, metric_fn: Callable[..., dict] | None = None,
                 question_concurrency: int = 8, configs_in_parallel: int = 4, default_max_tokens: int = 4096,
                 doc_id_key: str = "id", eval_ks: tuple[int, ...] = (5, 10), errors: str = "raise"):
        if errors not in ("raise", "record"):
            raise ValueError("errors must be 'raise' or 'record'")
        if input_key and input_fn:
            raise ValueError("pass input_key or input_fn, not both")
        self.build = build
        self._build_takes_shared = len(inspect.signature(build).parameters) >= 2
        self.input_key = input_key
        self.input_fn = input_fn
        self.output_fn = output_fn
        self.prices = Prices(pricing)
        self.judge = judge
        self.metric_fn = metric_fn
        self.question_concurrency = max(1, question_concurrency)
        self.max_parallel = max(1, configs_in_parallel)
        self.default_max_tokens = default_max_tokens
        self.doc_id_key = doc_id_key
        self.eval_ks = eval_ks
        self.errors = errors
        self._chains: dict[int, Any] = {}
        self._lock = threading.Lock()
        self._pool: ThreadPoolExecutor | None = None
        self._llm = None

    # ---- lifecycle
    def setup(self, experiment_id, cache):
        self._pool = ThreadPoolExecutor(max_workers=self.question_concurrency * self.max_parallel,
                                        thread_name_prefix="tunely-langchain")

    def teardown(self):
        if self._pool:
            self._pool.shutdown(wait=False, cancel_futures=True)

    def release_run(self, run_id, final):
        if final:
            with self._lock:
                self._chains.pop(run_id, None)

    def _chain(self, ctx: TaskContext):
        with self._lock:
            chain = self._chains.get(ctx.run_id)
        if chain is not None:
            return chain

        def shared(stage: str, key: Any, builder: Callable[[], Any], description: str | None = None):
            return ctx.cache.get_or_build(stage, key, builder, description=description)

        chain = self.build(ctx.config, shared) if self._build_takes_shared else self.build(ctx.config)
        if not hasattr(chain, "invoke"):
            raise TypeError(f"build() must return a LangChain Runnable (something with .invoke), "
                            f"got {type(chain).__name__}")
        with self._lock:
            self._chains[ctx.run_id] = chain
        return chain

    # ---- one question
    def _input(self, q: Query, config: dict) -> Any:
        if self.input_fn:
            return self.input_fn(q.text, config)
        if self.input_key:
            return {self.input_key: q.text}
        return q.text

    def _parse(self, output: Any) -> tuple[str, list | None]:
        if self.output_fn is None:
            return default_output(output)
        got = self.output_fn(output)
        if isinstance(got, tuple):
            answer, docs = got
        else:
            answer, docs = got, None
        return (answer if isinstance(answer, str) else message_text(answer)), docs

    def _judge(self, ctx: TaskContext, q: Query, answer: str) -> float:
        from ..rag.llm import LLMClient

        if self._llm is None:
            self._llm = LLMClient()
        msg = JUDGE_PROMPT.format(question=q.text, reference=q.answer, answer=answer)
        out = self._llm.complete(ctx.budget, self.judge["model"], [{"role": "user", "content": msg}],
                                 max_tokens=int(self.judge.get("max_tokens", 1024)),
                                 temperature=self.judge.get("temperature"), pricing=self.judge.get("pricing"))
        words = out.text.strip().lower().split()
        clean = [w.strip(".!*'\"") for w in words]
        return 1.0 if clean and (clean[-1] == "yes" or clean[0] == "yes") else 0.0

    def _one(self, ctx: TaskContext, chain, q: Query, handler_cls) -> dict[str, float]:
        ctx.check()
        handler = handler_cls(ctx, self.prices, self.default_max_tokens)
        t0 = time.perf_counter()
        m: dict[str, float] = {}
        try:
            output = chain.invoke(self._input(q, ctx.config),
                                  config={"callbacks": [handler], "run_name": f"tunely-run-{ctx.run_id}",
                                          "metadata": {"tunely_run_id": ctx.run_id, "tunely_question": q.id}})
            answer, docs = self._parse(output)
            failed = False
        except (TaskCancelled, BudgetExhausted):
            raise
        except Exception:
            if self.errors == "raise":
                raise
            log.exception("run #%s, question %s failed", ctx.run_id, q.id)
            answer, docs, failed = "", None, True
        finally:
            handler.release()
        m["latency_s"] = time.perf_counter() - t0
        if self.errors == "record":
            m["error_rate"] = 1.0 if failed else 0.0
        if docs is None:
            docs = handler.documents
        m["docs_retrieved"] = float(len(docs))
        m["llm_calls"] = float(handler.llm_calls)
        if q.answer:
            m["answer_f1"] = 0.0 if failed else token_f1(answer, q.answer)
        if q.relevant:
            ids, seen = [], set()
            for d in docs:
                i = doc_id(d, self.doc_id_key)
                if i is not None and i not in seen:
                    seen.add(i)
                    ids.append(i)
            if ids or failed:
                for k in self.eval_ks:
                    m[f"recall@{k}"] = recall_at(ids, q.relevant, k)
                m["ndcg@10"] = ndcg_at(ids, q.relevant, 10)
                m["mrr@10"] = mrr_at(ids, q.relevant, 10)
        if self.judge and q.answer:
            m["judge_correct"] = 0.0 if failed else self._judge(ctx, q, answer)
        if self.metric_fn and not failed:
            extra = self.metric_fn(question=q.text, answer=answer, reference=q.answer, documents=docs,
                                   config=ctx.config, output=output)
            for k, v in (extra or {}).items():
                try:
                    m[k] = float(v)
                except (TypeError, ValueError) as exc:
                    raise TypeError(f"metric_fn must return one number per score for each question; "
                                    f"{k!r} was {type(v).__name__}") from exc
        return m

    def run_chunk(self, ctx: TaskContext) -> ChunkResult:
        handler_cls = _handler_class()
        chain = self._chain(ctx)
        pool = self._pool or ThreadPoolExecutor(max_workers=self.question_concurrency)
        questions: Sequence[Query] = list(ctx.chunk.data)
        futures = [pool.submit(self._one, ctx, chain, q, handler_cls) for q in questions]
        rows = []
        try:
            for f in futures:
                rows.append(f.result())
        except BaseException:
            for f in futures:
                f.cancel()
            raise
        values: dict[str, list[float]] = {}
        for row in rows:
            for k, v in row.items():
                values.setdefault(k, []).append(v)
        return ChunkResult(values=values, samples=len(rows))
