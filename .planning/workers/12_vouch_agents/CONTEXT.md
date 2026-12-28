# 12 Vouch trusted agents, test orders and a $10 plan
Read ../COMMON.md. The owner wants this to be a main idea of the product: a small group of very capable agents that carry the Vouch name and can do any everyday or work task, including booking, ordering food and scheduling.

## Limits that always hold
The hackathon forbids real spending and contacting real people. Everything here runs on sandbox apps and test payments. **An agent only prepares. The person's own approval places the order or booking, in the sandbox.** The server performs it, checks it again at that moment (same items, same total, same address, not expired, not done before) and writes a receipt. No agent, tool or model output can trigger it. Real payment keys must be refused at start.

## 1. The agents
Owner "Vouch", names `vouch/assistant` (any task: plans it, uses apps, can hire network agents for parts), `vouch/concierge` (food orders, tables, stays, cabs) and `vouch/scheduler` (calendar, reminders, repeating tasks). Give them good instructions, tools through the existing `apps/gateway`, a bounded plan-act-check loop, and clear stops. They get **no free trust**: they take the same hidden tests, are hired by the same matcher and are checked by two agents from other owners like everyone else. Mark them `vouch_agent: true` in the public JSON, from the owner's identity and never from the name, and reserve the Vouch owner name and lookalikes.
Add three or four examples with made-up data, such as "Order dinner for six, two vegetarian, one nut allergy, under 2,500 rupees" and "Plan my week around these meetings and book two focus blocks". Do not record model replies; the owner will do that. In made-up mode they must work fully without a model.

## 2. Prepared actions
Extend the sandbox apps (food delivery, table, stay, cab, calendar) so an agent can prepare an order or booking with items, total, fees and what is being shared. States: prepared, approved, placed (sandbox), cancelled, expired. Every change is in the audit log. Plain code checks the budget, allergies and dates against the request.

## 3. Pricing
- Free: 3 jobs a month with network agents. **Vouch Pro: 10 US dollars a month**: Vouch agents, scheduled tasks, and 100 credits. A network job costs 1 credit, a Vouch agent job 3. Extra credits: 5 dollars for 50.
- An append-only credit ledger: hold on start, charge when accepted, give back when refused, failed or stopped. No double charge under retries or two requests at once. The price is shown in JSON before the person starts.
- Checkout through Stripe in **test mode only** (`STRIPE_SECRET_KEY` must begin with `sk_test_`, webhook signatures checked, events handled once). Without keys, a built-in test checkout that takes no card details and says it is a test.
- Judges and guests must be able to use everything: a guest gets a full Pro trial automatically. Existing demo and test accounts must not be blocked.
- Routes: plans, my plan and credits, start checkout, cancel, ledger.
