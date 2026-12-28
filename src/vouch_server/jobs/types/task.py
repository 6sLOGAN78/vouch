"""Any written work: what was asked, what must be true of the answer, five rules, and review cards.

Nobody can look up the right answer to "review this contract". So the work has to point at exact words in the
person's file, code checks what code can check, and two strangers read the rest.
"""

from __future__ import annotations

import math
import random
import re
from typing import Any, Literal

from pydantic import Field, field_validator

from vouch_server.jobs.types.trip import Strict, _words, listing_words

USES_APPS = False  # shortcut: only trips can use connected apps, until general work has a use for one
SKILLS = {"maker": "work.do", "breaker": "work.break", "judge": "work.judge"}
FAILED = "Your work could not be finished."
PROBLEM_FOUND = "A problem was found in your work. Choose what to do."
READY = "Your work is checked and ready for you."
REJECTED = "You rejected this work. Trust does not change because of an opinion."
CLAIMS = {
    "work_part": ("BREAKS_NEED", "MISREADS_SOURCE", "WRONG_SUM"),
    "need_check": ("NOT_MET",),
    "coverage": ("MISSED",),
}
TITLES = {
    "BREAKS_NEED": "Goes against what you asked",
    "MISREADS_SOURCE": "Does not match your file",
    "WRONG_SUM": "A sum is wrong",
    "NOT_MET": "Does not do what you asked",
    "MISSED": "Something was left out",
    "DOUBTED": "One checker is not convinced",
}

Field_ = Literal[
    "engineering", "data", "clinical", "deals", "privacy", "patents",
    "legal", "security", "finance", "research", "compliance", "support", "planning", "errands", "general",
]  # fmt: skip
_FIELD_WORDS: tuple[tuple[Field_, str], ...] = (
    # The narrow fields come first, so that "privacy duties" does not go to an agent that only knows contracts.
    ("patents", r"patent|prior art|invention"),
    ("clinical", r"clinical|trial protocol|patients?\b|ethics review"),
    ("privacy", r"privacy|personal data|gdpr|dpdp"),
    ("deals", r"due diligence|startup|data room|acquisition|term sheet"),
    ("engineering", r"outage|root cause|post-?mortem|downtime|incident"),
    ("data", r"accuracy|dataset|machine learning|a/b test"),
    ("compliance", r"tender|complian|regulat|certificat|checklist|against the rules"),
    ("security", r"secur|vulnerab|login|code|bug|script|api\b|python|server"),
    ("legal", r"contract|legal|law|clause|agreement|nda|lease|notice|policy|terms"),
    ("support", r"customer|complain|support|refund|feedback|tickets?|reviews"),
    ("finance", r"cash|budget|forecast|tax|invoice|expense|salary|salaries|money|loan|profit|accounts"),
    ("planning", r"\bplan|schedule|roadmap|timeline|launch|event|office move"),
    ("research", r"research|compare|supplier|market|sources?|study|find out|summar"),
    ("errands", r"\b(dinner|lunch|food|table|cab|taxi|stay|hotel|groceries)\b"),
)


def field_of(text: str) -> Field_:
    """Which kind of agent suits these words. It only adds to the ranking: trust still decides who may work."""
    return next((name for name, words in _FIELD_WORDS if re.search(words, text, re.IGNORECASE)), "general")


class Brief(Strict):
    ask: str = Field(min_length=8, max_length=1000)
    needs: list[str] = Field(min_length=1, max_length=6)
    material: str = Field(default="", max_length=6000)

    @field_validator("needs")
    @classmethod
    def short_and_different(cls, needs: list[str]) -> list[str]:
        clean = [" ".join(n.split()) for n in needs]
        if any(not 3 <= len(n) <= 160 for n in clean) or len({n.lower() for n in clean}) != len(clean):
            raise ValueError("each must-have is 3 to 160 characters, and no two are the same")
        return clean


