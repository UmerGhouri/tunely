"""The LangChain adapter, driven with a real LCEL pipeline (retriever -> prompt -> chat model -> parser).

The chat model is a stand-in that reports token usage the way real providers do, so spend metering,
reservations and retrieval capture are exercised exactly as they would be with a hosted model.
"""

import threading
from typing import Any

import pytest

pytest.importorskip("langchain_core")

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda, RunnablePassthrough

from tunely import Budget, Experiment, GridSearch
from tunely.integrations.langchain import Prices, default_output, to_queries
from tunely.rag.data import Query

TOPICS = ["solar panels", "tax returns", "index funds", "credit scores", "home insurance", "car loans",
          "retirement accounts", "stock splits", "mortgage rates", "budget apps", "crypto wallets", "bond yields"]
DOCS = [Document(page_content=f"{t} explained: the key fact about {t} is number {i}.", metadata={"id": f"d{i}"})
        for i, t in enumerate(TOPICS)]
DATA = [{"question": f"What is the key fact about {t}?", "answer": f"the key fact about {t} is number {i}",
         "relevant": [f"d{i}"]} for i, t in enumerate(TOPICS)]
CALLS: list[str] = []
CALLS_LOCK = threading.Lock()


class KeywordRetriever(BaseRetriever):
    k: int = 3
    good: bool = True

    def _get_relevant_documents(self, query: str, *, run_manager: CallbackManagerForRetrieverRun):
        words = set(query.lower().replace("?", "").split())
        scored = sorted(DOCS, key=lambda d: -len(words & set(d.page_content.lower().split())))
        if self.good:
            return scored[: self.k]
        # a bad retriever: with k=1 it misses the best match, with k>1 it ranks it last
        return [scored[1]] if self.k == 1 else scored[1: self.k] + scored[:1]


class FakeChat(BaseChatModel):
    """Answers with the first passage of its context; reports usage like a hosted model."""
    model: str = "fake-small"
    max_tokens: int = 64
    report_usage: bool = True

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        with CALLS_LOCK:
            CALLS.append(self.model)
        system = messages[0].content
        first = system.split("\n")[1] if "\n" in system else system
        text = first.split(": ", 1)[-1]
        prompt_tokens = sum(len(str(m.content).split()) for m in messages)
        usage = {"input_tokens": prompt_tokens, "output_tokens": len(text.split()),
                 "total_tokens": prompt_tokens + len(text.split())}
        msg = AIMessage(content=text, usage_metadata=usage if self.report_usage else None)
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def _get_ls_params(self, stop=None, **kwargs):
        params = super()._get_ls_params(stop=stop, **kwargs)
        params["ls_model_name"] = self.model
        params["ls_max_tokens"] = self.max_tokens
        return params


PROMPT = ChatPromptTemplate.from_messages([("system", "Answer from the context:\n{context}"), ("human", "{question}")])
PRICING = {"fake-small": {"input": 1.0, "output": 2.0}, "fake-big": {"input": 10.0, "output": 20.0}}
BUILDS: list[Any] = []


def build(config, shared):
    docs_index = shared("keyword_index", "all-docs", lambda: BUILDS.append("index") or DOCS)
    assert docs_index is DOCS
    retriever = KeywordRetriever(k=config["k"], good=config["ranking"] == "good")
    llm = FakeChat(model=config["model"], report_usage=config.get("report_usage", True))
    fmt = RunnableLambda(lambda docs: "\n".join(d.page_content for d in docs))
    return {"context": retriever | fmt, "question": RunnablePassthrough()} | PROMPT | llm | StrOutputParser()


@pytest.fixture(autouse=True)
def _reset():
    CALLS.clear()
    BUILDS.clear()


def test_compares_versions_of_a_real_chain(store):
    configs = GridSearch({"k": [1, 3], "ranking": ["good", "bad"], "model": ["fake-small", "fake-big"]})
    exp = Experiment("lc", tracking=None, store=store, verbose=False)
    res = exp.run_langchain(configs, build, DATA, num_chunks=3, pricing=PRICING,
                            budget=Budget(max_cost_usd=1.0))
    assert res.status == "completed"
    runs = res.runs()
    assert len(runs) == 8 and all(r["chunks_done"] == 3 for r in runs)
    est = {r["id"]: r["estimates"] for r in runs}
    for e in est.values():
        for metric in ("answer_f1", "recall@5", "ndcg@10", "mrr@10", "llm_calls", "docs_retrieved", "latency_s",
                       "cost_per_sample"):
            assert metric in e, metric
        assert e["llm_calls"]["mean"] == 1.0
    by_cfg = {(r["config"]["k"], r["config"]["ranking"], r["config"]["model"]): est[r["id"]] for r in runs}
    assert by_cfg[(1, "good", "fake-small")]["answer_f1"]["mean"] == pytest.approx(1.0)
    assert by_cfg[(1, "bad", "fake-small")]["recall@5"]["mean"] == 0.0     # the right doc was never retrieved
    assert by_cfg[(3, "bad", "fake-small")]["recall@5"]["mean"] == 1.0     # retrieved, but ranked last
    assert by_cfg[(3, "bad", "fake-small")]["mrr@10"]["mean"] == pytest.approx(1 / 3)
    # the big model costs 10x the small one for the same tokens
    small = by_cfg[(1, "good", "fake-small")]["cost_per_sample"]["mean"]
    big = by_cfg[(1, "good", "fake-big")]["cost_per_sample"]["mean"]
    assert small > 0 and big == pytest.approx(10 * small)
    assert res.experiment["spent_usd"] <= 1.0
    assert res.best([{"metric": "answer_f1"}, {"metric": "cost_per_sample", "direction": "min"}])["config"] == \
        {"k": 1, "ranking": "good", "model": "fake-small"}
    assert BUILDS == ["index"]                                   # shared() built once for all 8 configs
    assert any(w["stage"] == "keyword_index" for w in res.shared_work())


