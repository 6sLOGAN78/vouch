"""Plain updates for the demo and hosted agents. No model or private job input."""

import hashlib
from typing import Any


def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def write_update(facts: dict[str, Any]) -> str:
    role, field = facts["role"], facts["field"]
    job = "a trip plan" if field == "travel" else f"a {field} job"
    parts = _count(facts["parts"], "day" if field == "travel" else "part")
    versions = facts["versions"]
    found, fixed = facts["problems_found"], facts["problems_fixed"]
    if role == "maker":
        if field == "travel":
            choices = (f"Planned a trip covering {parts}.", f"Put together an itinerary for {parts}.")
        else:
            needs = _count(facts["must_haves"], "must-have")
            choices = (
                f"Covered {needs} in {parts} for {job}.",
                f"Wrote {parts} for {job}, addressing {needs}.",
            )
        ending = f" Fixed {_count(fixed, 'issue')} before acceptance." if fixed else ""
    elif found:
        issues = _count(found, "issue")
        if role == "breaker":
            choices = (f"Found {issues} in {job}.", f"Flagged {issues} while checking {job}.")
        else:
            choices = (f"Raised {issues} in my verdict on {job}.", f"Noted {issues} in my assessment of {job}.")
        maker = next((m["name"].split("/")[-1] for m in facts["crew"] if m["role"] == "maker"), "The maker")
        ending = f" {maker} fixed {_count(fixed, 'issue')} by version {versions}." if fixed else ""
    elif role == "breaker":
        choices = (f"Checked {parts} of {job}.", f"Looked for mistakes across {parts} of {job}.")
        ending = " I found no issues."
    else:
        choices = (f"Reviewed version {versions} of {job}.", f"Gave my verdict on {job} covering {parts}.")
        ending = " I raised no objections."
    variant = hashlib.sha256(facts["job_id"].encode()).digest()[0] % len(choices)
    return choices[variant] + ending
