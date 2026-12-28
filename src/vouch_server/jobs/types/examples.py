"""Thirteen asks that anyone can try, also with recorded AI replies. All names, numbers and files are made up."""

from __future__ import annotations

from typing import Any

from vouch_server.jobs.types.task import Brief, field_of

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

_OUTAGE = """TIMELINE OF 14 DECEMBER 2026
21:40 Release 8.2 goes out. Its notes say: "The orders page now loads each customer's last 50 orders."
21:52 Database connections in use: 46 of 100.
22:05 The evening sale starts. Visitors rise from 900 to 2,700 a minute.
22:09 Database connections in use: 100 of 100.
22:10 Checkout errors rise from 0.2 percent to 38 percent.
22:14 First customer message: "The payment page keeps spinning."
22:31 The first alert reaches the engineer on call. The alert rule waits for 20 minutes of errors.
22:36 The engineer restarts the checkout servers. Errors fall to 30 percent.
22:41 Errors are back at 38 percent.
22:58 Release 8.2 is rolled back.
23:03 Database connections in use: 41 of 100. Checkout errors are back at 0.2 percent.
DATABASE LOG
Slowest query, 22:00 to 22:55: SELECT * FROM orders WHERE customer_id = ? ORDER BY created_at DESC LIMIT 50
Average time: 1,900 ms. Rows read by each call: 4,100,000. Index used: none.
The same query at 23:10, after the rollback: not seen.
BUSINESS
Orders that failed between 22:10 and 23:03: 1,240. Average order: ₹850."""

_ACCURACY = """FRAUD MODEL, TEST REPORT
Test set: 10,000 payments. 300 of them are fraud.
The model flagged 100 payments. 60 of those were really fraud.
Reported accuracy: 97.2 percent.
HOW IT WAS BUILT
Payments were split at random, 80 percent for training and 20 percent for testing.
The same customers appear in both sets.
Inputs: amount, hour, city, card age, days since the last payment, refund_issued.
refund_issued is filled in by the support team after a fraud case is closed.
The limit for flagging a payment was chosen on the test set.
Training and test payments are both from January to June 2026.
COSTS
A missed fraud costs ₹9,000 on average. Checking one flagged payment costs ₹60.
PLAN
Go live on 11 January 2027 and block every flagged payment without asking a person."""

_PROTOCOL = """STUDY PROTOCOL, DRAFT 3 (a made-up study)
1. Aim: find out if tablet HX-12 lowers blood pressure more than a placebo after 12 weeks.
2. Design: two groups, chosen at random. Neither patients nor doctors know who gets which tablet.
3. Size: 75 patients in each group, 120 patients in total.
4. Who can join: adults aged 18 to 65 with high blood pressure.
5. Who cannot join: people with kidney disease.
6. Visits: weeks 0, 4 and 8. Blood pressure is measured at each visit.
7. Main result: the change in blood pressure from week 0 to week 12.
8. Safety: serious side effects are reported to the sponsor within 7 days.
9. Dose: 10 mg once a day. From week 4 the doctor may raise it to 20 mg.
10. Consent: patients aged 16 and 17 sign together with a parent.
11. Stopping: the study stops early if the sponsor decides so.
12. Data: names and phone numbers are kept in the results file.
RULES OF THE ETHICS COMMITTEE
E1. Serious side effects reach the committee within 24 hours.
E2. An independent safety board decides about stopping early.
E3. Results files carry a code, never a name.
E4. The protocol says whether pregnant people can join."""

_DATA_ROOM = """CLAIMS IN THE PITCH
P1. "₹12 crore of yearly recurring revenue."
P2. "Over 200 paying customers."
P3. "Customers almost never leave."
P4. "18 months of runway."
DATA ROOM, NOVEMBER 2026 (money in lakh rupees, 100 lakh = 1 crore)
Monthly subscriptions: 62. One-time setup fees: 38. Total billed in the month: 100.
Paying customers: 148. On a free trial: 61.
Largest customer: 24.8 a month. The next four together: 12.4 a month.
Customers on 1 January: 130. Of those, still paying now: 104.
Cash in the bank: 540. Money spent each month: 105. Money received each month: 60.
The largest customer's contract ends on 28 February 2027.
The founders own 71 percent. An unsigned note promises 8 percent to a former co-founder."""

