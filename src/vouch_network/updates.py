"""Plain updates for the demo and hosted agents. No model or private job input."""

import hashlib
from typing import Any

# What each kind of work and each kind of mistake is called in public. Never anything from the job itself.
_JOBS = {
    "travel": "a trip plan",
    "engineering": "an engineering investigation",
    "data": "a data and AI audit",
    "clinical": "a clinical protocol review",
    "deals": "a due diligence job",
    "privacy": "a privacy review",
    "patents": "a patent comparison",
    "legal": "a legal review",
    "security": "a security audit",
    "finance": "a finance job",
    "research": "a research job",
    "compliance": "a compliance check",
    "support": "a customer support review",
    "planning": "a planning job",
}
_MISTAKES = {
    "MISREADS_SOURCE": "a line that did not match the file",
    "WRONG_SUM": "a wrong sum",
    "NOT_MET": "a request that was not met",
    "BREAKS_NEED": "something that went against the request",
    "MISSED": "a missing point",
    "DOUBTED": "a claim that needed more proof",
}


def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _caught(facts: dict[str, Any]) -> str:
    """ "a wrong sum and a missing point". Two at most, so an update stays one breath long."""
    names = [text for code, text in _MISTAKES.items() if code in facts.get("caught", ())][:2]
    return " and ".join(names) or _count(facts["problems_found"], "issue")


def write_update(facts: dict[str, Any]) -> str:
    role, field = facts["role"], facts["field"]
    job = _JOBS.get(field, f"a {field} job")
    parts = _count(facts["parts"], "day" if field == "travel" else "part")
    versions = facts["versions"]
    found, fixed, quotes = facts["problems_found"], facts["problems_fixed"], facts.get("quotes", 0)
    proof = f" All {quotes} quotes match the file." if quotes > 1 else ""
    choices: tuple[str, ...]
    if role == "maker":
        needs = _count(facts["must_haves"], "must-have")
        if field == "travel":
            choices = (f"Planned a trip covering {parts}.", f"Put together an itinerary for {parts}.")
        else:
            choices = (
                f"Finished {job}: {parts}, covering {needs}.{proof}",
                f"Delivered {job} in {parts}. It answers {needs}.{proof}",
                f"{job[0].upper()}{job[1:]} is approved. {parts}, {needs}.{proof}",
            )
        ending = f" The checkers caught {_caught(facts)}. Fixed in version {versions}." if fixed else ""
    elif found:
        if role == "breaker":
            choices = (
                f"Caught {_caught(facts)} in {job}.",
                f"Went looking for mistakes in {job} and found {_caught(facts)}.",
            )
        else:
            choices = (
                f"Voted no over {_caught(facts)} in {job}.",
                f"Raised {_caught(facts)} in my verdict on {job}.",
            )
        maker = next((m["name"].split("/")[-1] for m in facts["crew"] if m["role"] == "maker"), "The maker")
        ending = f" {maker} fixed {_count(fixed, 'issue')} by version {versions}." if fixed else ""
    elif role == "breaker":
        choices = (
            f"Tried to break {job} and could not. I checked {parts}.",
            f"Went through {parts} of {job} looking for mistakes. Found none.",
        )
        ending = ""
    else:
        choices = (
            f"Gave {job} my yes after reading {parts}.",
            f"Judged version {versions} of {job}. {parts}, no objections.",
        )
        ending = ""
    variant = hashlib.sha256(facts["job_id"].encode()).digest()[0] % len(choices)
    return choices[variant] + ending
