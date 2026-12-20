"""World flags shared by the live and batch launchers. The engine receives only persist.start inputs."""
import json
from dataclasses import dataclass, fields

from .goods import stake as goods_stake
from .sim import CIVIC, CONSENTS, HEARTH, MARKET, STANDING, STRIDE, TALK_DEFAULTS
from .things import DEFAULTS as THING_DEFAULTS


def talk_params(consent: str | None, typed: bool, think: int = 0, answers: bool = False,
                hands: bool = False, buy: bool = False, interpret: bool = False, twoway: bool = False,
                acts: bool = False, sayback: bool = False, declare: bool = False) -> dict | None:
    """A new world's talk parameters as genesis records them: only what was asked for, so a world started with
    neither flag has none and is a default world (its log is engine 35's but for the engine field). A held world
    (consent private, or typed) also states where "They look hungry" starts (text-1, ruling (b))."""
    talk = {**({"consent": consent} if consent and consent != "nature" else {}), **({"typed": 1} if typed else {})}
    if typed or consent == "private":
        talk["hungry_at"] = TALK_DEFAULTS["hungry_at"]
    if think:  # think-1: only when asked for, as the others
        talk["think"] = think
    for key, on in (("answers", answers), ("hands", hands), ("buy", buy), ("interpret", interpret),
                    ("twoway", twoway), ("acts", acts), ("sayback", sayback), ("declare", declare)):
        if on:
            talk[key] = 1
    return talk or None


# The play surface as one preset. Build 1's (Steering 2026-12-02): things, hold, typed, private consent. relay and its
# voice joined on 2026-12-04, when joon's play kept the relay bet. On 2026-12-08 (Steering 17:04Z, plan/realness-checks.md
# "Steering on the engine 81 after-measure"), the stakes the engine 81 real-minds worlds ran with and passed line 7 on
# joined as that exact set: relay's come and hearsay, contracts with propose, vows and between, and meet's work. How the
# minds are served (--answer-first, --plan-lane) is not a world flag and stays out of it.
SANDBOX = {"things": True, "hold": True, "typed": True, "consent": "private", "relay": True, "relay_voice": True,
           "relay_come": True, "relay_hearsay": True, "contracts": True, "contracts_propose": True,
           "contracts_vows": True, "contracts_between": True, "meet_work": True,
           "contracts_plans": True,  # plans-1c (engine 85): plans joins with its guard, on words read 4 (Steering 2026-12-09 05:13Z)
           "contracts_plans_mine": True,  # plans-2a (engine 86): the player's half joins on joon's card, 2026-12-09 07:23Z
           # economy-1 (engines 87 to 94): goods, the goods stall and the household's purse join on joon's go of
           # 2026-12-10 06:17Z, after the real-minds speed run (results/raw/economy-1/real-minds/)
           "goods": True, "goods_stall": True, "goods_purse": True,
           # free-body (engine 97): the held body has no hour and no bedtime, on joon's word of 2026-12-10 13:48Z
           # ("the action planning and forcing is something that should be removed")
           "hold_free": True,
           # stride-1: the held body walks by the real clock, so the engine follows the screen on a long walk
           # (joon 2026-12-10 16:23Z, "rubber banding still existed in day two"; Steering 16:28Z)
           "hold_stride": STRIDE,
           # typed-acts (engine 100): a typed yes or no answers a standing ask, and a typed gift hands food or coin
           # over, on joon's card of 2026-12-11 00:48Z after the hosted speed measure (results/raw/typed-acts/speed/:
           # line-to-reply p95 12.15 s without, 12.05 s with)
           "typed_answers": True, "typed_hands": True,
           # the two-step buy (--typed-buy): a typed line read as a buy gets the seller's quote and sells only on the
           # player's yes, on joon's card (Steering 2026-12-11 01:09Z: read 3 missed one bar, a sell offer quoted 8 of
           # 60, the cheap error; results/raw/buy-words/read.md, speed/read.md: line-to-reply p95 11.15 s off, 10.60 on)
           "typed_buy": True}


# Joon, 2026-12-13: core-v2 explicitly enables talk_acts, contracts_cause, memory_today,
# living_plan_steps, sayback, living_persistence and living_proactive together.
CORE_V2 = {**SANDBOX, "goods_work": True, "goods_wear": True, "goods_split": True, "goods_side": True,
           "living": True, "living_triggers": "wants", "living_aim_on": True,
           "living_persistence": True, "living_plan_steps": True, "living_proactive": True,
           "contracts_cause": True, "memory_today": True, "talk_acts": True,
           "interpret": True, "twoway": True, "sayback": True, "talk_declare": True}


