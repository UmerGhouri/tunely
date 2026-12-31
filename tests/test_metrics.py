import math
import random

from tunely.core.metrics import MetricStats, RunStats


def test_binary_uses_wilson_and_contains_mean():
    st = MetricStats()
    st.add([1, 0, 1, 1, 0, 1, 1, 1, 0, 1])
    e = st.estimate()
    assert e["mean"] == 0.7 and 0 <= e["lo"] < 0.7 < e["hi"] <= 1
    assert st.binary


def test_interval_shrinks_with_more_samples_and_covers_truth():
    rng = random.Random(0)
    covered = 0
    for trial in range(200):
        st = MetricStats()
        st.add(rng.gauss(0.5, 0.2) for _ in range(200))
        e = st.estimate()
        covered += e["lo"] <= 0.5 <= e["hi"]
    assert covered >= 180  # ~95% coverage


def test_finite_population_correction_collapses_at_full_pass():
    st = MetricStats()
    st.add([0.2, 0.4, 0.9, 0.5])
    e = st.estimate(population=4)
    assert math.isclose(e["lo"], e["mean"]) and math.isclose(e["hi"], e["mean"])
    wide = st.estimate(population=1000)
    assert wide["hi"] - wide["lo"] > 0.1


def test_merge_equals_add():
    a, b, c = MetricStats(), MetricStats(), MetricStats()
    a.add([1.0, 2.0])
    b.add([3.0])
    c.add([1.0, 2.0, 3.0])
    a.merge(b)
    assert a.estimate() == c.estimate()


def test_runstats_adds_cost_and_latency_objectives():
    rs = RunStats()
    rs.add_chunk({"acc": [1, 0]}, cost=0.02, seconds=4.0, samples=2)
    est = rs.estimates()
    assert est["cost_per_sample"]["mean"] == 0.01 and est["seconds_per_sample"]["mean"] == 2.0


def test_latest_metrics_replace_instead_of_pooling():
    """A fine-tuning eval re-measures the same held-out set each chunk: only the newest counts."""
    rs = RunStats()
    rs.add_chunk({"eval_acc": [0, 0, 0, 1], "train_loss": [2.0]}, 0.0, 1.0, 10, latest={"eval_acc"})
    rs.add_chunk({"eval_acc": [1, 1, 1, 0], "train_loss": [1.0]}, 0.0, 1.0, 10, latest={"eval_acc"})
    est = rs.estimates(population=20)
    assert est["eval_acc"]["mean"] == 0.75 and est["eval_acc"]["n"] == 4  # second chunk only
    assert est["train_loss"]["mean"] == 1.5                               # ordinary metrics still pool
    # no finite population correction: the training-set size says nothing about the eval set
    assert est["eval_acc"]["lo"] < 0.75 < est["eval_acc"]["hi"]


def test_latest_flag_survives_storage_round_trip():
    st = MetricStats(latest=True)
    st.add([1, 0])
    assert MetricStats.from_dict(st.to_dict()).latest
