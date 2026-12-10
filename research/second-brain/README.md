# Second brain (research, not for merge, no engine number)

A small decision model under the LLM (living-agent spec, design D5, hypothesis H5): trained on the big model's
logged choices, it takes routine acts so the LLM speaks and makes the rare big choices.

    # 1. rows: replay a logged world at its own engine commit; every mind call with its prompt and view
    PYTHONPATH=<worktree of the log's engine> python3 research/second-brain/capture.py LOG/events.jsonl data/RUN.jsonl
    # 2. the rule mind's pick on the same views (baseline)
    PYTHONPATH=<same worktree> python3 research/second-brain/stub_acts.py data/RUN.jsonl out/stub-RUN.json
    # 3. train on one seed's worlds, score on the other's (needs numpy, scipy, scikit-learn)
    python3 research/second-brain/policy.py data out/policy.json
    # 4. the ceiling: the big model asked again with fresh seeds (hosted, OPENROUTER_API_KEY)
    PYTHONPATH=. python3 research/second-brain/reask.py data out/reask-32b.jsonl 300 qwen/qwen3-32b 1001 1002
    python3 research/second-brain/ceiling.py data out/reask-32b.jsonl out/reask-14b.jsonl out/ceiling.json

Runs are named `r<engine>-s<seed>`; policy.py splits by seed, never by row (worlds of one seed share early prompts
across engines). Data, outputs and the read: `results/raw/second-brain/` in the shared folder.
