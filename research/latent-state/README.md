# latent-state

A re-ask of one live play session of the living-agent layer (joon, 2026-12-10), to test ways of carrying state between
a villager's calls. The read is in the project files: `results/raw/living/latent-state/read.md`.

Two tools import the engine and take a checkout of the living research branch (`claude/project-thread-ma680f` at
`97e3232`, the code the play world ran) as `REPO_DIR`. The rest read only the files those two write.

    python3 rebuild.py REPO_DIR RUN_DIR calls.jsonl                 # every mind call's prompt, by replay, hash-checked
    python3 moments.py REPO_DIR calls.jsonl events.jsonl moments.json   # the spoken calls of the session, in order
    python3 read_lines.py events.jsonl acts.json                    # the player's lines read into act and tone (paid)
    python3 state.py events.jsonl acts.json state.json              # the engine-kept state, from the log
    python3 run.py moments.json state.json acts.json reask.jsonl    # the replay, per arm and seed (paid; --estimate, --fake)
    python3 streams.py moments.json events.jsonl reask.jsonl streams.json
    python3 grade.py streams.json grades && python3 repair.py streams.json grades   # blind grades (paid)
    python3 metrics.py moments.json events.jsonl reask.jsonl streams.json grades tables.md
    python3 extra.py moments.json state.json acts.json reask.jsonl streams.json grades tables-2.md lines_graded.json

Every paid call goes through `api.py`: `OPENROUTER_API_KEY`, a hard cap `LATENT_CAP_USD` (default 0.95) and the running
sum in `LATENT_SPEND`. The arms are described at the top of `arms.py`; the state's rules at the top of `state.py`.
