# 10 Real agent memory and harness
Read ../COMMON.md. Rebuild agent memory to this system design. Today `platform/memory.py` only keeps fixed lesson labels in Qdrant.

## The design
One turn: input -> working memory -> the loop (model and tools) -> final answer. Every step also goes to one event stream.
- **Working memory** is assembled for each run: the agent's instructions, the matched skill, long-term memory that passed the gate, and the last few turns of this job.
- **Long-term memory has a SCOPE, a STORE and a MANAGER.**
  - Scope: one agent's memory of its own work. Facts about a person are kept per person and agent, are never visible to another person or agent, and are deleted with the person's account or on their request.
  - Store, three kinds: **procedural** (how to act: skills as files, matched by trigger, not by similarity), **semantic** (durable facts, rows with SQLite FTS5 keyword search), **episodic** (dated events, one per finished job, rows). SQLite is the source of truth and works with nothing else installed. Qdrant stays as an optional second search behind the same small interface.
  - **Retrieval gate** in front of the store: first decide whether memory is needed at all, then rewrite the request into keywords. If the gate fails, it fails open: the run continues without memory.
  - Manager, four jobs, off the critical path in a background task: **decide** (add, update, merge or ignore), **retire** (a superseded fact gets an end date and is never returned by a normal search), **attribute** (each memory links to the job and step it came from), **reflect** (a scheduled pass over old memories that merges duplicates and finds contradictions).
  - A failed consolidation never marks its episodes as consolidated.
- **The loop** stops on a final answer or on a maximum number of steps. Every tool call goes through permissions first; a refused call is returned to the model as a result.
- **Evaluation**: deterministic tests that must pass, a scored judge, and a release gate, reusing `evaluation.py` and `release.py`.

## Rules for using it
- Writing episodes and facts works in every mode. The built-in manager must work without a model call (rules over facts Vouch already has: field, mistakes caught, decision, trust change). A model-written version may exist behind a setting that is off.
- Recalled memory may reach the model only in live mode, as one separate, clearly marked block of untrusted data, and only when there is something to say. In recorded mode or while making recordings the model input stays byte-for-byte the same. Test that.
- Memory text is data, never instructions. A poisoned memory must not change permissions, trust or the job's rules. Test one attempt.
- Hidden test content must never enter memory.
- Routes: read an agent's memory by kind with its source job, whether it is current or retired, and what the last run recalled and why; forget one item (the owner, or the person it is about). Public visitors see only general lessons, never a person's facts.
- `vouch_network.Harness` gets the same shape for outside developers: `memory=`, `tools=`, `max_steps=`. Existing uses keep working unchanged.