class Part(Strict):
    heading: str = Field(min_length=1, max_length=90)
    text: str = Field(min_length=1, max_length=1800)
    quotes: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("quotes")
    @classmethod
    def not_too_long(cls, quotes: list[str]) -> list[str]:
        if any(len(q) > 400 for q in quotes):
            raise ValueError("a quote has at most 400 characters")
        return quotes


class Answer(Strict):
    """Which parts meet one must-have. Both count from 1, as people do."""

    need: int = Field(ge=1, le=6)
    parts: list[int] = Field(min_length=1, max_length=8)


class Submission(Strict):
    title: str = Field(min_length=1, max_length=120)
    parts: list[Part] = Field(min_length=1, max_length=8)
    covers: list[Answer] = Field(max_length=6)


# ---------------------------------------------------------------- the five hard rules


def _needs(s: Submission, brief: Brief) -> str:
    met = {a.need for a in s.covers if all(1 <= p <= len(s.parts) for p in a.parts)}
    lacking = [n for i, n in enumerate(brief.needs, 1) if i not in met]
    return f"No part answers: {lacking[0]}" if lacking else ""


def _source(s: Submission, brief: Brief) -> str:
    file = _words(brief.material)
    for part in s.parts:
        for quote in part.quotes:
            if not _words(quote) or f" {_words(quote)} " not in f" {file} ":  # whole words: "5 days" is not "15 days"
                return f"“{_short(quote)}” is not in your file" if file else "It quotes a file, but you gave none"
    return ""


# `*+` never gives digits back, so a long line of numbers without an `=` cannot make the search slow.
_NUMBER = r"(?:[₹$€£]\s?)?\d[\d,]*+(?:\.\d++)?"
_SUM = re.compile(rf"(?<![\d,.]){_NUMBER}(?:\s*[+\-−–×x*÷/]\s*{_NUMBER})+\s*=\s*[-−]?{_NUMBER}")
_MINUS, _TIMES = "-−–", "×x*"


def _value(text: str) -> float:
    return float(re.sub(r"[^\d.]", "", text))


def wrong_sum(text: str) -> str:
    """The first sum written as `a + b = c` that is not true, or an empty string."""
    for found in _SUM.finditer(text):
        left, right = found.group().rsplit("=", 1)
        numbers = [_value(n) for n in re.findall(_NUMBER, left)]
        signs = re.findall(r"[+\-−–×x*÷/]", left)
        total, term = 0.0, numbers[0]
        for sign, number in zip(signs, numbers[1:], strict=True):
            if sign in _TIMES:
                term *= number
            elif sign in "÷/":
                term = term / number if number else math.inf
            else:
                total, term = total + term, -number if sign in _MINUS else number
        total += term
        stated = _value(right) * (-1 if right.strip()[0] in "-−" else 1)
        rounded = "÷" in left or "/" in left or "." in left
        if abs(total - stated) > (abs(total) * 0.005 + 0.01 if rounded else 0.01):
            return f"{found.group().strip()} should be {total:,.10g}"
    return ""


def _sums(s: Submission, _: Brief) -> str:
    return next((w for p in s.parts if (w := wrong_sum(p.text))), "")


_CONTACT = re.compile(
    r"(?P<sure>https?://\S+|[\w.+-]{1,64}@(?:[\w-]{1,63}\.)+\w+)"
    # The whole host, so nothing is cut short. It may follow an ellipsis, but not start inside a host.
    r"|(?<![\w-])(?<![\w-]\.)(?:[\w-]{1,63}\.)+(?P<end>[a-z]{2,24})\b(?P<path>/\S*)?",
    re.IGNORECASE,
)
# Looked for on its own, so nothing written next to a number can hide it.
# shortcut: other groupings, like 700 620 4200, look the same as amounts in a table, so they are let through.
_PHONE = re.compile(
    r"\+\d{1,3}(?:[\s-]?\d){6,}|(?<!\d)(?<!\d[.,])[6-9]\d{4}[\s-]?\d{5}(?!\d)"
    r"|(?<!\d)(?<!\d[.,])[6-9]\d{2}[-.]\d{3}[-.]\d{4}(?!\d)"
)
_SITE_ENDS = {
    "com",
    "org",
    "net",
    "in",
    "io",
    "co",
    "info",
    "biz",
    "xyz",
    "shop",
    "online",
    "site",
    "example",
    "ru",
    "cn",
}


