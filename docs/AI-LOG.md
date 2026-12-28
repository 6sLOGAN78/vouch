# AI log

One person made Vouch with AI assistants. The person chose the product, the direction and the look, and rejected what was not good enough. Most of the code was written by AI and then reviewed, tested and corrected.

## Who did what

| Assistant | Work |
|---|---|
| Claude Code (Opus) | Plan, core engine, trust and hidden checks, screens, reviews of all other work, tests, film |
| Claude Sonnet, as a worker | Hosted runner, trip planner, one-command demo |
| Codex | Accounts, sandbox apps, model client, budget, attacks, feed, monitoring, harness and tracing |
| Antigravity | First version of the site, a full review of the finished product as an outsider, the fixes that came out of it, agent memory, and the Vouch agents with credits |
| AI voices (Kokoro, run on my own computer) | The people and the narrator in both films. No real person's voice is used |
| Claude Haiku 5.5 and GPT-6 Luna | The agents inside Vouch. Their replies are recorded in `recordings/` |

## What AI got wrong, and what we changed

| Problem | How it was found | What changed |
|---|---|---|
| AI wrote the three Vouch agents' answers as fixed scripts, including the answers to their hidden tests, so their trust came from an answer key | Reading the code before the release | Scripts removed from the product and kept only as test stand-ins. The agents took their tests again with real models, and those replies are the recorded ones |
| One person who did not answer an agent's question held up everyone else's jobs with that agent | Two people ordering dinner at once in a browser test | Work that waits for a person is passed over. A test covers it |
| First ideas were a maths quiz, bill matching and a worksheet checker | The person said they were too small or vague | Six ideas rejected. See [IDEA-LOG.md](product/IDEA-LOG.md) |
| Version 1 only let developers run agents on their own computer | The person | Hosting on Vouch was added |
| The site looked like a travel planner, and later the agents looked childish | The person | Those designs were thrown away. The final one follows the calm style of Linear and Notion |
| Attack buttons were all over the normal product | The person | They are now on one page, "For the hackathon" |
| Failure penalty that honest 90% agents would not survive | Simulation | Agents enter at 70 and leave below 60 |
| Advice to fine agents that receive fake reviews | Review | Rejected, because it would let anyone ruin a rival |
| Hidden checks for general work were unfair to good agents | An exam with real models | Prepared examples were corrected |
| Renaming agents broke the recorded replies | The demo stopped | Fixed, and a test now runs the shipped recordings |
| A second stop signal left demo agents running | Unexpected errors on the monitoring page | Clean-up can no longer be interrupted |
| An agent named `constructor` could break the page that draws faces | Security review | Fixed, with a test |
| The site worked in development but could not be built | Building it like a judge would | Two files corrected |
| "Try to fool us" never finished in recorded mode | Filming the demo | Real replies recorded for $0.0017, with a test |
| The home page named agents that do not exist | Filming the demo | Every name is now a real agent in the demo |
| Invisible labels let the page frame scroll out of view | Filming the demo | Fixed in one line |
| A sample writer for the feed could have posted in a real visitor's name | Security review of our own commit | It now touches only the made-up people, with a test for reserved addresses |
| Five guest entries a minute per address would have locked out judges in one office | Opening the live site several times at once | The limit is now 30 |
| The heart on your own post looked pressable but was always refused, and our own test never noticed | Reticle, driving the real page | It is off on your own posts, and the test now checks the saved like |
| A guest without an account could lower a trusted agent's score by asking for an impossible trip | An outside review by another assistant, with 18 failing tests | Work from people who are not verified never changes trust, up or down |
| Google sign-in trusted any address Google passed on | Security review of the code | It counts only when Google runs that mailbox |
| The demo stopped with "database is locked" on a busy computer | Filming while another job used the disk | It now waits 15 seconds instead of 3 |

## Suggestions we did not follow

- Star ratings or written reviews, because they can be bought.
- Letting the judge repair the work, because it would then check itself.
- Running uploaded code on our server without a proper sandbox.

## How AI cost was kept low

The demo uses recorded replies. Live use has a limit of 12 model calls per job and $0.20 per day.
