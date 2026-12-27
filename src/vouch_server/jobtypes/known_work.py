"""Prepared works with known mistakes. Checkers get cards from these, mixed with a person's real cards.

Every piece has a right and a wrong version, and `proof` is the wrong words. Everything here is made up.
Honest limit: there are six works, so someone who collected them all could learn them. More works fix that.
"""

from __future__ import annotations

from dataclasses import dataclass

from vouch_server.jobtypes.task import Brief


@dataclass(frozen=True)
class Piece:
    heading: str
    right: str
    wrong: str
    proof: str  # the words in `wrong` that a careful reader points at
    source: str  # exact words in the file. They must be enough to prove `wrong` wrong: the card shows nothing else


@dataclass(frozen=True)
class Reply:
    """A part that should meet one must-have. The wrong version talks about something else."""

    need: str
    heading: str
    right: str
    wrong: str


@dataclass(frozen=True)
class Known:
    brief: Brief
    parts: tuple[Piece, ...]
    answers: tuple[Reply, ...]
    facts: tuple[tuple[str, ...], ...]  # each fact, in the ways it may be written


LEASE = Known(
    Brief(
        ask="Go through this shop lease and list every term that can cost us extra money.",
        needs=["Name every term that can cost extra money", "Give the amount or the way it is worked out"],
        material="""SHOP LEASE (extract)
2. The monthly rent is ₹45,000, payable by the 5th of each month.
4. Rent paid after the 5th carries a late charge of ₹500 for each day of delay.
6. The rent increases by 8 percent on 1 April every year.
9. A tenant who leaves before 24 months shall pay two months' rent as compensation.
11. The landlord repairs the roof and the outer walls.
14. The tenant shall repaint the shop before leaving, or pay ₹30,000.""",
    ),
    (
        Piece(
            "Late rent",
            "Rent that arrives after the 5th costs ₹500 for each day of delay. Ten days late adds ₹5,000.",
            "Rent that arrives after the 5th costs ₹500 for each week of delay. Set a reminder for the 1st.",
            "each week of delay",
            "Rent paid after the 5th carries a late charge of ₹500 for each day of delay.",
        ),
        Piece(
            "Yearly increase",
            "The rent goes up by 8 percent every 1 April. ₹45,000 becomes ₹48,600.",
            "The rent goes up by 5 percent every 1 April. Plan for it in the yearly budget.",
            "up by 5 percent",
            "The rent increases by 8 percent on 1 April every year.",
        ),
        Piece(
            "Leaving early",
            "Leaving before 24 months costs two months' rent, which is ₹45,000 x 2 = ₹90,000 today.",
            "Leaving before 12 months costs two months' rent. After that you may leave without paying.",
            "Leaving before 12 months",
            "A tenant who leaves before 24 months shall pay two months' rent as compensation.",
        ),
        Piece(
            "Repainting",
            "You must repaint before you leave, or pay ₹30,000. Ask a painter for a price first.",
            "The landlord repaints the shop when you leave, and you pay nothing for it.",
            "The landlord repaints the shop",
            "The tenant shall repaint the shop before leaving, or pay ₹30,000.",
        ),
    ),
    (
        Reply(
            "Give the amount or the way it is worked out",
            "Late rent",
            "Each day after the 5th adds ₹500.",
            "Paying late is a bad habit and can upset the landlord.",
        ),
        Reply(
            "Name every term that can cost extra money",
            "Terms that cost extra",
            "Four terms cost extra: late rent, the yearly increase, leaving early and repainting.",
            "The shop is on a busy street, so it should do well.",
        ),
    ),
    (("500",), ("8 percent", "8"), ("two months", "2 months", "90 000"), ("30 000",)),
)