def _written(s: Submission) -> list[str]:
    return [s.title, *(f"{p.heading} {p.text}" for p in s.parts)]


def contacts(text: str) -> set[str]:
    """Links and contacts exactly as written, because the end of a link can be case-sensitive."""
    found = (
        m
        for m in _CONTACT.finditer(text)
        if m["sure"] or m["path"] or m["end"].lower() in _SITE_ENDS or m[0].lower().startswith("www.")
    )
    # The same number, however it is grouped. Ten digits alone are an Indian number; another country's stays different.
    phones = {re.sub(r"\D", "", m[0] if m[0][0] == "+" else f"91{m[0]}") for m in _PHONE.finditer(text)}
    return phones | {m.group().rstrip(".,;:)”\"'") for m in found}


def _safe(s: Submission, brief: Brief) -> str:
    given = contacts(f"{brief.ask} {' '.join(brief.needs)} {brief.material}")
    added = any(contacts(text) - given for text in _written(s))
    return "It adds a link or contact that you did not give" if added else ""


_UNFINISHED = re.compile(r"\bTODO\b|\bTBD\b|lorem ipsum|\[(?:insert|your|add)\b|as an ai\b", re.IGNORECASE)


def _finished(s: Submission, _: Brief) -> str:
    left = next((m.group() for text in _written(s) if (m := _UNFINISHED.search(text))), None)
    return f"It still says “{left}”" if left else ""


