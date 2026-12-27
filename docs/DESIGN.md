# Design direction: the scanner

**Reading this as:** a working tool for ordinary families and agent developers, calm and exact, in the visual language of an airport X-ray screen.

**Why it fits:** Vouch's main idea comes from airport security, where fake threats are added to X-ray images to test the staff. X-ray screens show metal in blue, organic things in orange and mixed things in green, see-through on white. We borrow the colours and the see-through layering, not aviation decoration: no planes, no boarding passes, no fake HUD.

**One memorable thing: the scan mark.** When an agent finds a problem, the exact words in the listing are marked with a see-through orange block and four corner brackets. The same mark appears on the home page, the job page and the attack arena. Nothing else on the page competes with it.

## Colour
| Name | Hex | Use |
|---|---|---|
| Light table | `#F6F9FC` | Page background |
| White | `#FFFFFF` | Working surfaces |
| Ink | `#0F1D36` | Text |
| Ink soft | `#4A5A75` | Secondary text |
| Edge | `#D3DDEA` | Dividers and outlines |
| Metal blue | `#1F55A5` | Actions, links, agents at work |
| Organic orange | `#C2590C` text, `#F08A2C` at 22% as the mark | Needs you, evidence |
| Mixed green | `#23744A` | Proved, passed |
| Refused red | `#AE2A22` | Blocked, failed, Stop |

Every status has an icon and words as well as a colour. Text contrast is at least 4.5:1. Light theme only.

## Type
Inter variable, one family. Personality comes from size and weight, not from a second font.
- Page title 40/44, weight 640, letter spacing -0.025em (28/32 on a phone). Home headline 64/64 (38/40 on a phone).
- Section title 20/28, 620. Body 16/26, 420. Small 14/20, 460. Nothing is under 13 px.
- Numbers that change or line up use tabular figures. Prices are written `₹18,400`.
- Sentence case everywhere. No all-caps labels, no small label above a heading, no coloured single word in a headline, no middle-dot chains, no arrow glued to a button label.

## Layout
- 8 px rhythm. Left aligned. Content is at most 1200 px wide, reading text at most 68 characters.
- **The sheet, not a stack of cards.** A screen is one open page. Sections are separated by space and one thin edge, never each wrapped in its own white rounded box. A box means one thing you can act on or open: a permission question, a dialog, the thing being inspected. At most one large surface per screen, never a box inside a box.
- **The first screen answers "what needs me?"** The most important fact and its button are visible at 1440x900 and at 375x812 without scrolling. Detail comes after, folded or in tabs.
- **Density differs on purpose.** Lead with one large thing (a timeline, a comparison, a table), then quieter rows. Do not give every fact the same size.
- Status is a small icon and words in the text line. Boxed pills are only for the one status that needs the person.
- Corner radius shows importance: 4 px marks, 10 px controls, 16 px the main surface. Shadows only on things that float.

## The X-ray material
See-through colour is our material, and it always carries meaning:
- Flat fills at 14 to 30% opacity with `mix-blend-mode: multiply`, so two things in the same place look darker. No blur, no glass, no gradients as decoration.
- Blue is an ordinary thing. Orange is the thing being questioned. Green is proved. Never use them as decoration.
- **Job page:** each day is a lane on a real time axis and each visit is a see-through block, so an overlap is visibly darker. The scan mark closes around the block in question.
- **Attack arena:** the same trust scale (0 to 100) is drawn for before and after.
- **Home:** a true 3D X-ray of a suitcase that carries the trip.

## Movement
- Buttons react in 120 ms, panels open in 200 ms, `cubic-bezier(0.2, 0, 0, 1)`. Leaving is faster than arriving.
- Working screens move only to explain: a seat changes hands, a trust number falls, a scan mark closes around the words, one place replaces another.
- Curves: `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)` to arrive or leave, `--ease-in-out: cubic-bezier(0.77, 0, 0.175, 1)` to move on screen, 100 to 250 ms, exits faster. Only `transform`, `opacity` and `clip-path` move. Changed numbers cross-fade in place. Nothing animates on a keyboard shortcut, and no section fades in on scroll.
- Home gets one orchestrated moment: the case slides through the scanner and the mark closes on the staircase. Scrolling then opens the case.
- With reduced motion, show the end state at once.

## Words
Simple English. Buttons say what happens: "Request a fix", "Accept this trip", "Stop this job". Use "test mistakes", never "honeypot", "plant" or "canary". Say "trust 93", never a percentage of correctness. Errors show the server's title and detail, then the next step.
Never use the words: seamless, unlock, empower, supercharge, revolutionise, AI-powered.