def world_options(flags: dict) -> dict:
    """Translate live flags to the inputs shared by LiveRunner and persist.start."""
    get = flags.get
    living = None
    if get("living"):
        living = {"who": get("living_who", 0), "triggers": get("living_triggers", "wants")}
        living.update({k: True for k in ("aim_on", "persistence", "plan_steps", "proactive", "aim_trade")
                       if get("living_" + k)})
    return dict(talk=talk_params(get("consent"), get("typed"), get("think", 0), get("typed_answers"),
                                 get("typed_hands"), get("typed_buy"), get("interpret"), get("twoway"),
                                 acts=get("talk_acts"), sayback=get("sayback"), declare=get("talk_declare")),
                things=json.loads(json.dumps(THING_DEFAULTS)) if get("things") else None, hold=get("hold"),
                relay=get("relay"), voice=get("relay_voice"), contracts=get("contracts"), come=get("relay_come"),
                propose=get("contracts_propose"), vows=get("contracts_vows"), meet=get("meet_work"),
                hearsay=get("relay_hearsay"), between=get("contracts_between"), plans=get("contracts_plans"),
                plans_mine=get("contracts_plans_mine"), plans_bring=get("contracts_plans_bring", False),
                goods=goods_stake(get("goods_stall"), get("goods_purse"), get("goods_choose", False),
                                  get("goods_work", False), get("goods_wear", False), get("goods_split", False),
                                  get("goods_side", False)) if get("goods") else None,
                free=get("hold_free"), stride=get("hold_stride", 0), living=living,
                cause=get("contracts_cause"), memory_days=get("memory_days", False), memory_today=get("memory_today"),
                memory_records=get("memory_records", False),
                # Engine 157's keys, off unless asked for (never in CORE_V2 or SANDBOX); persist.start resolves the
                # civic endowment on the generated population
                civic=json.loads(json.dumps(CIVIC)) if get("civic") else None,
                standing=dict(STANDING) if get("standing") else None,
                market=dict(MARKET) if get("market_commission") else None,
                # Engine 158's keys, off unless asked for (never in CORE_V2 or SANDBOX): F-C's hearth (sim.HEARTH,
                # with civic) and F-B's contracts key `work` (contracts.WORK_ROUTES: "hirer" or "for")
                hearth=json.loads(json.dumps(HEARTH)) if get("hearth") else None,
                work=get("contracts_work"))


def core_v2_stakes(living_who: int = 0, **flags) -> dict:
    """New-world options. persist.start selects the living villagers from the seeded population."""
    return world_options({**CORE_V2, **flags, "living_who": living_who})


def preset_name(args) -> str | None:
    return "core-v2" if args.core_v2 else "sandbox" if args.sandbox else None


def apply_sandbox(args) -> None:
    """--sandbox: the play session's world flags as one preset, so none can be left off (things, hold and its free body and real-time stride, typed, private
    consent, relay with its voice, come and hearsay, contracts with propose, vows, between, plans and the player's half of a meeting, meet's work, and goods with the goods stall and the household's purse). On a
    reopen, the usual checks refuse a world that was started without any of
    them: such a world reopens without --sandbox, as the world it is."""
    name = preset_name(args)
    if name is None:
        return
    flags = PRESETS[name].flags()
    if args.consent not in (None, flags["consent"]):
        raise SystemExit(f"--{name} sets --consent {flags['consent']}; drop --consent {args.consent}")
    if args.core_v2 and args.living_triggers != "wants":
        raise SystemExit("--core-v2 requires --living-triggers wants")
    for k, v in flags.items():
        setattr(args, k, v)