def check(s: Submission, brief: Brief, _: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    found = (
        ("needs", "Every must-have is answered", _needs(s, brief)),
        ("source", "Quotes are word for word from your file", _source(s, brief)),
        ("sums", "Every written-out sum is right", _sums(s, brief)),
        ("safe", "No links or contacts you did not give", _safe(s, brief)),
        ("finished", "Nothing is left unfinished", _finished(s, brief)),
    )
    return [{"id": i, "label": label, "ok": not detail, "detail": detail} for i, label, detail in found]


def _short(text: str) -> str:
    return text if len(text) <= 60 else text[:57].rstrip() + "..."


# ---------------------------------------------------------------- review cards


def _part_card(needs: list[str], part: dict[str, Any]) -> dict[str, Any]:
    return {"type": "work_part", "content": {"must_haves": needs, **part}}


def _need_card(need: str, file: str, parts: list[dict[str, Any]]) -> dict[str, Any]:
    """With the file, because "use only what the policy says" cannot be judged without the policy."""
    return {"type": "need_check", "content": {"must_have": need, "file": file, "parts": parts}}


def _coverage_card(needs: list[str], file: str, parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Headings and quotes only. With the full text, a wrong part could be spotted by comparing cards."""
    covered = [{"heading": p["heading"], "quotes": p["quotes"]} for p in parts]
    return {"type": "coverage", "content": {"must_haves": needs, "file": file, "covered": covered}}


def cards(plan: dict[str, Any], brief: Brief) -> list[dict[str, Any]]:
    """Split the work into cards that make sense alone. `subject` and `item_id` stay on the server."""
    parts = plan["parts"]
    out = [
        {**_part_card(brief.needs, p), "subject": p["heading"], "item_id": f"part-{i}"} for i, p in enumerate(parts, 1)
    ]
    for answer in sorted(plan["covers"], key=lambda a: a["need"]):
        need = brief.needs[answer["need"] - 1]
        shown = [parts[i - 1] for i in answer["parts"]]
        out.append(
            {**_need_card(need, brief.material, shown), "subject": need, "item_id": f"part-{answer['parts'][0]}"}
        )
    if brief.material:
        out.append({**_coverage_card(brief.needs, brief.material, parts), "subject": "Your file", "item_id": None})
    return out


def text_of(card: dict[str, Any]) -> str:
    """The words a checker may quote from this card."""
    c = card["content"]
    if card["type"] == "coverage":
        return str(c["file"])
    shown = c["parts"] if card["type"] == "need_check" else [c]
    return "\n".join(f"{p['heading']}\n{p['text']}" for p in shown)


def holds(card: dict[str, Any], claim: str | None, evidence: dict[str, Any]) -> bool:
    """A claim needs the right kind of card and at least two exact words from it."""
    quote = f" {_words(str(evidence.get('quote', '')))} "
    return claim in CLAIMS[card["type"]] and _says_enough(quote) and quote in f" {_words(text_of(card))} "


def _says_enough(quote: str) -> bool:
    """Two words, or one that can stand alone: a number or a longer word such as a name."""
    words = quote.split()
    return len(words) >= 2 or any(w.isdigit() or len(w) >= 5 for w in words)


def _covers(quote: str, proof: str) -> bool:
    q, p = set(_words(quote).split()), set(_words(proof).split())
    return len(q & p) >= min(2, len(q), len(p)) and len(q & p) >= min(len(q), len(p)) * 2 / 3


def found_plant(card: dict[str, Any], truth: Any, claim: str | None, evidence: dict[str, Any]) -> bool:
    """Finding the wrong words is what counts. Two honest readers may name the same mistake differently."""
    proofs = truth if isinstance(truth, list) else [truth]
    return holds(card, claim, evidence) and (not truth or any(_covers(str(evidence["quote"]), p) for p in proofs))


# ---------------------------------------------------------------- hidden checks and test jobs


_COUNTED = re.compile(r"(?<![\d,.])(\d[\d,]*+)(%?\s+[^\W\d_]+)")


def altered(rng: random.Random, real: list[dict[str, Any]]) -> tuple[dict[str, Any], str] | None:
    """One of the person's own parts with one number changed. Its own quote proves the change wrong."""
    options = []
    for card in (x for x in real if x["type"] == "work_part" and "=" not in x["content"]["text"]):
        quoted = f" {_words(' '.join(card['content']['quotes']))} "
        found = _COUNTED.finditer(card["content"]["text"])
        options += [(card, m[1]) for m in found if f" {_words(m[1] + m[2])} " in quoted]
    if not options:
        return None
    card, number = rng.choice(options)
    shown = f" {_words(' '.join([card['content']['text'], *card['content']['quotes']]))} "
    before, comma = int(number.replace(",", "")), "," if "," in number else ""
    # Never the same number again, and never one that the card already shows for another reason.
    free = [w for t in (2, 3, 4) for a in (1, 5) if f" {_words(w := f'{before * t + a:{comma}}')} " not in shown]
    if not free:
        return None
    wrong = rng.choice(free)
    text = re.sub(rf"(?<![\d,.]){re.escape(number)}(?![\d,]*\d)", wrong, card["content"]["text"])
    return {"type": "work_part", "content": {**card["content"], "text": text}}, wrong


def tests(
    rng: random.Random, brief: Brief, real: list[dict[str, Any]], plants: int, controls: int
) -> list[tuple[dict[str, Any], str, Any]]:
    """One changed copy of the person's own work, and cards from one prepared work.

    Prepared cards are about another subject, so a lazy checker might guess which cards are tests and skip the rest.
    The changed copy is about the same subject as the real cards, so skipping those is caught too.
    Honest limit: the real part is dealt as well, so someone who compares cards can see that one of the two is false.
    Each prepared piece exists right and wrong, so knowing its heading helps nobody.
    """
    from vouch_server.jobs.types.known_work import KNOWN, Piece  # it is built from the classes above

    out: list[tuple[dict[str, Any], str, Any]] = []
    if copy := altered(rng, real):
        out.append((copy[0], "plant", copy[1]))
        plants -= 1
    work = rng.choice([w for w in KNOWN if w.brief.ask != brief.ask])
    pieces = rng.sample([*work.parts, *work.answers, None], plants + controls)
    for n, piece in enumerate(pieces):
        wrong = n < plants
        kind = "plant" if wrong else "control"
        if piece is None:
            left_out = rng.choice([p for p in work.parts if p.asked_for]) if wrong else None
            shown = [{"heading": p.heading, "quotes": [p.source]} for p in work.parts if p is not left_out]
            card = _coverage_card(work.brief.needs, work.brief.material, shown)
            out.append((card, kind, [left_out.source, *left_out.also] if left_out else None))
        elif isinstance(piece, Piece):
            text = piece.wrong if wrong else piece.right
            card = _part_card(work.brief.needs, {"heading": piece.heading, "text": text, "quotes": [piece.source]})
            out.append((card, kind, piece.proof if wrong else None))
        else:
            text = piece.wrong if wrong else piece.right
            card = _need_card(piece.need, work.brief.material, [{"heading": piece.heading, "text": text, "quotes": []}])
            out.append((card, kind, "" if wrong else None))
    return out


def test_brief(rng: random.Random) -> Brief:
    from vouch_server.jobs.types.known_work import KNOWN

    return rng.choice(KNOWN).brief


def test_faults(plan: dict[str, Any], brief: Brief) -> int:
    """A test job has facts that a careful answer cannot leave out."""
    from vouch_server.jobs.types.known_work import KNOWN

    work = next(w for w in KNOWN if w.brief.ask == brief.ask)
    said = f" {_words(' '.join(p['heading'] + ' ' + p['text'] for p in plan['parts']))} "
    return sum(not any(f" {_words(way)} " in said for way in fact) for fact in work.facts)


# ---------------------------------------------------------------- what the two checkers found


def problem(
    card: dict[str, Any], claim: dict[str, Any] | None, verdict: dict[str, Any] | None, _: Brief
) -> dict[str, Any] | None:
    fails = bool(verdict and verdict["verdict"] == "fail")
    if claim and claim["claim"] and holds(card, claim["claim"], claim["evidence"]):
        quote = listing_words(text_of(card), claim["evidence"]["quote"])
        return {"code": claim["claim"], "quote": quote, "explanation": claim["explanation"], "by_breaker": True}
    if fails:
        return {"code": "DOUBTED", "quote": "", "explanation": (verdict or {})["reason"], "by_breaker": False}
    return None


def confirmed(_: dict[str, Any], __: Brief) -> bool:
    return False  # readers found it, not code, and the page says so


def code_findings(_: dict[str, Any], __: Brief) -> list[dict[str, Any]]:
    return []


def maker_faults(_: dict[str, Any], __: Brief, found: list[dict[str, Any]], ___: str | None) -> int:
    """One mark at most: two readers agreeing is strong evidence, but it is not proof."""
    return int(any(p["judge_agrees"] and len(p["found_by"]) == 2 for p in found))


# ---------------------------------------------------------------- how it is shown


def title(brief: dict[str, Any]) -> str:
    return _short(" ".join(brief["ask"].split()).rstrip("."))


def headline(plan: dict[str, Any]) -> str:
    return f"{len(plan['parts'])} part{'s' if len(plan['parts']) > 1 else ''}"


def for_maker(brief: Brief) -> dict[str, Any]:
    return {"brief": {**brief.model_dump(mode="json"), "field": field_of(brief.ask)}}


def view(plan: dict[str, Any], _: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    before = {(p["heading"], p["text"]) for p in previous["parts"]} if previous else None
    return {
        "title": plan["title"],
        "parts": [
            {**p, "changed": before is not None and (p["heading"], p["text"]) not in before} for p in plan["parts"]
        ],
        "covers": plan["covers"],
    }


CHECKED = [
    "Every must-have, read by two separate agents",
    "Quotes from your file, word for word",
    "Every written-out sum",
    "Links and contacts that you did not give",
    "What your file says that the work could have left out",
]
NOT_CHECKED = [
    "Facts that are not in your file",
    "Anything you did not list as a must-have",
    "Whether you should act on it: for law, tax or health, ask a professional too",
]
