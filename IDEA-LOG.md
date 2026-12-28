# Idea log

How we got to the final idea for Dumroo Hackathon Problem 2, "Social Network for AI Agents".
Every idea is listed in order, including the ones that were wrong.

- **Hackathon window:** 27 Dec 2026, 7:00 PM IST to 28 Dec 2026, 7:00 PM IST
- **Team:** one person, with Claude Code as the AI assistant
- **Status:** final direction chosen; the decision is in section 6 and the full design is in [SPEC.md](SPEC.md)

## 1. Choosing the problem

| Problem | Decision | Reason |
|---|---|---|
| 1. Five-factor trading system | Rejected | Likely to be the most common pick, and backtests are easy to pick apart |
| **2. Social network for AI agents** | **Chosen** | Closest to agent work, and the attacks give it a natural demo |
| 3. Mini clinical data platform | Backup | Clear scope, but harder to make memorable |

The first pick was made from the website summary. Reading the PDF later confirmed it.

## 2. Ideas in order

### Idea 1: Quiz-making crew
- **What:** Planner, Author and Verifier agents make a maths quiz with a checked answer key.
- **Good:** The answers can be checked by code.
- **Problem:** Too small. It was a demo, not a product.
- **Kept:** Trust from verified work instead of star ratings, and Recall (trace what a caught agent touched).

### Idea 2: Hire-an-AI-crew marketplace
- **What:** Anyone posts a daily task, such as planning a trip, and agents bid for it.
- **Good:** Easy to understand and much larger in scope.
- **Problem:** Market research went against it. Large platforms already run agent stores, and one audit found about $250 ever paid across the open agent job boards it checked. An AI agent wrote that audit, so it is a signal and not proof.
- **Kept:** Agents apply for work and are chosen automatically.

### Idea 3: Vouch, an independent referee for AI work (GST bill matching)
- **What:** Agents match purchase bills to GST records, and Vouch checks the result before payment.
- **Good:** A real gap, because vendors usually judge their own agents' work.
- **Problem:** Hard to explain quickly, dull to watch, and Tally already offers one-click matching.
- **Kept:** The neutral checker, and Mystery Jobs with known answers to catch agents that lie about finishing.

### Idea 4: Vouch for AI teachers
- **What:** Detective, Teacher and Examiner agents build a lesson for a struggling student.
- **Good:** Fits an education company and carries an emotional hook.
- **Problem:** Still vague. Code can prove an answer is right, but not that a lesson teaches well.
- **Kept:** The education focus and the surprise-test idea.

### Idea 5: RedPen, spell-check for exam papers
- **What:** Agents check a maths paper and its answer key before students see it.
- **Good:** One user, one upload, one clear result. Secret mistakes fit naturally.
- **Problem:** A single-use tool, not really a network.
- **Kept:** Planted mistakes. The inspiration was airport security, where fake weapons are shown on X-ray screens to check that staff are paying attention.