@dataclass(frozen=True)
class WorldSpec:
    seed: int = 1
    agents: int = 25
    order: str = "id"
    consent: str | None = None
    typed: bool = False
    think: int = 0
    typed_answers: bool = False
    typed_hands: bool = False
    typed_buy: bool = False
    interpret: bool = False
    twoway: bool = False
    talk_acts: bool = False
    talk_declare: bool = False
    sayback: bool = False
    things: bool = False
    hold: bool = False
    hold_free: bool = False
    hold_stride: int = 0
    relay: bool = False
    relay_voice: bool = False
    relay_come: bool = False
    relay_hearsay: bool = False
    contracts: bool = False
    contracts_propose: bool = False
    contracts_vows: bool = False
    contracts_between: bool = False
    contracts_plans: bool = False
    contracts_plans_mine: bool = False
    contracts_plans_bring: bool = False
    contracts_cause: bool = False
    meet_work: bool = False
    goods: bool = False
    goods_stall: bool = False
    goods_purse: bool = False
    goods_choose: bool = False
    goods_work: bool = False
    goods_wear: bool = False
    goods_split: bool = False
    goods_side: bool = False
    living: bool = False
    living_who: int = 0
    living_triggers: str = "wants"
    living_aim_on: bool = False
    living_persistence: bool = False
    living_plan_steps: bool = False
    living_proactive: bool = False
    memory_days: bool = False
    memory_today: bool = False
    memory_records: bool = False
    civic: bool = False              # Engine 157 K1
    standing: bool = False           # Engine 157 K2
    market_commission: bool = False  # Engine 157 K3 (the stake is `market`)
    living_aim_trade: bool = False   # Engine 157 F3b (a living row: aim_trade)
    hearth: bool = False             # Engine 158 F-C (the stake is `hearth`)
    contracts_work: str | None = None  # Engine 158 F-B (the contracts key `work`: "hirer" or "for")

    @classmethod
    def from_flags(cls, m):
        return cls(**m)

    @classmethod
    def from_args(cls, args):
        apply_sandbox(args)
        return cls.from_flags({f.name: getattr(args, f.name, f.default) for f in fields(cls)})

    def flags(self) -> dict:
        flags = {f.name: getattr(self, f.name) for f in fields(self)
                 if f.name not in ("seed", "agents", "order") and getattr(self, f.name) != f.default}
        if self.living:  # core-v2 pins "wants" explicitly, even though it is also the CLI default.
            flags["living_triggers"] = self.living_triggers
        return flags

    def start_kwargs(self) -> dict:
        return world_options(self.flags())

    def _experiments(self) -> list[str]:
        return [key for key in ("persistence", "plan_steps", "proactive") if getattr(self, "living_" + key)]

    def problems(self, *, mind_memory: str | None = None) -> list[str]:
        """Report conflicts in launcher order. The mind's memory mode is not a world flag."""
        problems = []
        if self.memory_records and mind_memory not in (None, "off"):
            problems.append("--memory-records replaces --mind-memory: use --mind-memory off")
        if self.typed and self.consent == "mind":
            problems.append("--typed goes with consent private or nature: with mind, the call that reads the words would choose")
        if (self.typed_answers or self.typed_hands) and not self.typed:
            problems.append("--typed-answers and --typed-hands go with --typed: they read typed lines")
        if self.think and self.consent != "private":
            problems.append("--think goes with --consent private: only the private decision thinks")
        if self.typed_buy and not self.typed:
            problems.append("--typed-buy goes with --typed: it reads typed lines")
        if self.interpret and not self.typed:
            problems.append("--interpret goes with --typed: it reads typed lines")
        if self.sayback and not (self.twoway and self.typed_answers):
            problems.append("--sayback needs --twoway and --typed-answers")
        if self.twoway and not (self.interpret and self.contracts):
            problems.append("--twoway goes with --interpret and --contracts: it books what the reading reads")
        if self.talk_declare and not (self.talk_acts and self.sayback):
            problems.append("--talk-declare needs --talk-acts and --sayback")
        if self.talk_acts and self.consent != "private":
            problems.append("--talk-acts goes with --consent private: only the private decision decides from an act")
        if self.hold_free and not self.hold:
            problems.append("--hold-free goes with --hold: it is a part of that stake")
        if self.hold_stride and not self.hold:
            problems.append("--hold-stride goes with --hold: it is a part of that stake")
        if self.hold_stride < 0:
            problems.append("--hold-stride is a number of tiles a real second, 1 or more")
        if self.relay_voice and not self.relay:
            problems.append("--relay-voice goes with --relay: it is a part of that stake")
        if self.relay_come and not self.relay:
            problems.append("--relay-come goes with --relay: it is a part of that stake")
        if self.relay_hearsay and not self.relay:
            problems.append("--relay-hearsay goes with --relay: it is a part of that stake")
        if self.contracts_propose and not self.contracts:
            problems.append("--contracts-propose goes with --contracts: it is a part of that stake")
        if self.contracts_vows and not (self.contracts_propose and self.relay_come):
            problems.append("--contracts-vows goes with --contracts-propose and --relay-come")
        if self.contracts_between and not self.contracts_propose:
            problems.append("--contracts-between goes with --contracts-propose")
        if self.contracts_plans and not self.contracts_vows:
            problems.append("--contracts-plans goes with --contracts-vows")
        if self.contracts_plans_mine and not self.contracts_plans:
            problems.append("--contracts-plans-mine goes with --contracts-plans")
        if self.contracts_plans_bring and not self.contracts_plans:
            problems.append("--contracts-plans-bring goes with --contracts-plans")
        if self.contracts_cause and not self.contracts:
            problems.append("--contracts-cause goes with --contracts: it is a part of that stake")
        for part in ("stall", "purse", "choose", "work", "wear", "split", "side"):  # before a world is made: a refusal leaves no folder behind
            if getattr(self, f"goods_{part}") and not self.goods:
                problems.append(f"--goods-{part} goes with --goods: it is a part of that stake")
        if self.goods_wear and not self.goods_work:
            problems.append("--goods-wear goes with --goods-work: tools are made of what the sources give")
        if self.goods_split and not self.goods_wear:
            problems.append("--goods-split goes with --goods-wear: each trade's tool is one that wears")
        if self.goods_side and not (self.goods_work and self.goods_stall):
            problems.append("--goods-side goes with --goods-work and --goods-stall: side work is at sources, for what the stall is short of")
        experiments = self._experiments()
        if experiments and (not self.living or self.living_triggers != "wants"):
            problems.append(f"--living-{experiments[0].replace('_', '-')} requires --living --living-triggers wants")
        if self.living_aim_trade and not (self.living and self.living_triggers == "wants" and self.living_aim_on):
            problems.append("--living-aim-trade requires --living --living-triggers wants --living-aim-on")
        if self.hearth and not (self.civic and self.goods and self.goods_stall):  # Engine 158 (F-C)
            problems.append("--hearth goes with --civic and --goods --goods-stall: the chest buys its shelf off the "
                            "goods stall")
        if self.contracts_work and not (self.contracts and self.goods_work and self.goods_side):  # Engine 158 (F-B)
            problems.append("--contracts-work goes with --contracts and --goods-work --goods-side: the work is at a "
                            "source, and a hand that is not a farmer's works its units by the side rule")
        return problems

    def reopen_problems(self, sim, out, preset_name=None) -> list[str]:
        """Check requested stakes against the world that was actually started."""
        problems = []
        name = f"--{preset_name}" if preset_name in PRESETS else preset_name
        preset = f"; {name} sets it, so reopen this world without {name}" if name else ""
        if self.contracts and "contracts" not in sim.state.get("stakes", {}):
            problems.append(f"{out} was started without --contracts; it applies to a new world{preset}")
        if self.goods and "goods" not in sim.state.get("stakes", {}):
            problems.append(f"{out} was started without --goods; it applies to a new world{preset}")
        if self.goods_stall and "goods_stall" not in sim.state:
            problems.append(f"{out} was started without --goods --goods-stall; they apply to a new world{preset}")
        if self.goods_purse and "purse" not in sim.state.get("stakes", {}).get("goods", {}):
            problems.append(f"{out} was started without --goods --goods-purse; they apply to a new world{preset}")
        if self.goods_choose and "choose" not in sim.state.get("stakes", {}).get("goods", {}):
            problems.append(f"{out} was started without --goods --goods-choose; they apply to a new world{preset}")
        if self.goods_work and "work" not in sim.state.get("stakes", {}).get("goods", {}):
            problems.append(f"{out} was started without --goods --goods-work; they apply to a new world{preset}")
        if self.goods_wear and "wear" not in sim.state.get("stakes", {}).get("goods", {}):
            problems.append(f"{out} was started without --goods --goods-wear; they apply to a new world{preset}")
        if self.goods_split and "split" not in sim.state.get("stakes", {}).get("goods", {}):
            problems.append(f"{out} was started without --goods --goods-split; they apply to a new world{preset}")
        if self.goods_side and "side" not in sim.state.get("stakes", {}).get("goods", {}):
            problems.append(f"{out} was started without --goods --goods-side; they apply to a new world{preset}")
        if self.things and "things" not in sim.state.get("stakes", {}):
            problems.append(f"{out} was started without --things; it applies to a new world{preset}")
        if self.hold and "hold" not in sim.state.get("stakes", {}):
            problems.append(f"{out} was started without --hold; it applies to a new world{preset}")
        if self.living and "living" not in sim.state.get("stakes", {}):
            problems.append(f"{out} was started without --living; it applies to a new world{preset}")
        for key in self._experiments():
            if not (sim._life() or {}).get(key):
                problems.append(f"{out} was started without --living-{key.replace('_', '-')}")
        if self.living_aim_on and not (sim.state.get("stakes", {}).get("living") or {}).get("aim_on"):
            problems.append(f"{out} was started without --living --living-triggers wants --living-aim-on; it "
                             f"applies to a new world{preset}")
        if self.hold_free and not sim.state.get("stakes", {}).get("hold", {}).get("free"):
            problems.append(f"{out} was started without --hold-free; it applies to a new world{preset}")
        if self.hold_stride and sim._stride() != self.hold_stride:
            problems.append(f"{out} was started without --hold-stride {self.hold_stride}; it applies to a new world{preset}")
        if self.relay and "relay" not in sim.state.get("stakes", {}):
            problems.append(f"{out} was started without --relay; it applies to a new world{preset}")
        if self.relay_voice and "voice" not in sim.state.get("stakes", {}).get("relay", {}):
            problems.append(f"{out} was started without --relay-voice; it applies to a new world{preset}")
        if self.relay_come and "come" not in sim.state.get("stakes", {}).get("relay", {}):
            problems.append(f"{out} was started without --relay-come; it applies to a new world{preset}")
        if self.contracts_propose and not sim.state.get("stakes", {}).get("contracts", {}).get("propose"):
            problems.append(f"{out} was started without --contracts-propose; it applies to a new world{preset}")
        if self.relay_hearsay and "hearsay" not in sim.state.get("stakes", {}).get("relay", {}):
            problems.append(f"{out} was started without --relay-hearsay; it applies to a new world{preset}")
        if self.meet_work and not sim.state.get("stakes", {}).get("meet", {}).get("work"):
            problems.append(f"{out} was started without --meet-work; it applies to a new world{preset}")
        if self.contracts_vows and not sim.state.get("stakes", {}).get("contracts", {}).get("vows"):
            problems.append(f"{out} was started without --contracts-vows; it applies to a new world{preset}")
        if self.contracts_plans and not sim.state.get("stakes", {}).get("contracts", {}).get("plans"):
            problems.append(f"{out} was started without --contracts-plans; it applies to a new world{preset}")
        if self.contracts_plans_mine and not sim.state.get("stakes", {}).get("contracts", {}).get("plans_mine"):
            problems.append(f"{out} was started without --contracts-plans-mine; it applies to a new world{preset}")
        if self.contracts_plans_bring and not sim.state.get("stakes", {}).get("contracts", {}).get("plans_bring"):
            problems.append(f"{out} was started without --contracts-plans-bring; it applies to a new world")
        if self.contracts_cause and not sim.state.get("stakes", {}).get("contracts", {}).get("cause"):
            problems.append(f"{out} was started without --contracts-cause; it applies to a new world")
        if self.memory_days and not sim.state.get("stakes", {}).get("memory", {}).get("days"):
            problems.append(f"{out} was started without --memory-days; it applies to a new world")
        if self.memory_today and not sim.state.get("stakes", {}).get("memory", {}).get("today"):
            problems.append(f"{out} was started without --memory-today; it applies to a new world")
        if self.memory_records and not sim.state.get("stakes", {}).get("memory", {}).get("records"):
            problems.append(f"{out} was started without --memory-records; it applies to a new world")
        if self.contracts_between and not sim.state.get("stakes", {}).get("contracts", {}).get("between"):
            problems.append(f"{out} was started without --contracts-between; it applies to a new world{preset}")
        for flag, key, name in ((self.civic, "civic", "civic"), (self.standing, "standing", "standing"),
                                (self.market_commission, "market", "market-commission")):  # Engine 157
            if flag and key not in sim.state.get("stakes", {}):
                problems.append(f"{out} was started without --{name}; it applies to a new world")
        if self.living_aim_trade and not (sim._life() or {}).get("aim_trade"):
            problems.append(f"{out} was started without --living-aim-trade; it applies to a new world")
        if self.hearth and "hearth" not in sim.state.get("stakes", {}):  # Engine 158
            problems.append(f"{out} was started without --hearth; it applies to a new world")
        if self.contracts_work and (sim.state.get("stakes", {}).get("contracts") or {}).get("work") != self.contracts_work:
            problems.append(f"{out} was started without --contracts-work {self.contracts_work}; it applies to a new "
                            f"world")
        params = sim._talk_params()
        consent = params["consent"]
        if self.consent and self.consent != consent:
            problems.append(f"{out} was started with consent {consent!r}; --consent applies to a new world")
        if self.typed and not params["typed"]:
            problems.append(f"{out} was started without --typed; it applies to a new world{preset}")
        for flag, key in ((self.typed_answers, "answers"), (self.typed_hands, "hands")):
            if flag and not params[key]:
                problems.append(f"{out} was started without --typed-{key}; it applies to a new world{preset}")
        if self.typed_buy and not params["buy"]:
            problems.append(f"{out} was started without --typed-buy; it applies to a new world{preset}")
        if self.interpret and not params["interpret"]:
            problems.append(f"{out} was started without --interpret; it applies to a new world")
        if self.sayback and not params["sayback"]:
            problems.append(f"{out} was started without --sayback; it applies to a new world")
        if self.twoway and not params["twoway"]:
            problems.append(f"{out} was started without --twoway; it applies to a new world")
        if self.talk_declare and not params["declare"]:
            problems.append(f"{out} was started without --talk-declare; it applies to a new world")
        if self.talk_acts and not params["acts"]:
            problems.append(f"{out} was started without --talk-acts; it applies to a new world")
        return problems