def test_spend_limit_refuses_calls_before_they_happen(store):
    exp = Experiment("lc-budget", tracking=None, store=store, verbose=False)
    limit = 0.0006
    res = exp.run_langchain({"k": 3, "ranking": "good", "model": "fake-big"}, build, DATA * 4, num_chunks=4,
                            pricing=PRICING, question_concurrency=4, budget=Budget(max_cost_usd=limit))
    assert res.experiment["spent_usd"] <= limit + 1e-12
    assert res.status == "budget_exhausted"
    assert len(CALLS) < len(DATA) * 4                            # later calls never reached the model
    assert any(a["action"] == "budget_block" for a in res.audit_log())


def test_unpriced_model_is_refused_under_a_spend_limit(store):
    exp = Experiment("lc-unpriced", tracking=None, store=store, verbose=False)
    res = exp.run_langchain({"k": 1, "ranking": "good", "model": "mystery-model-x"}, build, DATA, num_chunks=2,
                            budget=Budget(max_cost_usd=1.0))
    assert CALLS == []
    assert "no price known" in " ".join(a["reason"] for a in res.audit_log())


def test_model_without_usage_is_charged_its_worst_case(store):
    exp = Experiment("lc-nousage", tracking=None, store=store, verbose=False)
    cfg = {"k": 1, "ranking": "good", "model": "fake-small"}
    with_usage = exp.run_langchain(cfg, build, DATA, num_chunks=1, pricing=PRICING, budget=Budget(max_cost_usd=1))
    exp2 = Experiment("lc-nousage-2", tracking=None, store=store, verbose=False)
    without = exp2.run_langchain({**cfg, "report_usage": False}, build, DATA, num_chunks=1, pricing=PRICING,
                                 budget=Budget(max_cost_usd=1))
    assert without.experiment["spent_usd"] > with_usage.experiment["spent_usd"] > 0


def test_input_key_dict_output_and_metric_fn(store):
    def build_dict_chain(config):
        retriever = KeywordRetriever(k=2)

        def answer(inputs):
            docs = retriever.invoke(inputs["input"])
            return {"input": inputs["input"], "context": docs, "answer": docs[0].page_content.split(": ", 1)[-1]}

        return RunnableLambda(answer)

    seen = {}

    def metric_fn(question, answer, reference, documents, config, output):
        seen["keys"] = sorted(output)
        return {"mentions_number": float("number" in answer)}

    exp = Experiment("lc-dict", tracking=None, store=store, verbose=False)
    res = exp.run_langchain({"v": 1}, build_dict_chain, DATA, num_chunks=2, input_key="input", metric_fn=metric_fn)
    e = res.runs()[0]["estimates"]
    assert e["mentions_number"]["mean"] == 1.0 and e["answer_f1"]["mean"] == pytest.approx(1.0)
    assert e["docs_retrieved"]["mean"] == 2.0 and e["llm_calls"]["mean"] == 0.0
    assert seen["keys"] == ["answer", "context", "input"]


def test_errors_can_be_recorded_instead_of_failing_the_run(store):
    def flaky(config):
        return RunnableLambda(lambda q: (_ for _ in ()).throw(RuntimeError("boom")) if "solar" in q else "ok")

    exp = Experiment("lc-err", tracking=None, store=store, verbose=False)
    res = exp.run_langchain({"v": 1}, flaky, DATA, num_chunks=1, errors="record")
    assert res.runs()[0]["status"] == "completed"
    assert res.runs()[0]["estimates"]["error_rate"]["mean"] == pytest.approx(1 / len(DATA))
    exp2 = Experiment("lc-err-2", tracking=None, store=store, verbose=False)
    res2 = exp2.run_langchain({"v": 1}, flaky, DATA, num_chunks=1)
    assert res2.runs()[0]["status"] == "failed"


def test_helpers():
    qs = to_queries(["a?", {"question": "b?", "answer": "B", "relevant": ["x"], "id": "q2"}])
    assert qs[0] == Query(id="0", text="a?") and qs[1].relevant == {"x": 1.0} and qs[1].id == "q2"
    with pytest.raises(ValueError, match="question"):
        to_queries([{"prompt": "no question key"}])
    assert default_output(AIMessage(content=[{"type": "text", "text": "hi"}])) == ("hi", None)
    docs = [Document(page_content="p", metadata={"id": "1"})]
    assert default_output({"result": "r", "source_documents": docs}) == ("r", docs)
    with pytest.raises(ValueError, match="output_fn"):
        default_output({"weird": 1})
    p = Prices({"claude-haiku-5-5": {"input": 1, "output": 5}})
    assert p.get("anthropic/claude-haiku-5-5", True) == (1e-6, 5e-6)
    assert Prices({"input": 2, "output": 4}).get("anything", True) == (2e-6, 4e-6)


def test_build_must_return_a_runnable(store):
    exp = Experiment("lc-bad", tracking=None, store=store, verbose=False)
    res = exp.run_langchain({"v": 1}, lambda config: "not a chain", DATA, num_chunks=1)
    assert res.runs()[0]["status"] == "failed"
    assert "Runnable" in res.runs()[0]["error"]