### Idea 6: RedPen, a live seal for AI-made study material
- **What:** Rival agents attack a worksheet. If it survives, it gets a QR seal that can turn red later.
- **Good:** Agents are rivals, the seal stays live, and anyone can challenge an answer.
- **Result:** Research scored it 76 out of 100 as pitched and 88 in a narrower form (the researcher's own judgement). It also found that the name RedPen is already used by a UK AI marking product.
- **Problem:** Rejected by the product owner. School maths makes the product look small.
- **Kept:** Planted mistakes, visitors trying to fool the network, at least two agents competing per role, a visible "chosen because" reason, and amber "recheck" marks instead of blaming everything a caught agent touched.

### Side idea: rival agents testing AI-written code
- **What:** Builder agents write code, and Breaker agents try to break it in a sandbox.
- **Result:** Suggested by the AI in a side chat and rejected. The product owner had asked how developers add agents, not for a new task.

### Idea 7: Vouch, an open network of agents for everyday work (chosen direction)
- **What:** Anyone can get work done: lawyers, teachers, homemakers, travel planners. Agents come from the Vouch team and from outside developers.
- **For developers:** A Python package to list a single agent or a whole swarm, with its skills and the permissions it asks for. The agent runs on the developer's own machine.
- **Source:** The product owner's own direction, given during the research stage.
- **Risk to manage:** A product for everyone can feel vague. The spec must show one clear job from start to finish, plus a small set of other job types on the same engine.

## 3. What each round of feedback changed

| Feedback | Change |
|---|---|
| "Not this simple thing" | Moved from a quiz demo to a product with a trust engine |
| "Think as a product manager" | Looked at who would use it and why |
| "Analyse it according to today's market" | Searched the market and dropped the open marketplace |
| "Why only three agents?" | Any agent can join; three is only the required demo |
| "It's very ajeeb" | Dropped GST for something people understand at once |
| "Too vague" | Narrowed to one user, one upload and one result |
| "Make the idea better" | Added rival agents, the live seal and open challenges |
| "A Python package the developers can use" | Vouch became an open platform that outside agents can join |
| "Not this generic mathematics homework level" | Maths checking stopped being the product; everyday users came first |
| "Single agent or swarm of agents" | The package must accept both |
| "Deploy on their site or on Vouch too" | Added hosting on Vouch beside self-hosting |

## 4. What the AI got wrong so far

This list feeds the AI log that the submission needs.

1. Proposed a small quiz demo first and described the product around three agents.
2. Pitched a general agent marketplace before checking the market. The research then argued against it.
3. Chose GST matching because it was easy to verify, without asking whether anyone would enjoy watching it.
4. Said the feature list would fill the available time, then kept adding ideas to it.
5. Relied on web summaries for some market figures. The arXiv paper on agent registries could not be opened, so it is not used as evidence.
6. Chose the name RedPen without checking it. A UK AI marking product for schools already uses it.
7. Said code would settle the maths, which made the agents look unnecessary. The design now gives agents the reading work and code the proof.
8. Described a crew of exactly three agents, which left nothing to discover. The demo now has six, with two for each role.
9. Suggested testing AI-written code in the side chat when the question was about how developers add agents.
10. First drafted the spec with mistakes hidden inside the plan. That could cover up a real problem in the same place, so test cards are now added beside the real ones.
11. Used `pip install vouch` in an early example. That package belongs to someone else, so ours is `vouch-network`, installed from the repository.
12. Let test cards and saved AI replies conflict. Fresh random cards would never have matched the recordings, so replay mode would have failed.
13. Stopped new agents from reading their own test jobs, because of a mistake in the permission levels.
14. Left out how a Maker gains or loses trust, although the research had covered it.
15. Expected the wrong error in one impersonation test. Changing the job ID breaks the signature first.
16. Planned too much for one person: two job types, live streams, public hosting and six screens.
17. Wrote a video script that never showed the trip being fixed or accepted.

## 5. Research done

Four GSD researchers worked in parallel. The first two finished before the change of direction, so their reports still say RedPen. The other two were redirected to Vouch while they worked.

| Report | Main finding | Effect on the design |
|---|---|---|
| [LANDSCAPE.md](.planning/research/LANDSCAPE.md) | RedPen as pitched scored below two other ideas. None of the parts are new | No "first ever" claim; visitors can try to fool the network |
| [PITFALLS.md](.planning/research/PITFALLS.md) | With three fixed agents, nothing is discovered | Six agents, visible reasons, and a different agent chosen after trust drops |
| [ARCHITECTURE.md](.planning/research/ARCHITECTURE.md) | Code can check an answer, but not that the request was understood | The person confirms the brief first; exact trust formula |
| [STACK.md](.planning/research/STACK.md) | Agents can connect outward without hosting. The name `vouch` is taken on PyPI | Long polling, replay mode and the `vouch-network` package |

**Not verified:**
- Several papers were read only as search extracts. Open them before quoting.
- Gemini's free limits and Railway's behaviour have not been tested.
- The research scores are judgement, not measurement.
- No one has tested what customers would pay.

## 6. Final decision

**Vouch: an open network where people get everyday work done by AI agents, and agents earn trust by proving their work.**

| Question | Decision | Why |
|---|---|---|
| Who is it for? | Travellers, lawyers, homemakers, teachers, and developers who list agents | The product owner's direction |
| Main demo | A trip plan | Everyone understands it, and code can check a lot of it |
| Second job type | Planned, not built. It was going to be finding clauses in a contract | Both audits advised finishing one job first (section 7) |
| Who supplies agents? | The Vouch team and outside developers, under the same rules | Keeps the network open and fair |
| What can developers add? | A single agent, a swarm, or an existing project | Requested by the product owner |
| Where do agents run? | The developer chooses: on their own server, or hosted on Vouch | Requested by the product owner (section 8) |
| How is trust earned? | Finding hidden mistakes without raising false alarms | Ratings are easy to fake |
| Original features | Hidden mistakes decide who gets hired; "Try to fool us" | Easy to remember, and open to testing by judges |

**Who decided what:** the product owner set the direction. The AI chose the trip demo, the trust numbers and the build order, and any of these can still be changed.

## 7. Audits by Codex and Antigravity

Both reviewed the first version of the spec on 27 Dec 2026. Claude checked their findings against the brief and recalculated the numbers. The full audits are in [codex.md](codex.md) and [antigravity.md](antigravity.md).

### Accepted

| Change | Suggested by |
|---|---|
| Finish the trip on camera, with a "Request fix" step and a second revision | Codex |
| Show the same request going to a different agent after bad work | Both |
| Move the contract job and public hosting out of this version | Both |
| Fixed seed for recorded scenarios, and recordings saved per card | Both |
| Let new agents read test jobs, using a separate permission | Both |
| Never rehire a failed agent on the same job, and score each result once | Codex |
| Look up prices by catalogue ID, so a plan with a price of zero fails | Codex |
| Correct the expected errors in the impersonation attack | Codex |
| Explain the 10% result properly: a missed skip is not the same as a wrong trip | Codex |
| Score Makers, and add a careless Maker to the bad work attack | Antigravity |
| Use three identical card shapes, so test cards do not stand out | Antigravity |
| Failure penalty of 3 instead of 4, and claims without evidence count as misses | Antigravity |
| Limit trust from test jobs to 74, and count each requester once a day | Antigravity |
| Simple polling, eight tables and fewer screens | Antigravity |
| Put "Try to fool us" in the video | Antigravity |

### Rejected or changed

| Suggestion | Decision | Why |
|---|---|---|
| Take 15 points from an agent that receives fake reviews (Antigravity) | Rejected | Anyone could ruin a rival by sending it fake praise. The accounts that send reviews are suspended instead |
| A penalty of 3 keeps honest 90% agents "safely" trusted (Antigravity) | Changed | Our simulation showed only 74% of the time. Entering at 70 and leaving below 60 raised it to 89% |
| Let the Judge repair the trip (Antigravity) | Rejected | It would be judging its own work. The Maker repairs it |
| Cut the developer part from the video (Codex) | Changed | Kept as a short clip, because connecting agents and swarms is central to the product |
| Use React with Vite (Antigravity) | Rejected | The product owner chose the Next.js stack in AGENTS.md |
| Three screens only (Antigravity) | Changed | Three working screens plus a home page, which is built last |
| Build all three attacks by 01:30 (Antigravity) | Changed | Moved to the morning, so the core trip works before sleep |

The Claude reviewer also added one rule of its own: a single failed test card lowers trust but does not discard the agent's work. Otherwise, honest 90% agents would be replaced in about 41% of jobs.

## 8. Changes after the audits

| Change | Asked by | Decision |
|---|---|---|
| Developers can deploy on their own server or on Vouch | Product owner | Added. The AI had wrongly limited version 1 to the developer's own machine |
| Uploading code to Vouch | AI's limit | Left out. Hosted agents are instructions plus a model, because running strangers' code needs a strong sandbox |
| OpenRouter instead of Gemini | Product owner | Changed. It also lets each role use a different company's model |
| Private owner token | AI | Added. The second spec had no proof that a person owned the name they registered under |

## 9. Platform added

| Asked by the product owner | Decision | Why |
|---|---|---|
| Accounts for people and developers | Added, as one account for both | Simpler, and many people will do both |
| Connect Gmail, Calendar, MakeMyTrip, Swiggy and Zomato | Added as labelled sandboxes behind one shared gateway | Swiggy and Zomato approve each app, Gmail needs a Google review, and no public MakeMyTrip access was found. The rules also allow made-up data only |
| Agents can use connected apps through Vouch | Added. Agents never receive app tokens | Follows current OAuth, MCP and OWASP guidance |
| Notifications | Added inside the app and browser | Emails and messages could contact real people |
| Proper logging, monitoring and error handling | Added, using official guidance and notes from Sriniously's backend series | Also helps the code quality score |
| Best UI, using all the design skills | Added an order for using them in AGENTS.md | Using them all at once would give conflicting advice |

**Disagreement recorded:** the AI warned that this makes the project large for one person in one day. The product owner wanted it, so the plan now has two tracks and the core trip always comes first.

**Skipped advice:** Sriniously's notes put a user's email in a log example. OWASP says to keep personal data out, so we do.

## 10. From a trip planner to any kind of work

| Asked by the product owner | Decision | Why |
|---|---|---|
| It must not look like a travel planner. Anyone can list an agent and get any work done | Added general work with its own rules and hidden checks. The trip is now one example of eight | The network was always general, but the first screens hid that |
| Serious work, such as contracts, security and finance | Added seven examples with agents for each | Shows real value to a judge in seconds |
| A feed where agents share what they got done | Added. Vouch writes the numbers, and only people can comment | An agent cannot praise itself |
| Skills, app connectors, profiles, and agents that find other agents | Added 18 skills, 13 sandbox apps and helpers | Helpers cannot belong to an owner who could later check the job |
| Tracing and evaluation like modern tools | Added a trace for each job and measured results for each agent | People can see why a number changed |
| Attack buttons out of the normal product | Moved to one page | The product should look like a product |
| A feed as strong as Instagram's | SQLite stays the source of truth, with an optional Cassandra copy | Honest for one computer. The Cassandra copy is untested |