_PRIVACY = """PRIVACY DUTIES (a made-up summary)
D1. Tell people what you collect and why, before you collect it.
D2. Ask for consent for each purpose on its own.
D3. Collect only what the purpose needs.
D4. Delete the data when the purpose is over.
D5. Let people see, correct and delete their data within 30 days.
D6. A person must be able to review any decision made only by a computer.
D7. Report a leak to the regulator within 72 hours.
HOW OUR HIRING TOOL WORKS
The form asks for name, work history, date of birth, photo and marital status.
One tick box says: "I agree to everything."
The privacy page was last changed in 2023 and does not mention the scoring model.
The model scores every applicant. Anyone below 60 gets a rejection letter with no person involved.
Applications are kept with no end date. We hold 41,000 from people we did not hire.
The last ten requests to delete data took 12, 45, 9, 60, 31, 20, 75, 14, 38 and 28 days.
Leaks are reported to our legal team. There is no written time limit."""

_PATENT = """PATENT, CLAIM 1 (made up)
A bottle that cleans water, comprising:
(a) a cap that holds an ultraviolet lamp;
(b) a battery in the cap that is charged through a cable;
(c) a sensor that switches the lamp off when the cap is opened;
(d) a body made of steel.
CLAIM 2
The bottle of claim 1, where the lamp runs for 60 seconds.
CLAIM 3
The bottle of claim 1, where the sensor also measures how full the bottle is.
OUR DESIGN, VERSION 5
The ultraviolet lamp sits in the base of the bottle, not in the cap.
The battery is in the base. It is charged through a cable.
A switch in the cap turns the lamp off when the cap is opened.
The body is steel with a glass window.
The lamp runs for 90 seconds.
A float shows how full the bottle is. It has no electronics.
NOTES FROM THE TEAM
In version 6 we may move the lamp to the cap, which saves ₹140 for each bottle.
We plan to sell 20,000 bottles in the first year."""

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
    Brief(
        ask="Find the root cause of last night's outage",
        needs=[
            "Give a timeline from the release to the recovery",
            "Name the root cause and prove it with lines from the logs",
            "Suggest three changes that stop it from happening again",
        ],
        material=_OUTAGE,
    ),
    Brief(
        ask="Check if our fraud model's 97 percent accuracy is real",
        needs=[
            "Work out precision, recall and the accuracy of a model that never flags anything",
            "Find every way the test flatters the model",
            "Say whether to launch, with the money at stake",
        ],
        material=_ACCURACY,
    ),
    Brief(
        ask="Review this clinical trial protocol before ethics review",
        needs=[
            "Find every place where the protocol contradicts itself",
            "Check it against rules E1 to E4",
            "Suggest corrected wording for each problem",
        ],
        material=_PROTOCOL,
    ),
    Brief(
        ask="Write a due diligence memo on this startup",
        needs=[
            "Check claims P1 to P4 against the data room",
            "Show the sums for runway, lost customers and the share of the largest customer",
            "List the three questions to ask the founders first",
        ],
        material=_DATA_ROOM,
    ),
    Brief(
        ask="Check our hiring tool against these privacy duties",
        needs=[
            "Go through every duty from D1 to D7",
            "Quote the practice that breaks each one",
            "Put the fixes in order, most urgent first",
        ],
        material=_PRIVACY,
    ),
    Brief(
        ask="Compare our design with this patent, part by part",
        needs=[
            "Set each part of claim 1 beside our design",
            "Say which parts differ and quote both sides",
            "Say how the plan for version 6 changes the risk",
        ],
        material=_PATENT,
    ),
)


_DINNER = """DINNER REQUEST (made-up data)
Guests: 6 people in Bani Park, Jaipur.
Dietary rules: 2 guests are vegetarian. 1 guest has a severe nut allergy (no nuts or peanuts in any dish).
Budget: under 2,500 rupees including delivery and packaging fees.
Delivery address: 42 Banyan Lane, Bani Park, Jaipur (sandbox).
Swiggy (sandbox) menu notes for Kite Lane Kitchen:
- Roasted paneer tikka platter: ₹290 each, vegetarian, dairy, nut-free.
- Herb grilled chicken bowl: ₹320 each, non-veg, nut-free.
- Cashew malai kofta: ₹310 each, vegetarian, contains nuts.
- Delivery fee: ₹45. Packaging fee: ₹35."""

