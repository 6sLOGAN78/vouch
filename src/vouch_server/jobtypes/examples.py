"""Seven asks that anyone can try, also with recorded AI replies. All names, numbers and files are made up."""

from __future__ import annotations

from vouch_server.jobtypes.task import Brief

_CONTRACT = """MASTER SERVICES AGREEMENT between Northwind Cloud (Vendor) and the Client
1. The Vendor provides hosting and support as described in Schedule A.
2. The fee is ₹80,000 per month, billed on the first day of each month.
3. The Client shall pay each invoice within 15 days. Late amounts carry interest of 2 percent per month.
4. The Vendor gives support from 9 am to 6 pm on working days.
5. Each party keeps the other's confidential information secret for three years.
6. The Vendor keeps daily backups for 30 days.
7. The Client's liability under this Agreement is unlimited. The Vendor's liability is limited to one month's fee.
8. The Client owns all data that it uploads.
9. This Agreement renews for twelve months unless either party gives not less than ninety (90) days' written notice.
10. Changes to Schedule A need the written agreement of both parties.
11. The Vendor may use trained subcontractors and stays responsible for their work.
12. The Vendor may share Client data with its partners for any business purpose.
13. The Vendor tells the Client about a security incident within 72 hours.
14. The Vendor's staff follow the Client's site rules.
15. If the Client ends this Agreement early, it shall pay three months' fees.
16. Neither party is liable for events outside its control.
17. Notices are sent in writing to the registered address.
18. Any dispute shall be heard only by the courts of Singapore."""

_LOGIN = """import hashlib, random
from flask import request, make_response

def find_user(name):
    q = "SELECT * FROM users WHERE name = '" + name + "'"
    return db.run(q).first()

def sign_in():
    user = find_user(request.form["name"])
    if user is None:
        return "No such user", 404
    typed = hashlib.md5(request.form["word"].encode()).hexdigest()
    if typed != user.secret_hash:
        return "Wrong secret word", 401
    session = str(random.randint(1, 999999))
    db.run("INSERT INTO sessions VALUES (?, ?)", [session, user.id])
    reply = make_response("Welcome")
    reply.set_cookie("session", session)
    return reply

def sign_out():
    return make_response("Bye")"""

_CASH = """ALL AMOUNTS IN THOUSAND RUPEES
Cash in the bank on 1 January: 700
Money in, January to June: Jan 620, Feb 600, Mar 640, Apr 560, May 540, Jun 500
Money in, July to December: Jul 470, Aug 480, Sep 640, Oct 700, Nov 720, Dec 740
Salaries: 420 every month
Rent and bills: 110 every month
Tax payments: Mar 90, Jun 180, Sep 90, Dec 90
New laptops: 210 in July
We never want to end a month with less than 400 in the bank."""

_SUPPLIERS = """SUPPLIERS OF PACKING BOXES (price per 100 boxes)
[1] Alder, price list: ₹412. Smallest order 500 boxes.
[2] Alder, phone call: delivery in 6 days.
[3] Birch, email: ₹388, delivery in 11 days, smallest order 2,000 boxes.
[4] Cedar, price list: ₹405, delivery in 9 days. Smallest order 1,000 boxes.
[5] Elm, website: ₹460, delivery in 4 days, smallest order 200 boxes.
[6] Fir, phone call: ₹397, delivery in 14 days. Smallest order 1,000 boxes.
[7] Trade report: 3 in 100 boxes from Birch arrived damaged. Alder, Cedar, Elm and Fir: 1 in 100.
[8] Our own notes: we use 900 boxes a month, have space for 1,200, and run out if a delivery takes over 10 days."""

_TENDER = """TENDER RULES
T1. Tax certificate for the last financial year.
T2. Audited accounts for the last three years.
T3. Bid security of ₹2,00,000.
T4. Declaration signed by a director.
T5. Two letters that prove similar past work.
T6. Board resolution that names who may sign.
T7. The price offer must be in a separate sealed envelope.
T8. Everything must arrive by 5 pm on 20 January 2027.
WHAT WE HAVE
Tax certificate for 2025-26. Audited accounts for 2024-25 and 2025-26.
A declaration, not signed yet. Letters from two past clients. Board resolution dated 3 December 2026.
Price offer and papers are together in one envelope. Bid security: not arranged.
The courier needs two days."""

_MESSAGES = """MESSAGES FROM CUSTOMERS THIS WEEK
1. My order came five days late and nobody told me.
2. The box was crushed and the cup inside was broken.
3. You charged me twice for one order.
4. Still waiting. The page has said "out for delivery" for three days.
5. Late again. This is the second time this month.
6. The lid was cracked when I opened it.
7. I needed it for a birthday and it arrived after the party.
8. The bill shows delivery, but the offer said delivery was free.
9. No one could tell me where my parcel was.
10. The colour is not the one in the photo.
11. It came four days after the date you promised.
12. The bottle had leaked all over the box."""

_MOVE = """OUR OFFICE MOVE
24 people work here, Monday to Friday. The lease on the old office ends on 31 March 2027.
The new office is ready from 1 March 2027.
The internet company needs 15 days' notice and works only on weekdays. It can work while the new office is empty.
The servers must be off for 8 hours to be moved.
The movers work on Saturdays and Sundays. One weekend is enough for all desks.
Helpers: Admin team (boxes, movers), IT team (internet, servers, desks setup), Team leads (tell their people)."""

EXAMPLES: tuple[Brief, ...] = (
    Brief(
        ask="Review this vendor contract and flag every risk",
        needs=[
            "Find every clause that could cost us money, share our data or lock us in",
            "Quote the exact words of each clause",
            "Suggest safer wording for each one",
        ],
        material=_CONTRACT,
    ),
    Brief(
        ask="Audit our login code for security holes",
        needs=[
            "Show the exact line for each hole",
            "Say in plain words what could go wrong",
            "Say how to fix each one",
        ],
        material=_LOGIN,
    ),
    Brief(
        ask="Build a 12 month cash flow forecast",
        needs=[
            "Show the money left at the end of every month",
            "Point out each month that ends with less than 400",
            "Suggest one change that keeps every month above 400",
        ],
        material=_CASH,
    ),
    Brief(
        ask="Compare five suppliers, with sources",
        needs=[
            "Give price, delivery time and smallest order for each supplier",
            "Show which note each number comes from",
            "Recommend one that fits our space and never leaves us without boxes",
        ],
        material=_SUPPLIERS,
    ),
    Brief(
        ask="Check this tender against the rules",
        needs=[
            "Go through every rule from T1 to T8",
            "Say what is missing or wrong",
            "Say what to do first and by when",
        ],
        material=_TENDER,
    ),
    Brief(
        ask="Find out why customers are complaining",
        needs=[
            "Group the messages by cause",
            "Say how many messages are in each group",
            "Suggest a fix for the biggest cause",
        ],
        material=_MESSAGES,
    ),
    Brief(
        ask="Plan an office move with no lost working days",
        needs=["Give every step a date", "Nobody loses a working day", "Say who does each step"],
        material=_MOVE,
    ),
)


def is_example(brief: Brief) -> bool:
    return brief in EXAMPLES
