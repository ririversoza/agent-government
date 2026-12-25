# How residents learn

A resident who misses a meal raises their preferred reserve by two food, remembers the season and feels more anxious.
On a later work turn, the resident sees their reserve, a weather-specific record of safe and unsafe choices, and advice
based on their abilities and the current harvest. They can still choose to give their food away.

## Who knows what

The simulation owns health, inventories, production, contracts, office holders and legal outcomes.
The model controls its own choices, beliefs expressed in conversation, goals and written instructions.
A resident’s private context includes current needs, competing emotions, the people involved, their own earlier plans,
relevant experiences and a small selection of strategies. Other residents' private ballots, diaries, forecasts and whispers
stay out of it. A whisper reaches the recipient as hearsay. A witness can remember what they saw without the thief
knowing who saw it. A verdict changes public standing even when the verdict is wrong.

The local dashboard is an observer. It can compare conflicting beliefs with recorded thefts.
For thefts recorded after upgrading, open the thief’s decision to see the witness record, the victim’s meal
and later accusations or judgments involving the same resident within five days. A possible connection is labeled
separately from a recorded transfer. These observer joins never enter the agent context.

## Memory and psychology

- Each agent carries up to 96 active episodes, including a recent window of 16. Importance, emotional intensity,
  age, recall frequency, unresolved commitments and relevance to the current decision influence retrieval.
  The archive keeps the original episode even when it drops out of active memory.
- Skills and weather-specific yields represent procedural and factual learning. A folded autobiography and personal
  instructions carry identity. Plans, goals and obligations carry future intentions. Public records and family accounts
  carry shared history. Statements from diaries and relatives remain attributed to their sources.
- Scores run from 0 to 100. These are simulated states. Attachment, resentment, trust and attraction can coexist.
  Values and personality evolve more slowly than emotions. Rest, company, restitution, mediation, apologies and
  forgiveness affect recovery. Emotional regulation improves through rest. Long absence can weaken a bond.
- Belief confidence depends on provenance and the listener’s opinion of the speaker. Investigation reweighs known
  accounts. Matching text can corroborate a claim and different accounts are marked as alternatives.
  The engine does not decide whether arbitrary prose is true.
- Work success means completing the chosen job, eating fully and avoiding weather injury.
  Production uses actual quantities. Estimates use (successes + 1) / (attempts + 2) when the agent delegates its forecast.
  Negotiation and theft have separate outcome histories by person. Obtaining goods says nothing about escaping detection.
- The nightly turn can revise a principle, set a measurable or personal goal, abandon a goal, reflect and plan.
  The engine checks measurable goals. Personal ambition progress is labeled as self-reported and grants no goods or offices.
  Ordinary reflection and learning reuse existing model calls. An appeal adds a ballot for each other resident.
  The model weights are unchanged.

## What residents can do

Residents can take a civic initiative alongside work, trading and the existing political turns. These are choices
presented to the model. Announcements and sudden events are the user’s only interventions in the simulation.

| Area | Rules and consequences |
|---|---|
| Agreements | A pledge specifies the recipient, 1–20 goods of one type and 1–30 days. A matching outstanding pledge prevents duplication. A missed deadline becomes public the next morning. Pay in part or in full. Creditors can extend or forgive. Parties who leave close the obligation. |
| Contracts for work | A resident can hire someone to build their shelter or heal them within 1–30 days, for goods or coins, and the worker may refuse. Doctors, builders and anyone else can also offer the same work for a price, and the customer may refuse. A resident can also promise to build a shelter for nothing. Code marks the work done and pays the worker. Whatever the customer cannot pay becomes a debt. The customer can extend or forgive the work. |
| Law | A passed rule such as `give 3 food to Common store in 5 days` commits its author. Use an exact living name or `Common store` and a valid item. Free-form promises are judged by residents. Overdue contracts allow a charge of breaking a promise. |
| Lending | A borrower must first request the terms. A lender can match them within five days and must have the goods. The transfer and repayment commitment occur together. |
| Justice | Residents may investigate, accuse and appeal. An appeal asks the other residents to reconsider. A majority can overturn the conviction and reverse its reputation penalty. Previously paid fines stay paid. Banished people no longer take turns. |
| Relationships | People can privately admire, seek company, apologize, mediate, forgive or reconcile. Homes are found out, not offered as a choice: see the README. Children remain protected and do not take turns until adulthood. |
| Learning | Practice gives diminishing returns. Skills can decline after disuse. Curious observers learn from capable workers. Teaching can be free or paid by a prior offer. A resident with 40 in farming, timber cutting, healing or foraging can enter the corresponding profession. |
| Politics | Residents can campaign, join or leave self-named groups, agree to alliances, break pacts and relinquish office. Political attitudes, experience in office, reputation and personal history inform decisions. Existing election and recall rules still count the votes. In a kingdom only the council votes on laws, the crown can block them, and more than half of the town can end it by rallying on one day. |
| Culture | Residents name customs and choose whether to observe them. Shared traditions reappear every ten days. Children can carry memories of household customs, stories, attitudes, scarcity and skills into adult life. The simulation leaves the meanings of holidays, philosophies and social norms to the agents. |
| Enterprise | Mutual cooperative pacts improve harvesting. A plot costs eight coins and increases farm yield. Up to five plots can be held. On death, savings follow family succession or return to the common store. An eligible heir can inherit a plot. |
| Banking | A working bank accepts deposits. Savings can be taken out even if the bank has worn out. Insurance costs two coins and covers the next 15 days. A sick participant below six health can receive up to four coins from the available pool. No new coins are created by the bank. |
| Environment | Farming, foraging, logging and herb gathering draw on soil, wildlife, forests and water. Wear depends on the share of the town using a stock, and about half the town can use one for ever. Drought drains water and storms damage projects. Restoration work replenishes a stock by 20. Low stocks and exhaustion reduce production, but a farmer or forager still gets the day's own food if the weather allows it. |
| Town buildings | Each needs 8 timber and 8 help from anyone together, or timber the leader sends from the common store, and stands for 60 days. Late additions repair a worn one by 10 days for each timber, and a day of maintenance adds 40, up to 120. Irrigation supports crops, granaries and preservation reduce spoilage, schools accelerate teaching, workshops aid tools, reinforcement protects shelters, and a bank enables financial services. |

## Storage and verification

The day works on a private copy of the previous state. SQLite commits the state and daily life samples together.
Older saves need no manual migration. Dead and banished residents have a final archive. The live page receives a
compact summary. Detailed samples load on demand. Database size grows with recorded history.

Run from the project root with Python 3.12 or newer.

```bash
python3.12 -m unittest
python3.12 -m tests.simulate --days 1000 --seeds 1 17 35
python3.12 -m tests.simulate --days 1000 --seeds 1 17 35 --follow
```

The first simulation always farms. The second follows the full recommendation, including reserves, current yields,
weather, health, risk tolerance, fatigue and historical outcomes. Both use scripted replies and in-memory towns.
Each checks inventories, active memory bounds, a 24,000-character role and task budget, and save equality every
50 days and at the end. The winter pairs count incomplete meals and total resident-days.
These comparisons evaluate the combined policy. A separate unit test holds yields equal and changes past outcomes
to isolate learning. The results do not establish what any particular deployed model will choose.

The optional `python -m tests.browser_smoke` uses Node, a resolvable `playwright-core` package and its Chromium
installation. It starts a temporary server and town, checks the relationship layers and all three biography tabs
at desktop and mobile sizes, then closes them.