PRESETS = {"sandbox": WorldSpec.from_flags(SANDBOX), "core-v2": WorldSpec.from_flags(CORE_V2)}


def add_flags(ap):
    ap.add_argument("--consent", choices=list(CONSENTS), default=None,
                    help="talk-1, a new world only: who answers a line said with a chip. nature (the default): "
                         "today's roll; mind: the villager's mind (a 32B session); private (text-1): the villager's "
                         "mind, asked before any call reads the player's words, once a day per speaker")
    ap.add_argument("--things", action="store_true",
                    help="things-1, a new world only: things lie in the world from the first possess (berries and "
                         "flowers in the woods, the stall, a bench at each workplace, a bed in each home), and a player "
                         "can pick them up, put them down, use them and hand them over. Part of --sandbox")
    ap.add_argument("--hold", action="store_true",
                    help="hold-1, a new world only: the body you hold is yours for an hour after each thing you "
                         "do. Its own plan, habit and intent start nothing in that hour; after an hour with no act "
                         "it goes on with its day, and the log says so. Part of --sandbox")
    ap.add_argument("--hold-free", action="store_true",
                    help="free-body, a new world only, with --hold: the body you hold is yours until you leave it. "
                         "The world never walks it home, puts it to sleep or hands it back to its own mind, plan "
                         "or habit; a sleeping body gets up when you take it. Part of --sandbox")
    ap.add_argument("--hold-stride", type=int, default=0, metavar="N",
                    help="stride-1, a new world only, with --hold: your body walks at most N tiles a real second, "
                         "whatever the world's pace and while a tick computes, so it is never drawn back after a "
                         f"long walk. Without it a walk is bounded by the tick's time. --sandbox sets {STRIDE}")
    ap.add_argument("--relay", action="store_true",
                    help="relay-1, a new world only: what you say and do becomes claims that villagers hold and pass "
                         "on when they talk, and a villager who says it will tell someone is held to it: it goes and "
                         "tells them in its free time, or the log says it never did. Part of --sandbox")
    ap.add_argument("--relay-voice", action="store_true",
                    help="relay-2b, a new world only, with --relay: when one villager tells another something it "
                         "holds, it says it aloud in its own words (at most 3 times a day each), and the listener "
                         "answers in a line. You hear what is said within your reach. Part of --sandbox")
    ap.add_argument("--relay-come", action="store_true",
                    help="relay-3, a new world only, with --relay: a message you ask a villager to pass on may ask "
                         "the one it is for to come to you. The world draws on their nature whether they do; one "
                         "who will comes to find you in their free time, and the feed says so. Part of "
                         "--sandbox")
    ap.add_argument("--contracts", action="store_true",
                    help="contract-1, a new world only: an offer may carry a promise (`later`: what each side hands "
                         "over by noon or dusk of a day). The world holds it: a villager comes to hand over what it "
                         "owes or breaks its word, you hand over yours with `settle`, and a broken word is "
                         "remembered and heard of. Part of --sandbox")
    ap.add_argument("--contracts-propose", action="store_true",
                    help="contract-2, a new world only, with --contracts and --typed: a villager you ask for food that "
                         "has none to spare, but would give and has food coming, may promise you 1 food by the next "
                         "noon or dusk; a villager that breaks its word makes good when it can. Part of --sandbox")
    ap.add_argument("--contracts-vows", action="store_true",
                    help="G2, a new world only, with --contracts-propose and --relay-come: a villager that tells you "
                         "face to face it will come by later is held to it: it comes to you by its bedtime tomorrow, or "
                         "has broken its word, and may make good by coming the day after. Part of --sandbox")
    ap.add_argument("--contracts-plans", action="store_true",
                    help="plans-1, a new world only, with --contracts-vows: a villager's promise to come keeps the place "
                         "and the time the words name (\"meet me in the woods at dusk\"): it is there then and waits an "
                         "hour. Part of --sandbox")
    ap.add_argument("--contracts-plans-bring", action="store_true",
                    help="plans-2b, a new world only, with --contracts-plans: a villager's reply that promises to bring "
                         "you food or coin later is held, with the place and the time the words name. Not part of "
                         "--sandbox until its words read passes")
    ap.add_argument("--contracts-cause", action="store_true",
                    help="Phase 4 step 1, a new world only, with --contracts: whether a villager keeps a promise comes "
                         "from a cause, never a roll: a living villager under --living-triggers wants decides on its "
                         "own turn, any other by its rule. Not part of --sandbox")
    ap.add_argument("--memory-records", action="store_true", help="engine-native episodic recall (new worlds)")
    ap.add_argument("--memory-days", action="store_true",
                    help="remembered days, a new world only: every prompt names the day of what a villager remembers "
                         "as its clock does (today, yesterday, Day N), and lists what it remembers from earlier in "
                         "time order. Not part of --sandbox")
    ap.add_argument("--memory-today", action="store_true",
                    help="3a, a new world only: a villager's answer shows each of its own acts once, under its own "
                         "day: what it did yesterday leads what it remembers from earlier, and what it did today is "
                         "among today's notes at its time, the nos it said too. Not part of --sandbox")
    ap.add_argument("--contracts-plans-mine", action="store_true",
                    help="plans-2a, a new world only, with --contracts-plans: a meeting at a place your own line names "
                         "is your word too: a villager that waits its hour alone holds your broken word, which you "
                         "make good by meeting them before the end of the next day. Part of --sandbox")
    ap.add_argument("--relay-hearsay", action="store_true",
                    help="relay-4, a new world only, with --relay: news passes on past its second hop as what "
                         "\"people say\", with no teller named, up to 7 hops. Part of --sandbox")
    ap.add_argument("--meet-work", action="store_true",
                    help="meet-1, a new world only: a villager at work, away from home, may stop to talk with whoever "
                         "is there, so what it hears travels on. Part of --sandbox")
    ap.add_argument("--contracts-between", action="store_true",
                    help="contract-3, a new world only, with --contracts-propose: a villager short of food today asks "
                         "the one it talks with, by rule, to lend it 1 food or to bring it 1 food later, and that "
                         "one's nature answers; the promise is kept, broken and made good as any. Part of --sandbox")
    ap.add_argument("--goods", action="store_true",
                    help="economy-1, a new world only: a trade's input is a good (wood, tools) that is made at work, "
                         "held, sold from the maker's stock and used up a working day at a time, and healers make "
                         "remedies that cut a sickness short. Part of --sandbox")
    ap.add_argument("--goods-stall", action="store_true",
                    help="economy-1 step 3a, a new world only, with --goods: a goods stall at the market that makers "
                         "fill from spare work and buyers fall back on, each good's price following its stock, and "
                         "a dear good pulling its makers to work. Part of --sandbox")
    ap.add_argument("--goods-purse", action="store_true",
                    help="economy-1 step 3b, a new world only, with --goods: a villager short of the price of a good "
                         "is handed the shortfall by the family member carrying the most coin, who keeps a meal's "
                         "price. Part of --sandbox")
    ap.add_argument("--goods-choose", action="store_true",
                    help="choose-1, a new world only, with --goods: where the goods rule would send a villager to buy, "
                         "its mind chooses the act (buy, stock up, haggle, barter, ask family, the stall, go without) "
                         "and the engine checks and settles it. Not part of --sandbox")
    ap.add_argument("--living", action="store_true",
                    help="living-1, a new world only: villagers get turns of their own (a line to someone here, one "
                         "action), at the moments --living-triggers names; no rule talk for a villager in an exchange "
                         "(sim_living.py)")
    ap.add_argument("--living-who", type=int, default=0,
                    help="with --living: how many villagers have turns of their own (working adults, one a household, "
                         "picked by the seed); 0 is everyone")
    ap.add_argument("--living-triggers", choices=["self", "clock", "both", "wants"], default="wants",
                    help="with --living: a turn at moments the villager sets (self), those and the ledger's own tensions "
                         "(both: a word broken to it, a word of its own falling due), every 3 hours (clock), or only "
                         "from what it holds (wants: the ledger's tensions, what was done to it, its needs, and the "
                         "intentions it sets and keeps until done or dropped; no dawn and no clock moments). "
                         "Default wants")
    ap.add_argument("--living-proactive", action="store_true",
                    help="with living wants, consider reconnecting after a full day without a direct exchange")
    ap.add_argument("--living-plan-steps", action="store_true",
                    help="with living wants, decide whether to carry out a planned encounter on a turn")
    ap.add_argument("--living-persistence", action="store_true",
                    help="with --living --living-triggers wants: answers can update intentions about the speaker, "
                         "and answers and turns recall lifetime exchanges and four recent causes")
    ap.add_argument("--living-aim-on", action="store_true",
                    help="with --living-triggers wants, a new world only: an intention may name the side of the ledger "
                         "it is about (what I owe them, what they owe me), and ends once nothing is owed on that side; "
                         "or a promise to come between the two (mine to them, theirs to me), and ends once it is over, "
                         "kept or broken (the row aim_comes, on the same flag). Not part of --sandbox")
    ap.add_argument("--living-aim-trade", action="store_true",
                    help="Engine 157 F3b, a new world only, with --living-aim-on: an intention about a trade with "
                         "someone (selling them a good, buying one from them) ends settled once that good changes hands "
                         "between the two (the living row aim_trade). Not part of --sandbox or --core-v2")
    ap.add_argument("--goods-work", action="store_true",
                    help="make-work-real step 2, a new world only, with --goods: work is a timed act on a thing in the "
                         "world. Woodcutters (a new trade) cut wood from trees that regrow, farmers work field plots, "
                         "and a player's body can work any of them (work_at). Not part of --sandbox")
    ap.add_argument("--goods-wear", action="store_true",
                    help="make-work-real step 3a, a new world only, with --goods --goods-work: tools wear out with the "
                         "work done with them and break, a toolmaker makes each one of wood, and work without one "
                         "goes at the bare-hand pace. Not part of --sandbox")
    ap.add_argument("--goods-split", action="store_true",
                    help="make-work-real step 3b, a new world only, with --goods --goods-work --goods-wear: each trade "
                         "has its own tool. A farmer works with a hoe and a woodcutter with an axe, both made of wood "
                         "at the toolmaker's bench, in place of the one tools good. Not part of --sandbox")
    ap.add_argument("--goods-side", action="store_true",
                    help="make-work-real step 5a, a new world only, with --goods --goods-stall --goods-work: a villager "
                         "may work another trade's source, paid by what it makes there. A maker with nothing to do, or "
                         "short of an input it can't pay for, goes to work what the village is short of. Not part of --sandbox")
    ap.add_argument("--typed", action="store_true",
                    help="text-1, a new world only: a line typed with no chip may be given 1 food, on the decision "
                         "already held (consent private or nature). A script mind needs --hear-url to hear an ask. Part of --sandbox")
    ap.add_argument("--typed-answers", action="store_true",
                    help="typed-acts, a new world only, with --typed: a typed yes or no to a villager's ask of your "
                         "body is your agree or decline, read from the line by its own call. Not part of --sandbox")
    ap.add_argument("--typed-hands", action="store_true",
                    help="typed-acts, a new world only, with --typed: a typed gift of your food or coin (\"here, take "
                         "two coin\") is handed over as it is said, read from the line by its own call, one more call "
                         "a line. Not part of --sandbox")
    ap.add_argument("--typed-buy", action="store_true",
                    help="buy-words, a new world only, with --typed: a typed line that asks to buy food (\"can I buy "
                         "food?\"), read from the line by its own call, gets the villager's quote at the stall's price "
                         "where it would sell, and the body's yes to the quote buys 1 food; a line that names buying and "
                         "isn't read as a buy is only talk. Part of --sandbox")
    ap.add_argument("--interpret", action="store_true",
                    help="interpret, step 1, a new world only, with --typed: every line between your body and a villager "
                         "is also read, in the shadow, by the one reading that sees the conversation "
                         "(plan/interpret-design.md). It moves nothing and no reply waits on it: one more call a line, "
                         "logged as mind_interpret. Not part of --sandbox")
    ap.add_argument("--twoway", action="store_true",
                    help="two-way, step 1, a new world only, with --interpret and --contracts: the reading of your "
                         "body's line books your own promise to come, or to bring food or coin, at a clock hour, on a "
                         "day or by bedtime tomorrow, at a place, a home or with them; one the world can't hold books "
                         "nothing and the villager is told why. Not part of --sandbox")
    ap.add_argument("--talk-acts", action="store_true",
                    help="Phase 4 step 2 (the mind's half), a new world only, with --consent private: each decision on "
                         "your ask for food, a buy (by chip or typed) or a keyed offer is made by the villager's mind from "
                         "the engine's record of the act, never from your words; an offer is answered the tick after. Not "
                         "part of --sandbox")
    ap.add_argument("--talk-declare", action="store_true",
                    help="with --talk-acts and --sayback, villagers declare visits and gift quantities (included in --core-v2)")
    ap.add_argument("--sayback", action="store_true",
                    help="with --twoway and --typed-answers, read player lines on the reply path and require "
                         "a typed yes before booking a promise, meeting or visit. Off by default")
    ap.add_argument("--civic", action="store_true",
                    help="Engine 157 K1, a new world only: the village chest opens with an endowment (max(400, 36 a "
                         "guard)) and pays the guards' wage; at night it buys the stall's rot into a village granary up "
                         "to a day of meals, keeping a float, and the granary feeds an unfed child or elder and a buyer "
                         "the empty stall turned away. Not part of --sandbox or --core-v2")
    ap.add_argument("--standing", action="store_true",
                    help="Engine 157 K2, a new world only: a kept word heard of is believed and warms the hearer, a "
                         "lender trusts one it has heard kept their word with more credit, and food or a remedy given "
                         "to someone hungry or sick moves their trust in the giver. Not part of --sandbox or --core-v2")
    ap.add_argument("--market-commission", action="store_true",
                    help="Engine 157 K3, a new world only: traders get no bench wage; each meal sold at the market pays "
                         "a commission (2 coin) to the traders at work there. Not part of --sandbox or --core-v2")
    ap.add_argument("--hearth", action="store_true",
                    help="Engine 158 (F-C), a new world only, with --civic and the goods stall: on a winter night each "
                         "family burns a wood at 18:00 or its hearth goes cold (its home's midnight catch doubles); the "
                         "chest stocks a village shelf of wood and remedies before and through winter; one adult a "
                         "household lays in the winter's wood on the harvest day. Not part of --sandbox or --core-v2")
    ap.add_argument("--contracts-work", choices=["hirer", "for"], default=None,
                    help="Engine 158 (F-B), a new world only, with --contracts and --goods-work --goods-side: an offer "
                         "you make may promise coin for work at a field plot (its later's work: the plot, 1 to 3 "
                         "units, one of your household it is for), and pay_after dates the coin a slot after it; the "
                         "food the work makes is promised on to you (hirer) or to whom it was for (for). Not part of "
                         "--sandbox or --core-v2")
    ap.add_argument("--core-v2", action="store_true",
                    help="sandbox plus living wants, persistent aims, plan steps, reconnects, promise causes, "
                         "today's memory, ledger decisions and typed confirmation of promises")
    ap.add_argument("--sandbox", action="store_true",
                    help="the sandbox's play preset: --things --hold --hold-free --hold-stride 12 --typed --consent private --relay "
                         "--relay-voice --relay-come --relay-hearsay --contracts --contracts-propose --contracts-vows "
                         "--contracts-between --contracts-plans --contracts-plans-mine --meet-work --goods --goods-stall "
                         "--goods-purse, together")
    ap.add_argument("--think", type=int, choices=[1, 2], default=0,
                    help="think-1, a new world with --consent private: the private decision thinks first, in one "
                         "short sentence (1) or two or three (2); the thought is logged and never shown")