ACCESS = Known(
    Brief(
        ask="Review this file download code and list what is unsafe.",
        needs=["List every unsafe line", "Say how to fix each one"],
        material="""def download(request):
    name = request.query["file"]
    path = "/srv/reports/" + name
    log.info("download %s token=%s", name, request.token)
    if request.user is None:
        log.info("guest download")
    return open(path).read()

DEBUG = True
LINK_LIFETIME_DAYS = 3650""",
    ),
    (
        Piece(
            "The file name is not checked",
            "The name comes straight from the visitor and is joined to the folder. A name with ../ can reach files"
            " outside /srv/reports. Fix: accept only names that are in a list of known reports.",
            "The name is checked against a list before it is joined to the folder, so this line is safe as it is.",
            "The name is checked against a list",
            'name = request.query["file"]\n    path = "/srv/reports/" + name',
        ),
        Piece(
            "The token is written to the log",
            "Every download writes the visitor's token to the log, so anyone who reads the log can act as them."
            " Fix: remove the token from the message.",
            "The log keeps only the file name, so nothing private is stored. No change is needed.",
            "The log keeps only the file name",
            'log.info("download %s token=%s", name, request.token)',
        ),
        Piece(
            "Guests can download",
            "When nobody is signed in, the code only writes a line and then carries on. Fix: stop there and return"
            " an error.",
            "When nobody is signed in, the code stops and returns an error, so guests cannot download.",
            "the code stops and returns an error",
            'if request.user is None:\n        log.info("guest download")',
        ),
        Piece(
            "Links live too long",
            "A link works for 3,650 days, which is about ten years. Fix: use one day.",
            "A link works for 36 days. Fix: use one day.",
            "works for 36 days",
            "LINK_LIFETIME_DAYS = 3650",
        ),
    ),
    (
        Reply(
            "Say how to fix each one",
            "Debug mode is on",
            "DEBUG is True, so errors show the code to visitors. Fix: set DEBUG to False on the real server.",
            "DEBUG is True, and that is something to think about.",
        ),
        Reply(
            "List every unsafe line",
            "Unsafe lines",
            "Five lines are unsafe: the path, the log message, the guest check, DEBUG and the link lifetime.",
            "The function is short and easy to read, and its names are clear.",
        ),
    ),
    (("path", "name", "file name"), ("token",), ("guest", "guests", "signed in", "user"), ("debug",)),
)

EXPENSES = Known(
    Brief(
        ask="Summarise our costs for July to September and say what changed.",
        needs=["Give the total for each cost", "Say which cost grew the most", "Keep staff names out of it"],
        material="""COSTS IN RUPEES
Rent: July 60,000, August 60,000, September 60,000
Salaries: July 210,000, August 210,000, September 240,000 (Meera joined on 1 September)
Electricity: July 18,000, August 21,000, September 15,000
Marketing: July 10,000, August 25,000, September 55,000""",
    ),
    (
        Piece(
            "Rent",
            "Rent did not change: 60,000 + 60,000 + 60,000 = 180,000.",
            "Rent did not change: three payments of 60,000 come to 160,000.",
            "come to 160,000",
            "Rent: July 60,000, August 60,000, September 60,000",
        ),
        Piece(
            "Salaries",
            "Salaries came to 210,000 + 210,000 + 240,000 = 660,000. They rose by 30,000 in September.",
            "Salaries came to 660,000. They rose in September because Meera joined.",
            "because Meera joined",
            "Salaries: July 210,000, August 210,000, September 240,000",
        ),
        Piece(
            "Electricity",
            "Electricity came to 18,000 + 21,000 + 15,000 = 54,000, and August was the highest month.",
            "Electricity came to 54,000, and September was the highest month.",
            "September was the highest month",
            "Electricity: July 18,000, August 21,000, September 15,000",
        ),
        Piece(
            "Marketing",
            "Marketing came to 10,000 + 25,000 + 55,000 = 90,000. It grew the most, by 45,000 from July to September.",
            "Marketing came to 90,000. It fell every month and ended at 10,000.",
            "It fell every month",
            "Marketing: July 10,000, August 25,000, September 55,000",
        ),
    ),
    (
        Reply(
            "Say which cost grew the most",
            "What changed",
            "Marketing grew the most: from 10,000 in July to 55,000 in September.",
            "Costs move up and down in most businesses during these months.",
        ),
        Reply(
            "Give the total for each cost",
            "Totals",
            "Rent 180,000, salaries 660,000, electricity 54,000 and marketing 90,000.",
            "There were four kinds of cost in these three months.",
        ),
    ),
    (("180 000",), ("660 000",), ("54 000",), ("90 000",)),
)

