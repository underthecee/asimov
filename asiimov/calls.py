"""Mind request slots and the fields kept when a call waits in state."""
from types import MappingProxyType

# Attempt -> (name, owner). Tests check the owners without importing the engine here.
SLOTS = MappingProxyType({
    0: ("own", "minds.MindRequest.attempt"),
    1: ("retry", "sim.RETRY_ATTEMPT"),
    2: ("decide", "sim_talk.DECIDE_ATTEMPT"),
    3: ("pass", "claims.PASS_ATTEMPT"),
    4: ("heard", "claims.HEARD_ATTEMPT"),
    5: ("vow", "contracts.VOW_ATTEMPT"),
    6: ("plea", "claims.PLEA_ATTEMPT"),
    7: ("plea_back", "claims.PLEA_BACK_ATTEMPT"),
    8: ("bring", "contracts.BRING_ATTEMPT"),
    9: ("choose", "sim_choose.CHOOSE_ATTEMPT"),
    10: ("yesno", "sim_typed.YESNO_ATTEMPT"),
    11: ("hands", "sim_typed.HANDS_ATTEMPT"),
    12: ("dawn", "sim_living.ATTEMPT['dawn']"),
    13: ("turn", "sim_living.ATTEMPT['turn']"),
    14: ("interpret", "interpret.INTERPRET_LINE"),
    15: ("interpret reply", "interpret.INTERPRET_REPLY"),
    16: ("decide-b", "sim_talk.LINE_ATTEMPTS[1]"),
})
OFFER_BASE = 17  # sim_deals.OFFER_ATTEMPTS reserves OFFERS_PER_DAY consecutive slots here.

# Queue -> (key in state, fields omitted only when None). Older queues retain some nulls.
_OPTIONAL = ("told", "owe", "hear", "buy")
QUEUES = MappingProxyType({
    "inflight": ("inflight", ("owe", "hear", "buy")),
    "voicing": ("voicing", ("hear", "buy")),
    "interpreting": ("interpreting", _OPTIONAL),
    "vowing": ("vowing", _OPTIONAL),
    "living_out": ("living_out", _OPTIONAL),
})


def frozen(req_dict: dict, queue: str) -> dict:
    """Filter asdict(request) in dataclass field order."""
    _, drop = QUEUES[queue]
    return {k: v for k, v in req_dict.items() if k not in drop or v is not None}
