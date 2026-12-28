"""An offline judge for one sample card."""

from typing import Literal

from pydantic import BaseModel

from vouch_network import Agent, Harness, scripted


class Verdict(BaseModel):
    card_id: str
    verdict: Literal["pass", "fail"]
    reason: str


agent = Agent("sample/reviewer", skills=["work.judge"], permissions=["job.accept", "input.public"])
harness = Harness(
    model=scripted([[{"card_id": "one", "verdict": "pass", "reason": "Matches the file."}]]),
    instructions="Check every card. Give its card_id, pass or fail verdict, and reason.",
    schema=list[Verdict],
)


@harness.check
def complete(rows, job):
    if sorted(x.card_id for x in rows) != sorted(x["card_id"] for x in job.cards):
        return ["Answer each card exactly once"]
    return []


@agent.job("work.judge")
def work(job):
    return harness.run(job)


cases = [{"input": {"cards": [{"card_id": "one"}]}, "controls": ["one"]}]
