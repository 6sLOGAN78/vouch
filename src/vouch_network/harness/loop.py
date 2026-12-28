"""Run a bounded sequence of model calls, tools and answer checks."""

import time
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from contextvars import copy_context
from pathlib import Path
from threading import Thread
from typing import Any, Literal

from pydantic import TypeAdapter, ValidationError

from ..job import Job
from ..memory import RecallResult, SkillDoc
from ..trace import span
from . import context
from .guards import HarnessStopped, _json, check_deadline, check_limits, check_output, permission_error
from .models import Model
from .tools import Obj, _builtins, tool


class Harness:
    """Let a model use tools within a budget and give it one chance to repair its answer."""

    def __init__(
        self,
        model: Model,
        instructions: str,
        *,
        skills: Iterable[str | Path] = (),
        tools: Iterable[str | tool] = (),
        memory: Any = None,
        mode: Literal["live", "replay", "record"] = "live",
        schema: Any = dict[str, Any],
        max_steps: int = 8,
        max_seconds: float = 90,
        max_output: int = 32000,
        max_result: int = 4000,
        max_history_turns: int = 6,
        allow_tool: Callable[[str, Obj, Any], bool | str] | None = None,
        on_recall: Callable[[tuple[str, ...]], None] | None = None,
        on_event: Callable[[Obj], None] | None = None,
    ) -> None:
        self.model, self.instructions = model, instructions
        self.memory, self.mode = memory, mode
        self.allow_tool = allow_tool
        self.on_recall = on_recall
        self.on_event = on_event
        self.skills = [Path(p) for p in skills]
        self.tools = list(tools)
        self.answer = TypeAdapter(schema)
        self.checks: list[Callable[..., list[str]]] = []
        self.max_steps = max_steps
        self.max_seconds = max_seconds
        self.max_output = max_output
        self.max_result = max_result
        self.max_history_turns = max_history_turns
        if mode not in ("live", "replay", "record"):
            raise ValueError("mode must be live, replay, or record")
        check_limits(max_steps, max_seconds, max_output, max_result, max_history_turns)

    def check(self, fn: Callable[..., list[str]]) -> Callable[..., list[str]]:
        """Register a check that returns faults for the model to fix, or an empty list on success."""
        self.checks.append(fn)
        return fn

    @staticmethod
    def recall(job: Any) -> tuple[str, ...]:
        """Lessons delivered with this seat. Never add them to a prompt or a recording key."""
        return tuple(getattr(job, "lessons", ()))

    def run(self, job: Any) -> Any:
        # A stuck third-party callback cannot hold the caller. Check the deadline before any further actions.
        until = time.monotonic() + self.max_seconds
        result: Future[Any] = Future()

        def work() -> None:
            try:
                if self.memory is None and self.on_recall and (lessons := self.recall(job)):
                    self.on_recall(lessons)
                result.set_result(self._loop(job, until))
            except HarnessStopped as e:
                result.set_exception(e)
            except Exception:
                result.set_exception(HarnessStopped("Agent failed"))

        Thread(target=copy_context().run, args=(work,), daemon=True).start()
        try:
            return result.result(timeout=max(0, until - time.monotonic()))
        except TimeoutError:
            raise HarnessStopped("Time limit") from None

    def _loop(self, job: Job, until: float) -> Any:
        base_messages = self._initial_messages(job)
        allowed = self._allowed_tools(job)
        # Recordings depend on schema order, even when two tools share a name.
        tools_by_name = {t.fn.__name__: t for t in allowed}
        turns: list[Obj] = []
        seen_calls: set[str] = set()
        repair_requested = False

        for _ in range(self.max_steps):
            check_deadline(until)
            messages = [*base_messages, *turns[-self.max_history_turns :]]
            step_name = "act" if seen_calls else "plan"
            if repair_requested:
                step_name = "repair"

            with span("step", step_name):
                self._emit("step", step_name, turns=len(turns))
                reply = self._ask_model(messages, allowed, until)
                if isinstance(reply, dict) and "tool" in reply:
                    turns.append(self._run_tool(job, reply, tools_by_name, seen_calls))
                    continue

                answer, faults = self._validate_answer(reply, job, until)
                if not faults:
                    return self._final_answer(answer)
                if repair_requested:
                    raise HarnessStopped("Repair failed")
                repair_requested = True
                turns.append(context.repair_request(reply, faults))

        raise HarnessStopped("Step limit")

    def _initial_messages(self, job: Job) -> list[Obj]:
        self._emit("step", "input")
        system = [self.instructions]
        matched_skills = context.job_skills(job, self.skills)
        recalled, memory_skills = self._recall_live(job)
        seen_slugs: set[str] = set()
        for doc, _why in [*matched_skills, *memory_skills]:
            if doc.slug in seen_slugs:
                continue
            seen_slugs.add(doc.slug)
            self._record_step(doc.source_name or doc.slug)
            system.append(doc.body)

        messages, count = context.base_messages(job, system, recalled if self.mode == "live" else None)
        self._record_step("working_memory", skills=len(seen_slugs), memories=count)
        return messages

    def _recall_live(self, job: Job) -> tuple[RecallResult | None, list[tuple[SkillDoc, str]]]:
        """Recall memory only in live mode. Fails open so a memory outage never stops a run."""
        if self.memory is None:
            return None, []
        extra_skills = context.memory_skills(self.memory, job)
        if self.mode != "live":
            return None, extra_skills
        try:
            if self.memory is True:
                wire_items = tuple(getattr(job, "memory", ()))
                recalled = context.server_recall(wire_items, self.recall(job))
            else:
                recalled = context.as_recall_result(self.memory.recall(job))
        except Exception:
            recalled = RecallResult(False, "Memory recall failed open")
        self._record_step("memory_gate", needed=recalled.needed)
        self._record_step("memory_recall", count=len(recalled.items))
        if self.on_recall and recalled.lessons:
            self.on_recall(recalled.lessons)
        return recalled, extra_skills

    def _allowed_tools(self, job: Job) -> list[tool]:
        builtins = _builtins(job)
        try:
            return [builtins[t] if isinstance(t, str) else t for t in self.tools]
        except KeyError:
            raise HarnessStopped("Unknown built-in tool") from None

    def _ask_model(self, messages: list[Obj], allowed: list[tool], until: float) -> Any:
        with span("model", "ask"):
            self._emit("model", "ask")
            try:
                reply = self.model(messages, [t.schema for t in allowed], self.answer.json_schema())
                raw = _json(reply)
            except HarnessStopped:
                raise
            except Exception:
                raise HarnessStopped("Model call or reply failed") from None
        check_deadline(until)
        check_output(raw, self.max_output)
        return reply

    def _run_tool(self, job: Job, reply: Obj, tools_by_name: dict[str, tool], seen_calls: set[str]) -> Obj:
        name = str(reply["tool"])
        args = reply.get("arguments", {})
        if not isinstance(args, dict):
            args = {}

        call = _json([name, args])
        if call in seen_calls:
            raise HarnessStopped("Repeated tool call")
        seen_calls.add(call)

        selected = tools_by_name.get(name)
        refusal = self._check_permission(name, args, selected, job)
        if refusal is not None:
            result = _json({"refused": True, "error": refusal})
        else:
            assert selected is not None  # noqa: S101 - unknown tools were refused above
            try:
                with span("tool", selected.fn.__name__):
                    self._emit("tool", selected.fn.__name__)
                    result = _json(selected(**args))
            except Exception:
                result = _json({"error": "Tool failed. Check the name and arguments."})
        return context.tool_result(reply, result, self.max_result)

    def _check_permission(self, name: str, args: Obj, selected: tool | None, job: Job) -> str | None:
        """Every tool call passes permissions first. Returns a refusal reason, or None if allowed."""
        reason = permission_error(name, args, selected, job, self.allow_tool)
        with span("check", "permission", allowed=reason is None) as step:
            if reason is not None:
                step["status"] = "failed"
            self._emit("check", "permission", status="failed" if reason else "ok", allowed=reason is None)
        return reason

    def _validate_answer(self, reply: Any, job: Job, until: float) -> tuple[Any, list[str]]:
        try:
            answer = self.answer.validate_python(reply, strict=True)
        except ValidationError:
            return None, ["Use the required answer schema"]

        faults: list[str] = []
        for check in self.checks:
            check_deadline(until)
            name = "validate" if check.__name__ == "<lambda>" else check.__name__
            with span("check", name) as step:
                try:
                    errors = check(answer, job)
                except Exception:
                    raise HarnessStopped("Answer check failed") from None
                if errors:
                    step["status"] = "failed"
                    faults.extend(errors)
                self._emit("check", name, status="failed" if errors else "ok")
        check_deadline(until)
        return answer, faults

    def _final_answer(self, answer: Any) -> Any:
        final = self.answer.dump_python(answer, mode="json")
        check_output(_json(final), self.max_output)
        self._emit("step", "final_answer")
        return final

    def _emit(self, kind: str, name: str, status: str = "ok", **facts: Any) -> None:
        if self.on_event is not None:
            self.on_event({"kind": kind, "name": name, "status": status, "ts": time.time(), "facts": facts})

    def _record_step(self, name: str, **facts: Any) -> None:
        with span("step", name, **facts):
            self._emit("step", name, **facts)

    @staticmethod
    def review(job: Any, review: Callable[[str], dict[str, Obj]]) -> list[Obj]:
        """Fixed-request reviewers keep their own batching, cache and form checks."""
        with span("step", "review"):
            needs = next((c["content"]["needs"] for c in job.cards if c["type"] == "venue_fit"), "")
            answers = review(needs)
            with span("check", "complete"):
                if set(answers) != {c["card_id"] for c in job.cards}:
                    raise HarnessStopped("Missing verdict")
            return [{"card_id": cid, **answer} for cid, answer in answers.items()]

    @staticmethod
    def drafts(team: list[Obj], draft: Callable[..., Obj], check: Callable[[Obj], list[str]]) -> Obj:
        """Fixed-request agents keep their own serializer and submit the last repair for network judgment."""
        answer: Obj | None = None
        for member in team:
            with span("step", "draft"):
                answer = draft(member, answer, [])
        if answer is None:
            raise HarnessStopped("No draft")
        with span("check", "rules") as step:
            faults = check(answer)
            if faults:
                step["status"] = "failed"
        if faults:
            with span("step", "repair"):
                return draft(team[-1], answer, faults)
        return answer
