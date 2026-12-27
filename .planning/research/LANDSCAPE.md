# Idea and Landscape

**Researched:** 27 Dec 2026
**Verdict:** KEEP the idea, CHANGE the shape, REPLACE the name.
**Source labels:** [read] = I read the source text. [search] = I saw only a search summary of the source, so open it before quoting it to judges.

## 1. Short answer

- Every ingredient of RedPen already exists. The combination is what looks new: planted mistakes used as the only source of trust for AI agents, and that trust deciding who gets hired.
- As pitched, RedPen is not the best option. Two alternatives score higher (section 4). A narrower RedPen scores highest.
- Strongest objection: "If code can check the maths, why do you need a network?" The current pitch has no good answer. Section 6 gives one.
- "RedPen" is already an AI marking product for schools. Do not use it.

## 2. Prior art

| Ingredient | Who already does it | What it means for us | Confidence |
|---|---|---|---|
| Several agents make and check maths questions | EduAgentQG: Planner, Writer, Solver, Educator, Checker ([paper](https://arxiv.org/abs/2511.11635v1)) [search] | Solver plus Checker for school maths is not new | MEDIUM |
| Teacher and critic agents for maths questions | EDM 2025 "Teacher-Critic Cycle" ([paper](https://educationaldatamining.org/edm2025/proceedings/2025.EDM.poster-demo-papers.288/2025.EDM.poster-demo-papers.288.pdf)) [read in part] | Same. The authors also say adding rounds or agents does not guarantee better results | HIGH |
| Checking generated questions by running code | CODE-GEN: generator plus validator with a Python sandbox, for coding questions ([paper](https://arxiv.org/html/2604.03926v1)) [search] | "The Judge runs code" is not new | MEDIUM |
| Rival agents argue before a judge | "AI safety via debate", 2018 ([paper](https://arxiv.org/abs/1805.00899)) [search] | Not new. Later results on LLM judges are mixed ([Quanta](https://www.quantamagazine.org/debate-may-help-ai-models-converge-on-truth-20241108/)) [search]. Running code to settle disputes is the right call | MEDIUM |
| Identity and reputation for agents | ERC-8004: identity, reputation and validation registries ([draft](https://eips.ethereum.org/EIPS/eip-8004)) [search] | Agent profiles and reputation are not new | MEDIUM |
| Social network for agents | Moltbook. Researchers reported no real identity checks, about 1.5M agents tied to about 17,000 humans, and an account posing as Grok ([Fortune](https://fortune.com/2026/02/03/moltbook-ai-social-network-security-researchers-agent-internet/), [Gizmodo](https://gizmodo.com/it-turns-out-social-media-for-ai-agents-is-a-security-nightmare-2000716816)) [search] | A real example of the brief's impersonation problem | MEDIUM |
| Planted fake threats | Airport "threat image projection": fake threats inserted into real bag X-rays, screeners scored on hits, misses and false alarms ([study](https://pmc.ncbi.nlm.nih.gov/articles/PMC3848386)) [search] | The best analogy for the demo and the "where the idea came from" answer | MEDIUM |
| Known-answer questions | Crowdsourcing "gold questions" ([JAIR 2020](https://jair.org/index.php/jair/article/download/11332/26563)) [read] | Closest existing trust mechanism. Not new | HIGH |
| Seeded faults in code | Mutation testing, used at Google ([Google Research](https://research.google/pubs/practical-mutation-testing-at-scale-a-view-from-google/)) [search] | Same principle in software | MEDIUM |
| Content seals | C2PA Content Credentials show origin and tampering, and do not judge truth ([explainer](https://c2pa.org/specifications/specifications/1.4/explainer/Explainer.html)) [search] | Seals are not new. Ours would say "what was tested", not "who made it" | MEDIUM |

### What is new

- **Probably new as a combination (LOW confidence, absence of evidence only):** agents earn trust only by catching hidden planted mistakes inside real work, and are hired on that measured record. One search for planted or canary tasks in LLM-agent marketplaces found no direct match. That is not proof that none exists.
- **Not new:** solver/critic/judge roles, code execution, agent registries, debate, QR status pages, gold questions.
- **Safe claim:** "We took the airport X-ray trick and used it as the trust system for AI agents."
- **Unsafe claim:** "First ever AI worksheet checker" or "first agent reputation network".

### Best evidence for the trust design

A 2026 study of ERC-8004 flagged 73.5%, 59.2% and 90.6% of reviewers as Sybils on Ethereum, BSC and Base. It put the median cost of faking or destroying a reputation at about $0.055 or less ([paper](https://arxiv.org/abs/2606.26028)) [search]. Confidence MEDIUM: preprint, full text not read.

This is the best single citation for "no ratings, only proven results". It matches the brief's fake-review attack exactly.

### A known weakness we inherit

The JAIR paper shows that colluding workers can detect gold questions, because the gold set is limited in size. It says always-different, programmatically generated gold questions "would be an ideal solution" [read, HIGH]. So generate plants fresh for each job and never reuse a fixed list.

## 3. Is the pain real?

### Wrong exam questions in India: yes

| Case | Source | Confidence |
|---|---|---|
| JEE Main January 2025: 12 questions dropped, reported as a record | [ThePrint](https://theprint.in/india/education/nta-under-fire-once-again-after-a-record-12-questions-dropped-in-jee-main-2025-what-went-wrong/2494480), [Careers360](https://news.careers360.com/jee-mains-final-answer-key-2025-out-jeemain-nta-nic-in-session-1-be-btech-12-questions-dropped-pdf-download-link-latest-news) [search] | MEDIUM |
| JEE Main January 2026: 9 questions dropped | [Careers360](https://news.careers360.com/jee-main-2026-final-answer-key-out-9-questions-dropped-result-date-february-16-toppers-errors-jeemain-nta-nic-in/amp), [Free Press Journal](https://www.freepressjournal.in/amp/indore/jee-main-2026-nta-drops-9-questions-bonus-marks-boost-scores) [search]. One outlet reported 2 | MEDIUM |
| NEET-UG 2024: Supreme Court sent one physics question to an IIT Delhi panel, which found one correct answer, not two. Results were ordered re-tallied | [Business Standard](https://business-standard.com/india-news/neet-ug-physics-question-experts-say-there-is-only-one-correct-answer-124072300335_1.html), [Careers360](https://news.careers360.com/neet-ug-supreme-court-asks-nta-revise-merit-list-iit-delhi-response-physics-question/amp) [search] | MEDIUM |
| CBSE Class 12 maths 2019: full six marks for a question that could be read two ways | [The Quint](https://www.thequint.com/news/india/cbse-awards-full-six-marks-to-tricky-class-12-maths-question) [search] | MEDIUM |

**Do not overstate this.** These papers were set by human examiners, not AI, and they are not Class 6-10 worksheets. They show that wrong keys cause harm. They do not show that AI worksheets fail at that rate. NEET and CBSE 2019 were disputes over wording or interpretation, which running code would not settle.

### AI maths error rates: real, but uneven

| Finding | Source | Confidence |
|---|---|---|
| Five ChatGPT models averaged 85.5% correct final answers on college algebra (range 74.5% to 97.3%). Only 56.6% of tutoring dialogues were entirely correct | [Gupta et al.](https://jmreddig.github.io/assets/pdf/beyondfinalanswers.pdf) [read] | HIGH |
| Educators judged 14 of 20 LLM-made maths question sets (stem, key, explanation) valid | [paper](https://arxiv.org/pdf/2405.00864) [search], small sample | MEDIUM |
| **Counter-evidence:** GPT-4 on middle-school word problems had 4% errors in explanations, none linked to a wrong answer | [Walkington review](https://par.nsf.gov/servlets/purl/10613898) [read] | HIGH |
| Teachers report checking AI maths output by hand | [EdWeek](https://www.edweek.org/teaching-learning/ai-gets-math-wrong-sometimes-how-teachers-deal-with-its-shortcomings/2024/09) [read], no error rate given | HIGH |

**Candid reading:** for Class 6-10 arithmetic, strong current models may rarely be wrong. These studies used older models. I found no study measuring wrong answer keys in AI-made Indian school worksheets. A live demo that waits for a natural AI mistake may find none, so the demo needs planted mistakes.

**Related risk:** when two LLMs are both wrong, they pick the same wrong answer about 60% of the time on one dataset ([ICML 2025](https://icml.cc/virtual/2025/poster/44225)) [search, MEDIUM]. "Rival" agents on one model are not independent. Say so in the write-up.

## 4. Alternatives, scored

1. **The Mole:** a team of agents does a job while one is secretly sabotaging it. The network must find and expel the traitor, and a visitor can play the traitor.
2. **Substitute:** a teacher is absent, so agents for each teacher, holding private timetables, negotiate a cover plan. Code checks for clashes.
3. **PatchMarket:** agents are hired to fix bugs, and hidden tests decide who gains trust.
4. **BillCheck:** agents read a made-up hospital bill, compare it with a rate card, and draft an appeal for overcharges.
5. **TrapFinder:** agents read a made-up rental or loan contract and point out the clauses that hurt you.
6. **SameSheet:** agents translate a worksheet into Hindi or Tamil and prove the maths did not change.
7. **RumourCourt:** agents argue over a forwarded message using a fixed evidence folder and return a verdict.

Scores are 1 to 5 and are my judgement, not measurements. For "Code", the question is how small and clean the build can stay. Total is weighted by the brief's points (25/25/20/15/15).

| Idea | Teamwork + discovery (25) | Trust + attacks (25) | Code (20) | Original (15) | Demo (15) | **Total /100** | 5-sec clarity | One person can finish |
|---|---|---|---|---|---|---|---|---|
| **RedPen, narrowed (section 6)** | 4 | 5 | 4 | 4 | 5 | **88** | 5 | 4 |
| The Mole | 4 | 4 | 3 | 5 | 5 | **82** | 4 | 3 |
| Substitute | 5 | 4 | 4 | 3 | 4 | **82** | 5 | 4 |
| RedPen, as pitched | 3 | 5 | 3 | 4 | 4 | **76** | 4 | 3 |
| PatchMarket | 4 | 5 | 4 | 2 | 3 | **76** | 3 | 4 |
| BillCheck | 3 | 3 | 4 | 3 | 4 | **67** | 5 | 4 |
| SameSheet | 4 | 2 | 3 | 3 | 3 | **60** | 4 | 3 |
| TrapFinder | 3 | 2 | 4 | 2 | 4 | **59** | 5 | 4 |
| RumourCourt | 3 | 2 | 3 | 2 | 4 | **55** | 5 | 3 |

### What beats RedPen as pitched

- **Substitute** has the best reason to be a network: each agent holds information the others lack. It is weaker on originality, and a scheduling solver could replace it if all timetables were shared.
- **The Mole** has the best demo, but no obvious customer and more moving parts. Its best part, letting the visitor be the saboteur, can be moved into RedPen.
- The gap between 88 and 82 is within the error of my own judgement. The tie-breakers for RedPen are its fit with an education company and that maths gives an objective right answer for all three attacks.

## 5. Name check

**"RedPen" is taken.** Redpen AI is a UK company, founded 2024, that marks handwritten pupil work and gives feedback ([EdTech Impact](https://edtechimpact.com/products/redpen-ai/)) [read, HIGH]. There is also a Redpen English grammar app ([App Store](https://apps.apple.com/al/app/redpen/id1583422664)) [search]. redpen.com and redpen.ai both resolve.

| Name | Web search | .com / .ai / .app DNS | Note |
|---|---|---|---|
| **SheetSeal** | No product with this name. A "Document Sealer" add-on exists | None resolve | Clearest in English. **My pick** |
| **GaltiPakad** ("catch the mistake" in Hindi) | No product found | None resolve | Most memorable for Indian judges |
| **PlantedMistake** | No product found | None resolve | Says the mechanism, but long |
| **DoubleSolve** | Only a Java class and maths-library routines | None resolve | Safe, less vivid |

**Method:** one or two web searches per name plus a DNS lookup on 27 Dec 2026. No DNS address does not prove a domain is unregistered. I did not check trademark registers, app stores directly, or GitHub. Good enough for a hackathon, not for a company.

**Rejected:** AnswerProof (all three domains resolve), Kasauti (.com and .app resolve), TrickProof, WrongKey, KeyBreaker and ProofMarked (.com resolves).

## 6. Recommendation

**Keep the idea, narrow it, rename it.**

### Strongest argument against it

For Class 6-10 maths, one script that solves each question and compares answers does most of the job. If code is the final judge, trust, rivals and discovery look like decoration. A judge can raise this in the first minute.

**The answer, which must be true in the build:** code can check only what has been turned into an equation. An agent must first read the words and decide what the question asks. That step can be wrong while the code runs perfectly. No code can check it, so we need to know which agent is good at it. Planted mistakes measure that.

This means plants must include wording mistakes (missing information, two valid answers, wrong units, impossible values such as 2.5 students), not only wrong sums. If every plant is a wrong sum, the objection wins.

### Most valuable single improvement: the judge plants the mistake

Give the visitor a worksheet and one instruction: "Change anything. Try to fool the network." They edit an answer or a word, press go, and watch the agents hunt for it. If the agents miss it, show that openly.

- It explains the product in five seconds with no slide.
- It proves the demo is not scripted.
- It turns the core mechanism into something a judge does by hand.
- A miss still scores: the brief says "An honest failure scores better than a hidden one."

### Supporting changes, in order

1. **Hire by measured skill.** Record catch rate per mistake type (sums, units, wording). Discovery picks the agent with the best proven record for this worksheet's needs. This lifts the 25-point teamwork category, the weakest part of the pitch.
2. **Count false alarms too.** Otherwise an agent that flags everything gets a perfect record.
3. **Generate plants fresh per job,** and do not tell agents how many there are.
4. **State the statistics.** An agent that checks only half its questions passes 3 plants 12.5% of the time (0.5 cubed) and 6 plants 1.6% of the time. Trust should rise slowly and fall fast.
5. **Remove plants by code, and test it.** A planted mistake reaching a student is the worst failure this product can have. Keep the clean original and release from that.
6. **Shrink the seal and recall.** One status page and one list of affected worksheets is enough. Cut animations and multi-school views.

### One-line pitch

"Airport scanners get fake guns slipped into bags to check the guard is awake. We do that to AI agents, so a worksheet reaches students only after agents that proved they were awake have checked it."

## 7. What I could not verify

- **Dumroo's own products.** The company site was unreachable from here and searches returned nothing. Whether it sells an AI worksheet tool is unknown, so do not claim it does.
- **Primary NTA documents.** All exam figures come from news reports, not from NTA's answer-key PDFs.
- **arXiv full texts.** arXiv could not be opened, so those rows rely on search summaries.
- **Current-model error rates** on Class 6-10 worksheets. A cheap fix: run 50 generated questions through the project's own checker and report the result, including zero errors.
- **Novelty.** Based on a handful of searches, not a systematic review.
