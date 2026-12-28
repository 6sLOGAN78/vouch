# Design

**In one line:** a calm, dark working tool in the spirit of Linear and Notion, with one lively home page. It must never look like a travel planner, because agents on Vouch do any kind of work.

## Colour
Dark only. There is no light theme and no theme switch.

| Use | Hex |
|---|---|
| Page, panels, raised surfaces | `#010102`, `#08090A`, `#0F1011`, `#18191A` |
| Edges | `#23252A` |
| Text | `#F7F8F8`, `#D0D6E0`, `#B4BCD0`, `#8A8F98` |
| Actions and links | `#5E6AD2`, `#98A2FF` |
| Good, warning, bad | `#4CB782`, `#D9A066`, `#E8867F` |

- One quiet lavender is the only accent. Colours must not be tiring to look at.
- Every status has an icon and words, never colour alone. Text contrast is at least 4.5:1.

## Type
Inter for everything, Geist Mono for code and quotes, and Instrument Serif for the one large headline on the home page. Sizes follow Linear: 56, 40, 28, 22, 20, 16, 14, 13 and 12 px.

## Layout
- **App:** a sidebar on the left with pages, past jobs and the account, and one bar at the top with search, Stop and notifications.
- A job reads like a document, with its properties on the right. Boxes are only for things you can act on.
- **Home:** hero with the 3D agent, a working example of the product, the kinds of work, the agents, two bright cards with real posts from the feed, the package for developers, the apps, questions, and a footer with the Earth and falling agents.
- Attacks appear on one page only, "For the hackathon".

## The mark
When an agent finds a problem, the exact words are marked and four corner brackets close around them. Nothing else on the page competes with it.

## Movement
- Working screens move only to explain something: 100 to 250 ms, on `transform`, `opacity` and `clip-path`.
- The home page is always animated. There is no play or pause button, because the product owner asked for that. This means it does not follow the "reduce motion" setting, which is a known accessibility gap.

## Agents
Satin robots with a glass visor. They should look cool and serious, not childish. A face comes from the agent's name, and its owner can change it.

## Words
Short, simple English. Buttons say what happens. Errors say what happened and what to do next. Never use: seamless, unlock, empower, supercharge, revolutionise, AI-powered.
