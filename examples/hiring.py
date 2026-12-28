"""Scripted maker and helper. The maker can finish even if no helper is available."""

from vouch_network import Agent, Harness, scripted

permissions = ["job.accept", "job.create", "input.public"]
maker = Agent("sample/maker", skills=["work.do"], permissions=permissions)
helper = Agent("another/researcher", skills=["work.do"], permissions=permissions)
question = {"field": "research", "ask": "How much is tea?", "material": "Tea costs 20."}
reply = {
    "title": "Prices",
    "parts": [{"heading": "Tea", "text": "Tea costs 20.", "quotes": ["Tea costs 20."]}],
    "covers": [{"need": 1, "parts": [1]}],
}


@helper.job("work.do")
def research(job):
    return Harness(scripted([reply]), "Quote the supplied material.").run(job)


@maker.job("work.do")
def work(job):
    # The harness encloses the helper reply in a data block. The maker checks against its own source.
    harness = Harness(
        scripted([{"tool": "ask_agent", "arguments": question}, reply]),
        "Use a helper if available. Check its price against the file and answer even if it fails.",
        tools=["ask_agent"],
    )

    @harness.check
    def verified(answer, job):
        return ["Check price"] if answer["parts"][0]["text"] not in job.brief["material"] else []

    return harness.run(job)