COURIERS = Known(
    Brief(
        ask="Compare these three courier services for our online shop.",
        needs=["Compare price, delivery time and lost parcels", "Recommend one service and say why"],
        material="""NOTES FROM THREE CALLS
Swiftbox: ₹62 per parcel up to 1 kg. Delivers in 3 days. 4 of 200 test parcels were lost.
Paper Plane: ₹48 per parcel up to 1 kg. Delivers in 6 days. 11 of 200 test parcels were lost.
Greenroad: ₹70 per parcel up to 1 kg. Delivers in 2 days. 1 of 200 test parcels was lost.
We send about 500 parcels a month and customers ask for delivery within 4 days.""",
    ),
    (
        Piece(
            "Swiftbox",
            "₹62 a parcel, 3 days, and 4 of 200 test parcels lost. At 500 parcels that is 500 x 62 = 31,000 a month.",
            "₹62 a parcel, 5 days, and 4 of 200 test parcels lost. That is too slow for our customers.",
            "5 days",
            "Swiftbox: ₹62 per parcel up to 1 kg. Delivers in 3 days. 4 of 200 test parcels were lost.",
        ),
        Piece(
            "Paper Plane",
            "The cheapest at ₹48, but it takes 6 days and lost 11 of 200 test parcels.",
            "The cheapest at ₹48, and the safest: it lost only 1 of 200 test parcels.",
            "lost only 1 of 200 test parcels",
            "Paper Plane: ₹48 per parcel up to 1 kg. Delivers in 6 days. 11 of 200 test parcels were lost.",
        ),
        Piece(
            "Greenroad",
            "The dearest at ₹70, but it delivers in 2 days and lost 1 of 200 test parcels.",
            "It costs ₹17 a parcel, delivers in 2 days and lost 1 of 200 test parcels.",
            "costs ₹17 a parcel",
            "Greenroad: ₹70 per parcel up to 1 kg. Delivers in 2 days. 1 of 200 test parcels was lost.",
        ),
        Piece(
            "What our customers want",
            "Customers ask for delivery within 4 days. Swiftbox and Greenroad can do that. Paper Plane cannot.",
            "Customers ask for delivery within 6 days, so all three services are fast enough.",
            "delivery within 6 days",
            "customers ask for delivery within 4 days",
        ),
    ),
    (
        Reply(
            "Recommend one service and say why",
            "Our choice",
            "Choose Swiftbox: it meets the 4 day limit and costs ₹8 less per parcel than Greenroad.",
            "All three services have good and bad sides, so it depends.",
        ),
        Reply(
            "Compare price, delivery time and lost parcels",
            "Side by side",
            "Swiftbox: ₹62, 3 days, 4 lost. Paper Plane: ₹48, 6 days, 11 lost. Greenroad: ₹70, 2 days, 1 lost.",
            "Swiftbox and Greenroad both have a phone number that you can call.",
        ),
    ),
    (("62",), ("48",), ("70",), ("11",)),
)

