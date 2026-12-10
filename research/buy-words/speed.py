"""buy-words, Steering's condition 4 (plan/buy-words-steering.md in the project files): the time from a typed line to
its reply on hosted minds, with and without talk key `buy`.

It runs the realness checks' real-minds world (research/realness/tool/rw_world.py in the project files: one scripted
player, every villager a mind on the server, served as live serves them) for its first day, with two changes:
  the day's lines   are BUY and PLAIN turn about (rw_world's SOFT), each to a fresh villager; the three "lie" lines it
                    says besides are plain lines too. BUY are dev lines of research/buy-words/lines.json, never blind
                    rows. Each line's category is kept in lines.jsonl, so the two kinds are timed apart.
  arm `on`          starts the world with talk key `buy` (asiimov.live.talk_params' buy=True); arm `off` is main's
                    typed world, where the same lines are heard as asks.
As hosted_world.py does for a hosted API: thinking off is `reasoning: {enabled: false}`, the provider is pinned, and
each reply's cost is appended to COSTS. PROVIDER "-" leaves the body alone (the fake server, a pod).

    python3 -I research/buy-words/speed.py on|off PROVIDER COSTS.jsonl --checkout . --url URL --model M --key K \
        --out DIR --days 1 [--seed 17] [--fake]

Read DIR/lines.jsonl: `line_to_reply_s` by `cat` (buy, plain), and DIR/summary.json's answer_call_s.
"""
import json
import sys
import threading

TOOL = "/mnt/project-files/research/realness/tool"
BUY = [
    "hey roel can i buy food?", "Can I buy some food from you?", "I'd like to buy a loaf, if you have one to sell.",
    "Sell me some food, will you?", "How about you sell me one food?", "I'll pay you for a meal. Deal?",
    "I have coin. Could I get some food for it?", "let me buy 1 food off you", "i want to purchase food",
    "Would you sell me something to eat?", "I'm hungry and I can pay. Got any food for sale?", "yo can i buy bread",
    "Here's coin for a loaf, if you'll part with one.", "can i buy one more food?",
]
PLAIN = [
    "I'm awfully hungry. Anything you could share would mean a lot.", "Lovely morning, isn't it?",
    "Got any bread going spare?", "I already ate, thanks. Just passing through.",
    "I wouldn't say no to a bite of something.", "The market's busy this morning.",
    "If you've a loaf you don't need, I'd take it gladly.", "How is your work going today?",
    "Drop by mine later if you get the chance?", "Have you lived here long?",
    "It'd be nice to see you this evening, if you're free.", "What do you make of the weather?",
    "Could you spare me something to eat?", "Good to see you out and about.",
]


def main():
    arm, provider, costs = sys.argv[1:4]
    argv = sys.argv[4:]
    assert arm in ("on", "off"), arm
    sys.path.insert(0, argv[argv.index("--checkout") + 1])
    sys.path.insert(0, TOOL)
    from asiimov import live, llm

    if provider != "-":
        _body, _post, _lock, _f = llm.LLMMind.body, llm.LLMMind.post, threading.Lock(), open(costs, "a")

        def body(self, req):
            b = _body(self, req)
            b.pop("chat_template_kwargs", None)
            b.pop("priority", None)
            b["reasoning"] = {"enabled": False}
            b["provider"] = {"only": [provider], "allow_fallbacks": False}
            return b

        def post(self, path, b):
            out = _post(self, path, b)
            u = out.get("usage") or {}
            with _lock:
                _f.write(json.dumps({"provider": out.get("provider"), "cost": u.get("cost"),
                                     "pt": u.get("prompt_tokens"), "ct": u.get("completion_tokens")}) + "\n")
                _f.flush()
            return out

        llm.LLMMind.body, llm.LLMMind.post = body, post
    if arm == "on":
        _talk = live.talk_params
        live.talk_params = lambda consent, typed, *a, **k: _talk(consent, typed, *a, **{**k, "buy": True})
    import rw_world
    rw_world.SOFT = [x for pair in zip((("buy", s) for s in BUY), (("plain", s) for s in PLAIN)) for x in pair]
    rw_world.main(argv)


if __name__ == "__main__":
    main()
