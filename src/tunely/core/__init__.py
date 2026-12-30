"""The experiment engine: everything that decides what runs, when, and what it costs.

    spec.py        GridSearch / RandomSearch: turn a search space into configs
    experiment.py  Experiment: the user-facing API (run_evals, run_fit, stop, clone, results)
    engine.py      Engine: chunk scheduler + controller loop; WorkerPool / LocalPool
    worker.py      Worker base class and the Chunk / TaskContext / ChunkResult types
    metrics.py     running estimates and confidence ranges per metric
    agent.py       AutoPilot: automatic stop / clone decisions, with reasons
    ranking.py     ranking runs by goals and the Pareto front
    budget.py      hard time and spend limits (reserve before spending)
    cache.py       shared work: build expensive artefacts once per experiment

Dependency direction: core may use ``tunely.storage``; nothing in core imports
``rag``, ``fit``, ``integrations`` or ``server`` at module level.
"""