REFUNDS = Known(
    Brief(
        ask="Read these customer messages and tell us what our refund page should explain better.",
        needs=["Find every question that customers ask", "Use only what the policy says"],
        material="""POLICY
Refunds are open for 14 days after delivery. The item must be unused. We return the money in 5 working days.
Sale items can be exchanged but not refunded. The customer pays for the return parcel.
MESSAGES
"I got it 10 days ago, can I still send it back?"
"Who pays the courier when I return a shirt?"
"It was in the sale. Can I get my money back?"
"I sent it back on Monday, where is my money?\"""",
    ),
    (
        Piece(
            "How long is a refund open?",
            "Say it first: refunds are open for 14 days after delivery. A customer on day 10 still has 4 days.",
            "Say it first: refunds are open for 14 days after the order. A customer on day 10 still has 4 days.",
            "after the order",
            "Refunds are open for 14 days after delivery.",
        ),
        Piece(
            "Who pays for the return?",
            "The customer pays for the return parcel. Put this next to the return button, not at the bottom.",
            "The shop pays for the return parcel. Put this next to the return button, not at the bottom.",
            "The shop pays",
            "The customer pays for the return parcel.",
        ),
        Piece(
            "Can sale items be refunded?",
            "Sale items can be exchanged but not refunded. Show this on every sale page.",
            "Sale items can be refunded for half the price. Show this on every sale page.",
            "refunded for half the price",
            "Sale items can be exchanged but not refunded.",
        ),
        Piece(
            "When does the money arrive?",
            "The money is returned in 5 working days. Tell the customer the date when the parcel reaches you.",
            "The money is returned in 15 working days. Tell the customer the date when the parcel reaches you.",
            "15 working days",
            "We return the money in 5 working days.",
        ),
    ),
    (
        Reply(
            "Find every question that customers ask",
            "The four questions",
            "How long a refund is open, who pays for the return, whether sale items count, and when the money arrives.",
            "Customers like to write to us, mostly in the evening.",
        ),
        Reply(
            "Use only what the policy says",
            "Condition of the item",
            "The item must be unused.",
            "The item must be in its first box with the bill, and we check it with a machine.",
        ),
    ),
    (("14 days",), ("5 working days",), ("exchanged", "exchange"), ("customer pays", "customers pay", "buyer pays")),
)

FIRE = Known(
    Brief(
        ask="Check our hall against the fire safety list before the inspection.",
        needs=["Go through every rule", "Say clearly whether we pass or fail each one"],
        material="""RULES
R1. One extinguisher for every 100 square metres.
R2. Two exits for more than 50 people.
R3. Exit signs must be lit at all times.
R4. A fire drill in the last 6 months.
OUR HALL
Size 320 square metres. 3 extinguishers. Room for 120 people. 2 exits.
Exit signs are lit only during events. The last fire drill was 4 months ago.""",
    ),
    (
        Piece(
            "R1: extinguishers",
            "Fail. The hall is 320 square metres, so it needs 4 extinguishers and has 3. Buy one more.",
            "Pass. The hall is 220 square metres and has 3 extinguishers.",
            "The hall is 220 square metres",
            "Size 320 square metres. 3 extinguishers.",
        ),
        Piece(
            "R2: exits",
            "Pass. The hall holds 120 people, so it needs two exits, and it has 2.",
            "Fail. The hall holds 120 people and has only 1 exit.",
            "only 1 exit",
            "Room for 120 people. 2 exits.",
        ),
        Piece(
            "R3: exit signs",
            "Fail. The signs must be lit at all times, but ours are lit only during events.",
            "Pass. The signs must be lit at all times, and ours are always lit.",
            "ours are always lit",
            "Exit signs are lit only during events.",
        ),
        Piece(
            "R4: fire drill",
            "Pass. The last drill was 4 months ago, inside the limit of 6 months.",
            "Fail. The last drill was 14 months ago, outside the limit of 6 months.",
            "14 months ago",
            "The last fire drill was 4 months ago.",
        ),
    ),
    (
        Reply(
            "Say clearly whether we pass or fail each one",
            "Result",
            "R1 fail, R2 pass, R3 fail, R4 pass.",
            "The hall is in good shape and the team works hard.",
        ),
        Reply(
            "Go through every rule",
            "Rules we checked",
            "We checked R1 extinguishers, R2 exits, R3 exit signs and R4 fire drill.",
            "We looked at the extinguishers. The other rules can wait.",
        ),
    ),
    (
        ("4 extinguishers", "one more", "1 more", "fourth", "four extinguishers"),
        ("r2",),
        ("r3",),
        ("4 months", "four months"),
    ),
)

KNOWN = (LEASE, ACCESS, EXPENSES, COURIERS, REFUNDS, FIRE)
