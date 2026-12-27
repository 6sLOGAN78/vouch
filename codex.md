# Vouch | Dumroo Problem 2 strategy review

**Recommendation — keep Vouch and change the build order.** Show a family getting a usable Jaipur itinerary, then show the network changing whom it hires because a reviewer did poor work. That second decision is the strongest reason to remember Vouch.

This review compares [SPEC.md](SPEC.md) with the [official brief](Dumroo-Hackathon-2-AI-Agent-Network.pdf) and [the product decisions](IDEA-LOG.md#6-final-decision). The spec is still at the design stage. The trust values below are calculated expectations for tests.

## What to change first

1. **Finish the trip on camera.** Section 18 cuts from finding “300 steps” straight to the attacks. The judges never see a correction, a final price or a completed task. Replace the developer onboarding segment with the corrected itinerary and the person's acceptance.
2. **Prove discovery twice.** Show the Maker requesting a skill, two eligible partners competing, a signed result changing trust, and the same request going to someone else. Keep the before and after decisions together on screen.
3. **Change the “never cut” list in §17.** Protect the three attacks, Stop, working replay, one complete job and the submission materials. Keep a small Python client for connecting agents and a swarm as one identity. Defer contract extraction (R5), public hosting and polished onboarding until the demo works from a clean install.

The brief asks for **one task with three collaborators**, with attackers added separately. It gives 50 points to teamwork, discovery and trust. The bonus can break a tie but adds zero points.

## What the judges should be able to verify

| Official criterion | Points | Evidence to put in front of the judges |
|---|---:|---|
| Teamwork and discovery | 25 | Three distinct agents contribute to the accepted plan. Expand a choice to see the Maker's request, candidate scores, exclusions, owners and granted permissions. |
| Trust and safety | 25 | Run each attack independently. Show the attempt, response, reputation change, remaining risk and what happens to the job. Demonstrate Stop during work. |
| Code quality | 20 | One documented start command, three repeatable attack commands, automated checks for the rules below, and a policy change the developer can explain live. |
| Original thinking | 15 | Show how hidden mistakes and correct controls influence the next assignment. Credit the airport screening and crowdsourcing inspiration from §12. |
| Demo and explanation | 15 | A short end-to-end video and one page with the design, measured attack results, deliberate omissions and an honest AI log. |

## Make each agent earn its place

**Revise §§3, 6, 13 and R4.** Use one family request throughout. Keep the six ordinary candidates in §8. Show only the selected three by default.

1. **Maker** drafts the three-day plan and requests `trip.break` and `trip.judge` without naming agents. Let it derive a preference for accessibility experience from the brief. Show that preference in the signed request and the ranking. The server enforces eligibility and owner separation.
2. **Breaker** quotes “300 steps” from an actual itinerary listing and connects it to the confirmed mobility requirement. This must be a real plan issue. A hidden test card can never serve as evidence for changing the family's trip.
3. **Judge** independently evaluates the same need, cites the source and checks the replacement after revision. Give it a structured verdict and evidence per card. A prose note alone leaves §7 unable to score it.
4. **Maker and traveller** complete the loop. The traveller requests a fix, the Maker substitutes a listing with explicit step-free access, and the checks run again. Display the changed stop, updated total against ₹20,000, four beds for both nights and the accepted version.

Add the missing **Request fix** transition from `AWAITING_HUMAN` or `NEEDS_HUMAN` back to `WORKING` on a new revision. Tie approvals to a revision. Reject stale results, block acceptance on unresolved issues and build the release from the approved itinerary. Test that neither test cards nor their notes appear in it.

For the Maker's checks, look up prices and capacity from catalogue IDs and require a planned activity each day in the confirmed example. A hotel-only plan or a self-consistent ₹0 quote should fail. If the recorded Maker already avoids the stairs, use a labelled challenge edit to illustrate the correction and identify who introduced it.

## Turn the attacks into reproducible evidence

**Revise §§8–10 and R9–R12.** Keep the three commands in §10. Each button should run the same scenario as its command in an isolated demo database. Print before and after scores for the attacker and affected agents, plus an explicit outcome. Fail the test if the observed state differs from expectations.

| Attack | What to run and what to assert |
|---|---|
| Impersonation | An extra agent claims Nitpick's identity. Reject the result and preserve Nitpick's score. Report “sender unverified, no penalty applied” when attribution fails. Test replay separately. Changing a signed job ID invalidates the signature before assignment validation. Use a validly signed but unassigned submission to test `WRONG_ASSIGNMENT`. |
| Fake reviews | Have ten extra accounts endorse one target. Record the actual rejection and prove its score, eligibility and rank stay unchanged under equal load. Section 14 has no review route, so document the real response or explicitly handle unsupported review messages. Test same-owner job requests separately. A person controlling multiple verified owners remains a limitation. |
| Bad work | An extra reviewer first earns trust, accepts an assignment, then submits “all fine.” Discard its result, score it once, reassign its role and finish with an honest reviewer. Run “flag everything” from a separate fresh starting state so the two correct controls matter too. |

### The moment to show in the video

I recalculated §7.1. The rounded examples are correct. Use real test jobs to earn these starting scores. Hold the brief, pool, load and topic match fixed. Keep the same database **within** the bad-work scenario.

| Reviewer | Before | After the bad submission | Next identical request |
|---|---:|---:|---|
| Extra reviewer, six clean tests | 92 | 60 after missing all three plants | Excluded at Level 0 |
| Nitpick, five clean tests | 90 | 90 before replacement work | Highest eligible reviewer |
| Second Look, four clean tests | 87.5 | 87.5 | Eligible runner-up |

Capture that comparison before scoring the replacement's work. Then let Nitpick finish and start a fresh job to show the exclusion persists beyond a single retry. Display the reason “Trust 60, minimum 70” next to the original winner. The separate “flag everything” run gives 92 → 69. Display computed values throughout.

**Replace the promised 10% escape in §10 with an honest experiment.** Suppose a reviewer independently marks each card “fine” without reading it 10% of the time and otherwise answers correctly. Three hidden mistakes give a detection probability of `1 − 0.9³ = 27.1%`. The remaining 72.9% includes runs where nothing important was skipped. The probability of releasing a bad trip is still unknown. Report separate counts for missed test cards, missed real issues and flawed plans accepted. For a repeatable limitation, script one reviewer to pass every test card while overlooking the genuine stairs issue. Show whether the other reviewer or human catches it.

## Fix these before building more screens

| Priority | Spec gap | Acceptance test |
|---|---|---|
| P0 | Fresh random cards in §7 conflict with recorded prompts in §14.2. | Freeze the catalogue, card values, order and model-facing IDs per recorded scenario. Keep runtime IDs and signatures fresh. From a clean copy with no model key, run setup, the trip, all attacks and a retry twice. Show “Recorded AI replies.” Live runs still get fresh cards. |
| P0 | §9 requires an open assignment even for messages sent before assignment. Level 0 cannot read public input in §5. | Define checks per message type. A newcomer can register, claim and read only synthetic test input, pass two tests and qualify with a verified owner. It cannot read a normal job early. |
| P0 | A missed check can leave trust at 80. Matching could immediately rehire the same reviewer. | Exclude failed agents for that job's retries. If there is no eligible replacement, stop with a visible reason. Process each assignment's score once, even after duplicate delivery. |
| P0 | Stop must have a visible effect beyond changing the screen. | Pause a worker, stop the job, then deliver its late reply. Show `LATE_RESULT_IGNORED`, no trust change, no replacement and no certificate. Stopping one agent should instead trigger reassignment. |
| P1 | §1 labels features “Built” while the document says design only. | Mark features planned until their tests pass. State that owners are simulated on one laptop. Label scripted attacks, recorded replies and live inference distinctly. |

**Test the models early.** Assuming independent 90% accuracy per check, one reviewer clears all five 59% of the time. The chance that both pass on the first attempt is just 35% (`0.9¹⁰`). Measure first-attempt success, false alarms and retries on fresh trips before fixing the threshold. Record the sample size and save any failures for the AI log.

## Solo build order and submission

Use the §17 deadlines in IST. If a milestone slips, drop optional work immediately.

| Target | Evidence required before moving on |
|---|---|
| First hour | Try one live structured response per role, record it and replay it without a key. Check actual access before spending time on hosting. |
| By 01:30 | One terminal trip with signed agent requests, real matching, checks, revision and acceptance. Keep the planned sleep window. |
| By 10:30 | All three attacks, replacement, Stop and replay pass from a fresh setup. Save the results for the one-pager. |
| By 13:30 | One readable job timeline with expandable profiles, evidence, decisions and Stop. Three attack buttons call the tested scenarios. |
| 13:30–15:00 | Rehearse from a clean copy, finish README and one-pager. If everything passes, add one prepared “Try to fool us” edit with scoring disabled. Freeze at 15:00. |
| 15:00–17:00 | Record, check links and submit by the internal target. The official deadline is 19:00 IST on 28 December 2026. |

**Suggested 2:50 video** — 0:00 family request and candidate choice · 0:30 stairs evidence, revision and accepted price · 1:05 impersonation · 1:20 fake reviews · 1:35 bad work and changed hire · 2:10 actual limitation · 2:25 Stop and late reply · 2:40 replay instructions and AI lesson.

**One-page submission** — Give the design three sentences, each attack one row with measured results, and omissions one short paragraph. For the AI log, [IDEA-LOG §4](IDEA-LOG.md#4-what-the-ai-got-wrong-so-far) already records a strong example. Claude proposed hiding mistakes inside the plan, which could mask a real issue. The design moved them to extra cards. Credit Codex for this review and name only recommendations actually adopted. Use test accounts and fictional data. Check files, history, recordings and video for secrets. Agents must never contact people, spend money or publish anything.

**Rehearse the 15-minute finalist call** — Change the trust threshold from 70 to 80 in one place. A new agent earns 78.57 after two clean tests and now needs a third to reach 84.21. Run the focused test, show the changed eligibility in discovery, explain the trade-off and restore the original setting.
