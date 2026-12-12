"""Offline two-stage reader. No calls in the simulation or authority over standing asks.

A caller supplies a deterministic JSON reader (prompt, schema) -> dict. The gate copies a
span of the actual line. Only that span, the roles and the clock reach slot extraction.
The merged value goes through interpret_read and the ordinary R3 / decision / ledger paths.
"""
from .interpret import COUNT, DAY, EARLIER, GOODS, HOUR, NO_PLACE, interpret_read

LANES = ("plain", "now_exchange", "commitment", "answer", "unsure")
ROLES = ("speaker", "listener", "both", "other")
EXTRACT = ("now_exchange", "commitment")


def _schema(**fields):
    props = {k: {"type": "string", **({"enum": list(v)} if v else {})} for k, v in fields.items()}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _valid(out, schema):
    return isinstance(out, dict) and out.keys() == schema["properties"].keys() and all(
        isinstance(out[k], str) and ("enum" not in prop or out[k] in prop["enum"])
        for k, prop in schema["properties"].items())


def stage1_schema() -> dict:
    return _schema(quote=None, lane=LANES, by=ROLES)


def stage1_prompt(speaker, listener, line, before, standing, now) -> str:
    history = "\n".join(f"{name}: {words}" for name, words in before[-EARLIER:])
    return (f'{now}\n{history}\nStanding: {" ".join(standing) or "none"}\n{speaker} to {listener}: "{line}"\n'
            f'JSON only: {{"quote":"copy exact span including terms","lane":"{"|".join(LANES)}",'
            f'"by":"{"|".join(ROLES)}"}}. Plain for chat, reports or plans for others. '
            'Now_exchange for giving or asking now. Commitment for a firm promise or request for later, '
            'visit or meeting. Answer to a standing ask. Unsure for hedges or conditions. '
            'By is who must act, both only for meeting, speaker for chat or answers.')


def stage2_schema(stage1, where) -> dict | None:
    """Restrict the possible acts before decoding. A bilateral visit cannot become a unilateral debt."""
    if not _valid(stage1, stage1_schema()) or stage1["lane"] not in EXTRACT or stage1["by"] == "other":
        return None
    if stage1["lane"] == "now_exchange":
        if stage1["by"] == "both":
            return None
        return _schema(what=GOODS, count=COUNT, where=(NO_PLACE,), day=(NO_PLACE,), hour=(NO_PLACE,))
    both = stage1["by"] == "both"
    return _schema(what=("meeting",) if both else (*GOODS, "visit", "something else"),
                   count=("1",) if both else COUNT, where=where, day=DAY, hour=HOUR)


def stage2_prompt(speaker, listener, stage1, where, hour_now) -> str:
    return (f'{speaker} to {listener}, {stage1["lane"]} by {stage1["by"]}: "{stage1["quote"]}"\n'
            'JSON only: what, count, where, day, hour. Use only quoted terms. One goes: visit. Both: meeting. '
            'Count 1 if absent or visiting, couple 2, few 3, all for everything. '
            f'Places: {" | ".join(where)}. My home is the speaker’s, your home the listener’s. '
            'Use the day word only. Bare clock: day not said. Hour 0–23, noon 12, 6pm 18, tonight 20, '
            f'now {hour_now}. Missing slots: not said.')


def merge_factorized(stage1, stage2, where) -> dict | None:
    """Reject contradictory directions, extra fields, and unrequested or missing extraction."""
    if not _valid(stage1, stage1_schema()) or not stage1["quote"].strip():
        return None
    lane, by = stage1["lane"], stage1["by"]
    slots = dict(what="nothing", count="1", where=NO_PLACE, day=NO_PLACE, hour=NO_PLACE)
    if lane in EXTRACT:
        schema = stage2_schema(stage1, where)
        if not schema or not _valid(stage2, schema) or (stage2["what"] == "visit" and stage2["count"] != "1"):
            return None
        slots = stage2
        if lane == "now_exchange":
            act = "gives" if by == "speaker" else "asks"
        else:
            act = "promises" if by == "speaker" else "proposes"
    else:
        if stage2 is not None or (lane == "answer" and by != "speaker"):
            return None
        act = "answers" if lane == "answer" else "tells" if by == "other" else "chat"
    # The coarse answer lane carries no polarity. Only the dedicated yesno reading may confirm.
    return interpret_read(dict(quote=stage1["quote"], act=act, by="someone else" if by == "other" else by,
                               **slots, answer="neither" if lane == "answer" else "none",
                               sure="unsure" if lane == "unsure" else "clear"), where)


def read_factorized(reader, speaker, listener, line, before, standing, now, where, hour_now) -> dict | None:
    first = reader(stage1_prompt(speaker, listener, line, before, standing, now), stage1_schema())
    if not _valid(first, stage1_schema()) or not first["quote"].strip() or first["quote"] not in line:
        return None
    schema = stage2_schema(first, where)
    second = reader(stage2_prompt(speaker, listener, first, where, hour_now), schema) if schema else None
    return merge_factorized(first, second, where)
