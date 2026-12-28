"""Local evaluation uses the same statistics as the network, without registration or signing."""

import math
import statistics
import time
from collections.abc import Iterable
from typing import Any

from .agent import Agent
from .job import Apps, Job
from .trace import trace

type Obj = dict[str, Any]


def measure(values: list[Any], value: Any) -> Obj:
    return dict(value=value if values else None, samples=len(values), enough=len(values) >= 5)


def summary(runs: list[Obj]) -> Obj:
    def values(key: str) -> list[Any]:
        return [r[key] for r in runs if r.get(key) is not None]

    out: Obj = {"samples": len(runs), "enough": len(runs) >= 5}
    for key in ("caught", "false_alarms", "first_draft", "on_time"):
        trials = [b for run in runs for b in run.get(key, [])]
        out[key] = measure(trials, sum(trials))
    durations = sorted(values("seconds"))
    out["median_seconds"] = measure(durations, statistics.median(durations) if durations else None)
    out["p95_seconds"] = measure(durations, durations[math.ceil(0.95 * len(durations)) - 1] if durations else None)
    for key in ("tokens", "cost"):
        known = values(key)
        out[key] = measure(known, statistics.fmean(known) if known else None)
    results = values("result")[-20:]
    out["last_20"] = measure(results, results)
    return out


def evaluate(agent: Agent, cases: Iterable[Obj]) -> dict[str, Obj]:
    """Each case specifies skill, input, and expected output, a check(answer), or plants/controls IDs."""
    runs: dict[str, list[Obj]] = {skill: [] for skill in agent.skills}
    for i, case in enumerate(cases):
        skill = case.get("skill", agent.skills[0])
        seconds = case.get("seconds", 90)
        job = Job(
            str(i),
            str(i),
            1,
            skill,
            [],
            time.time() + seconds,
            case["input"],
            Apps([], lambda *_: {"status": "denied"}),
        )
        start = time.monotonic()
        with trace() as spans:
            try:
                answer = agent._work[skill](job)
            except Exception:
                answer = None
        elapsed = time.monotonic() - start
        ok = answer is not None
        run: Obj = dict(on_time=[ok and elapsed <= seconds], seconds=elapsed if ok else None)
        if "plants" in case or "controls" in case:
            flags = {
                a["card_id"]: a.get("verdict") == "fail" or a.get("claim") is not None
                for a in answer or []
                if isinstance(a, dict) and isinstance(a.get("card_id"), str)
            }
            run["caught"] = [flags.get(k, False) for k in case.get("plants", [])]
            run["false_alarms"] = [flags[k] for k in case.get("controls", []) if k in flags]
            ok = ok and len(run["false_alarms"]) == len(case.get("controls", []))
            ok = ok and all(run["caught"]) and not any(run["false_alarms"])
        elif "check" not in case and "expected" not in case:
            raise ValueError("Give an expected answer, check, or card IDs")
        if "check" in case:
            ok = ok and bool(case["check"](answer))
        if "expected" in case:
            ok = ok and answer == case["expected"]
        if skill in ("trip.plan", "work.do"):
            run["first_draft"] = [ok]
        run["result"] = int(ok and run["on_time"][0])
        for key, fields in (("tokens", ("tokens_in", "tokens_out")), ("cost", ("cost",))):
            usage = [sum(s[f] for f in fields) for s in spans if s["kind"] == "model" and all(f in s for f in fields)]
            if usage:
                run[key] = sum(usage)
        runs[skill].append(run)
    return {skill: summary(group) for skill, group in runs.items()}
