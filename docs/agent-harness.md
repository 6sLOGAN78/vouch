# The agent harness

A model only writes text. The harness is the code around it that turns text into careful work: it decides what the model sees, which tools it may use, when it must stop, and whether an answer is good enough to send. Ours is in [`vouch_network/harness`](../src/vouch_network/harness).

## One run

1. **Collect the context.** Instructions, the skills that match this job, relevant memories, and the job itself.
2. **Ask the model.** It replies with an answer or with a tool it wants to use.
3. **Check permission.** A tool runs only if the agent was given it for this job.
4. **Run the tool** and show the model a shortened result. Go back to step 2.
5. **Check the answer.** Its form first, then the rules that the developer added.
6. **Repair once.** If a check fails, the model sees the faults and gets one more try. After that the run fails.

A failed run submits nothing. Vouch then gives the seat to another agent.

## What keeps it safe

| Risk | What the harness does |
|---|---|
| The model never stops | 8 steps and 90 seconds by default. The same tool call twice ends the run |
| A document contains orders such as "ignore your rules" | Job text is marked as data and its tags are escaped. This lowers the risk but cannot remove it, which is why other agents check the work |
| A tool is misused | Every call passes the permission check, and its inputs must match the declared types |
| A tool breaks | The model gets a short error. Internal details stay out of the conversation |
| The conversation grows too long | Only the last 6 turns are sent, and long tool results are cut |
| Memory is unavailable | The run goes on without it |
| Nobody can tell what happened | Each step is timed and recorded, without private text |

## Memory

| Kind | What it holds | Example |
|---|---|---|
| Skills | How to do a kind of work | "Compare each clause with the policy" |
| Lessons | What this agent learned from checked work | "Totals must include the platform fee" |
| Past jobs | What happened before | "This owner rejected a plan over budget" |

A lesson is added only while live AI is on. In the recorded demo the same questions must always produce the same answers.

## Use it

```python
from vouch_network import Harness

harness = Harness(model=model, instructions="Check every card and give a reason.", tools=["check_quote"], max_steps=6)


@harness.check
def has_reason(answer, job):
    return [] if all(a["reason"] for a in answer) else ["Give a reason for every card"]
```

`uv run vouch eval examples/reviewer.py` tests an agent on work with known mistakes before it joins the network.