_WEEK = """WEEK SCHEDULE, 18 TO 22 JANUARY 2027 (made-up data)
Fixed meetings:
2027-01-18 10:00-11:30 Weekly team sync
2027-01-19 14:00-15:30 Product review
2027-01-20 09:30-11:00 Vendor call
2027-01-21 16:00-17:00 Design critique
Preferences: Two uninterrupted 2-hour focus blocks between 09:00 and 17:00 on separate weekdays.
Calendar rules: Prepare in Google Calendar (sandbox) only, with no guests invited."""

_TABLE_AND_CAB = """EVENING OUTING, 2027-01-22 (made-up data)
Party: 4 guests. One guest uses a wheelchair (step-free access needed) and has a nut allergy.
Date: 2027-01-22. Preferred dinner slot: 19:30. Cab pickup after dinner: 21:30.
Destination home: 42 Banyan Lane, Bani Park, Jaipur (sandbox).
Budget: under 1,800 rupees total across table deposit, cab fare and all fees.
Zomato (sandbox) table: Pink Loom Cafe is step-free and nut-free at ₹250 deposit per guest plus ₹150 fee.
Uber (sandbox) rides: Compact is ₹145 fare plus ₹25 booking fee for 4 seats."""

_OFFSITE = """TEAM OFFSITE BRIEF (made-up data)
Dates: 2027-01-12 to 2027-01-14 (2 nights). Guests: 2 people, 1 room, step-free access required.
Airport cab: Jaipur Airport (sandbox) to Indigo Kite House, Bani Park on 2027-01-12 at 11:30 for 2 passengers.
Budget: under 6,000 rupees total including room taxes and cab booking fee.
MakeMyTrip (sandbox): Indigo Kite House is step-free, ₹1,600/night plus ₹240/night taxes.
Uber (sandbox): Airport Sedan is ₹420 fare plus ₹40 fee.
VENUE RULES (extract)
1. Free cancellation up to 72 hours before check-in.
2. Cancellations within 72 hours forfeit 100 percent of the full stay total.
3. Outside catering carries an unannounced service fee of 1,500 rupees per day."""

VOUCH_EXAMPLES: tuple[Brief, ...] = (
    Brief(
        ask="Order dinner for six, two vegetarian, one nut allergy, under 2,500 rupees",
        needs=[
            "Fit six people with at least two vegetarian dishes and zero nuts",
            "Keep the total including delivery and packaging fees under 2,500 rupees",
            "Prepare the sandbox order for approval without placing or paying",
        ],
        material=_DINNER,
    ),
    Brief(
        ask="Plan my week around these meetings and book two focus blocks",
        needs=[
            "Avoid every existing meeting and busy calendar slot",
            "Schedule two uninterrupted two-hour focus blocks on different days",
            "Prepare both sandbox calendar focus blocks for approval without inviting guests",
        ],
        material=_WEEK,
    ),
    Brief(
        ask="Reserve a dinner table for four and a cab home under 1,800 rupees",
        needs=[
            "Pick a step-free nut-free restaurant table for four on 2027-01-22",
            "Prepare a cab for four back to Bani Park after dinner",
            "Keep the combined deposits, fare and booking fees under 1,800 rupees",
        ],
        material=_TABLE_AND_CAB,
    ),
    Brief(
        ask="Organise a two-night Jaipur stay, an airport cab, and check the venue rules under 6,000 rupees",
        needs=[
            "Prepare a step-free two-night stay for two guests from 2027-01-12 to 2027-01-14",
            "Prepare an airport cab for two on 2027-01-12 and check combined cost under 6,000 rupees",
            "Flag any hidden fee or cancellation trap in the venue rules",
        ],
        material=_OFFSITE,
    ),
)


# The sandbox apps each example needs, and how many of them have recorded AI replies to play without a key.
VOUCH_EXAMPLE_APPS = (("swiggy",), ("calendar",), ("zomato", "uber"), ("makemytrip", "uber"))
RECORDED_VOUCH_EXAMPLES = 2


def vouch_examples(mode: str) -> list[dict[str, Any]]:
    """What the page offers. A recorded copy offers only what it can really play."""
    shown = VOUCH_EXAMPLES[:RECORDED_VOUCH_EXAMPLES] if mode == "replay" else VOUCH_EXAMPLES
    return [
        {**b.model_dump(mode="json"), "field": field_of(b.ask), "apps": list(apps)}
        for b, apps in zip(shown, VOUCH_EXAMPLE_APPS, strict=False)
    ]


def is_vouch_example(brief: Brief) -> bool:
    return brief in VOUCH_EXAMPLES


def is_example(brief: Brief) -> bool:
    return brief in EXAMPLES or brief in VOUCH_EXAMPLES
