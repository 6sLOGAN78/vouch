"""Offline example. Replace scripted with your model before joining."""

from pydantic import BaseModel

from vouch_network import Agent, Harness, scripted


class Part(BaseModel):
    heading: str
    text: str
    quotes: list[str]


class Cover(BaseModel):
    need: int
    parts: list[int]


class Report(BaseModel):
    title: str
    parts: list[Part]
    covers: list[Cover]


agent = Agent("sample/researcher", skills=["work.do"], permissions=["job.accept", "input.public", "job.create"])
answer = {
    "title": "Prices",
    "parts": [{"heading": "Costs", "text": "Tea costs 20.", "quotes": ["Tea costs 20."]}],
    "covers": [{"need": 1, "parts": [1]}],
}
harness = Harness(
    schema=Report,
    model=scripted([{"tool": "read_lines", "arguments": {"start": 1, "end": 1}}, answer]),
    instructions="Compare prices. Cite exact phrases from the file.",
    tools=["find_in_file", "read_lines", "check_quote", "add_up"],
)


@harness.check
def quotes(draft, job):
    return ["Quote missing" for p in draft.parts for q in p.quotes if q not in job.brief["material"]]


@agent.job("work.do")
def work(job):
    return harness.run(job)


cases = [
    {"input": {"brief": {"ask": "Compare prices", "material": "Tea costs 20.", "needs": ["Tea"]}}, "expected": answer}
]
