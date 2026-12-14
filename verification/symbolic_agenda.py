"""Prove the admission policy over the live function's AST. Every control must yield a model."""
import ast
from dataclasses import replace
from pathlib import Path
from types import CodeType

import z3

from asiimov import agenda as ag


def _source():
    path = Path(__file__).resolve().parents[1] / "asiimov" / "agenda.py"
    src = path.read_text()
    fn, = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "admit"]
    module = compile(src, str(path), "exec", dont_inherit=True)
    code, = [c for c in module.co_consts if isinstance(c, CodeType) and c.co_name == "admit"]
    if (fn.decorator_list or ag.admit.__code__ != code or ag.admit.__globals__ is not vars(ag)
            or Path(ag.admit.__code__.co_filename).resolve() != path):
        raise ValueError("live agenda.admit differs from the definition in the checkout")
    return ast.get_source_segment(src, fn)


def _translate(source, inputs):
    """Interpret only integer returns and branches. Reject unknown syntax and paths without a return."""
    fn, = ast.parse(source).body
    env = dict(zip((a.arg for a in fn.args.args), inputs, strict=True))

    def expr(n):
        if isinstance(n, ast.Name):
            if n.id in env:
                return env[n.id]
            if type(vars(ag).get(n.id)) is int:
                return z3.IntVal(vars(ag)[n.id])
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return z3.IntVal(n.value)
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            a, b = expr(n.left), expr(n.comparators[0])
            if isinstance(n.ops[0], ast.Eq):
                return a == b
            if isinstance(n.ops[0], ast.LtE):
                return a <= b
        if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.And):
            return z3.And(*[expr(v) for v in n.values])
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):  # reach + 1 control
            return expr(n.left) + expr(n.right)
        raise ValueError(f"unsupported agenda expression {ast.dump(n)}")

    def block(stmts):
        if not stmts:
            raise ValueError("admit falls through")
        head, *rest = stmts
        if isinstance(head, ast.Return):
            value = expr(head.value)
            if not z3.is_int(value):
                raise ValueError("admit must return an integer")
            return value
        if isinstance(head, ast.If):
            return z3.If(expr(head.test), block(head.body + rest), block(head.orelse + rest))
        raise ValueError(f"unsupported agenda statement {ast.dump(head)}")

    return block(fn.body)


def _properties(source, inputs, kinds):
    g, reach, preempts, holds = inputs
    verdict = _translate(source, inputs)
    admitted = verdict != ag.REFUSE
    # Adjacent inequalities imply monotonicity on each finite integer chain.
    higher = z3.substitute(verdict, (reach, reach + 1))
    lower = z3.substitute(verdict, (g, g - 1))
    rules = []
    for k in kinds:
        if k.origin != "rule" or k.legacy:
            continue
        if not (0 <= k.reach <= 5 and k.preempts in (0, 1) and k.holds in (0, 1)):
            raise ValueError(f"{k.name} outside the proof domain")
        rules.append(z3.And(reach == k.reach, preempts == k.preempts, holds == k.holds))
    if not rules:
        raise ValueError("no rule writers checked")
    return {
        "AG1": z3.And(z3.Implies(z3.Or(verdict == ag.DISPLACE, verdict == ag.PREEMPT), g <= reach),
                       z3.Implies(verdict == ag.REPLACE, z3.And(g == ag.HOLD, holds == 1))),
        "AG2": (verdict == ag.PREEMPT) == z3.And(g == ag.DISCRETIONARY, reach >= ag.DISCRETIONARY, preempts == 1),
        "AG3": (verdict == ag.TAKE) == (g == ag.FREE),
        "AG4": z3.Implies(z3.And(admitted, reach < ag.ABSOLUTE), higher != ag.REFUSE),
        "AG5": z3.Implies(z3.And(admitted, holds == 0, g > ag.FREE), lower != ag.REFUSE),
        "AG6": z3.And(verdict >= 0, verdict <= 4),
        "AG7": z3.Implies(z3.And(z3.Or(*rules), g >= ag.ROUTINE, admitted),
                          z3.And(g == ag.HOLD, holds == 1, verdict == ag.REPLACE)),
    }


def check_actual():
    source = _source()
    inputs = z3.Ints("g reach preempts holds")
    results = []

    def check(name, prop, expect):
        solver = z3.Solver()
        solver.set(timeout=10000)
        for var, hi in zip(inputs, (4, 5, 1, 1)):
            solver.add(var >= 0, var <= hi)
        solver.add(z3.Not(prop))
        status = solver.check()
        row = {"name": name, "solver": str(status), "result": "PASS" if status == expect else "FAIL"}
        if status == z3.sat:
            model = solver.model()
            row["counterexample"] = {str(x): model.eval(x).as_long() for x in inputs}
        results.append(row)

    for name, prop in _properties(source, inputs, ag.KINDS).items():
        check(name, prop, z3.unsat)
    for old, new, name in (("g <= reach", "g <= reach + 1", "AG1"),
                           ("g == DISCRETIONARY and preempts == 1", "g == DISCRETIONARY", "AG2"),
                           ("return DISPLACE", "return TAKE", "AG3"),
                           ("g == HOLD and holds == 1", "g == HOLD", "AG1")):
        if source.count(old) != 1:
            raise ValueError(f"cannot plant control {old}")
        mutant = source.replace(old, new)
        check(f"{name} control: {new}", _properties(mutant, inputs, ag.KINDS)[name], z3.sat)
    kinds = tuple(replace(k, reach=ag.BINDING) if k.name == "tell" else k for k in ag.KINDS)
    check("AG7 control: tell.reach = BINDING", _properties(source, inputs, kinds)["AG7"], z3.sat)
    return len(results) == 12 and all(r["result"] == "PASS" for r in results), results
