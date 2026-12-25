# Agent government

A clerk (the lead agent) and a town of agents (the sub-agents) who have to feed themselves, survive the weather
and work out how to govern each other. Days run until you stop them. Agents take turns on one local model, and nothing
leaves your computer, unless you choose a cloud model yourself.

## What you need

- Python 3.12 or newer. There is nothing to install with pip
- [LM Studio](https://lmstudio.ai) with the `qwen/qwen3.5-9b` model downloaded, and about 6 GB of memory free for it
  (built and tested on a Mac, an M5 with 16 GB)
- Or, if you choose it, a cloud model: see [Use a cloud model](#use-a-cloud-model)

A sample of what five days look like: [transcripts/trial-town.md](transcripts/trial-town.md) (from an early version).

## Run it

    python3.12 run.py

Then open http://127.0.0.1:8750. It starts LM Studio's server and loads the 9B model if needed, and puts away
only what it started. Press Ctrl-C to stop. Next time it carries on from the last finished day; a day that was
cut short is played again.

If something kills it outright, the model stays loaded until it has been idle for 30 minutes.

| Option | What it does |
|---|---|
| `--days 20` | Stop after day 20 |
| `--keep-awake` | Stop the computer from sleeping while it runs (Windows and macOS) |
| `--db data/other.db` | Use a different town. A new file name starts a new town |
| `--people 5` | How many people a new town starts with, 3 to 24 (default 3). Each new town gets its own weather and luck |
| `--port 8751` | Use another port |
| `--provider azure` / `--provider local` | Choose the local model (default) or Azure Foundry OpenAI |
| `--endpoint URL` | Override `AZURE_OPENAI_ENDPOINT` (or the address of a local model on this computer, which you start yourself) |
| `--deployment NAME` | Override `AZURE_OPENAI_DEPLOYMENT` (or local model name) |
| `--api-version VERSION` | Override `AZURE_OPENAI_API_VERSION` |
| `--reasoning-effort LEVEL` | Override `AZURE_OPENAI_REASONING_EFFORT` |
| `--max-tokens N` | Override `AZURE_OPENAI_MAX_TOKENS` |

## Use a cloud model

This is off unless you ask for it with `--provider azure`, or `MODEL_PROVIDER=azure` in `.env`. Having a key set is not
enough to turn it on. **Everything the townspeople read and say, and your announcements, is then sent to that service,
and it can cost money.** There is no spending limit in this program, so set one with the service.

It works with Azure Foundry OpenAI and a deployed chat model, such as `gpt-4.1-mini`, `gpt-4o-mini` or `gpt-5-mini`.

Copy `.env.example` to `.env` (or export the same variables in your shell):

    MODEL_PROVIDER=azure
    AZURE_OPENAI_ENDPOINT=https://YOUR-RESOURCE-NAME.services.ai.azure.com/openai/v1/
    AZURE_OPENAI_DEPLOYMENT=gpt-4.1-mini
    AZURE_OPENAI_API_KEY=your-api-key

Supported endpoint formats:

- Foundry or Azure OpenAI v1 base URL (`https://<resource>.services.ai.azure.com/openai/v1/` or `https://<resource>.openai.azure.com/openai/v1/`)
- Resource URL (`https://<resource>.services.ai.azure.com` or `https://<resource>.openai.azure.com`)
- Foundry project endpoint (`https://<resource>.services.ai.azure.com/api/projects/<project>`)
- Full deployment Target URI copied from Azure AI Foundry (`https://<resource>.openai.azure.com/openai/deployments/<deployment>/chat/completions?api-version=...`)

Optional variables:

- `AZURE_OPENAI_BEARER_TOKEN`: use a Microsoft Entra ID bearer token instead of `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_API_VERSION`: set if you want legacy `/openai/deployments/<deployment>/chat/completions?api-version=...` routing
- `AZURE_OPENAI_REASONING_EFFORT`: set for reasoning deployments (for example `low`, `medium`, or `none` on models that support it)
- `AZURE_OPENAI_MAX_TOKENS`: override the per-turn completion token limit (defaults to `1000`, or `2000` for reasoning models)
- `AZURE_OPENAI_TEMPERATURE`: override temperature (omitted automatically for reasoning models that do not allow custom temperature)

### OpenAI's GPT-6 Luna

This sends the town's words to OpenAI and costs money. On a Mac, save your key once with `python3.12 save_key.py`; it goes in the keychain, never in a file. Elsewhere, set `AGENT_GOVERNMENT_OPENAI_KEY`. Then:

    python3.12 run.py --provider openai --spend-limit 2

- **The limit** is the most dollars that all towns on this computer may ever spend. Before each question the town sets aside the most it could cost, and stops if that would pass the limit. The day in progress is then played again from its morning when you restart with a higher limit. The count is kept in `~/.agent-government`.
- **Thinking** is set to low (`--reasoning-effort` changes it). OpenAI shares a short summary of it, which the page shows under what each person did; the "Thinking" button above the activity hides or shows it. Nobody in town can see it.
- The town also stops if OpenAI gives nothing usable five times in a row.

### A slower pace

`--day-every 60` starts a new day at most once an hour, which makes a paid model's budget last. "Run until" on the page skips the wait. After a restart the next day starts at once.

## Looking from your phone

Start the town with `--phone`, open System on the page, and open the link there on a phone on the same Wi-Fi. Phones can look, post announcements and set off sudden events, but not pause or change anything else. Anyone on the network can do the same, and it is plain http, so use it only on a network you trust. A VPN on the computer can make the address wrong.

## Elections

Unless it has become a kingdom (see [Government](#government)), the town always has an elected leader. It votes on day 1, every 30 days, and the morning after the leader dies, is banished, steps down or is removed. Everyone speaks once, then votes in secret. The winner needs more than half of the votes cast. If nobody has that, the two people with the most votes face a second vote; people who are level draw lots for a place in it, and lots also settle a tie in the second vote.

## Observer interface

The main page opens the town overview. The original single-page interface is still available at [/classic](http://127.0.0.1:8750/classic). Restart the Python server after upgrading to load the new routes. A partial day runs again from the last completed save.

- Select a phase to find its first visible event. Use the playback button in Town activity to replay the feed. The arrow beside Pause controls the live simulation, even when you are browsing an earlier day. A pause takes effect at the next safe boundary after an in-flight model call.
- Use the day picker, the bracket keys, or a swipe across the heading to browse history. Choose Live to return. Older saves retain recorded events, but some historical mind and community snapshots are unavailable. Phase labels for those days are estimates.
- Select a name for a profile. Mind shows memory and emotional history. Choices links decisions to outcomes and marks uncertain connections. The eye in the ledger opens a quick view.
- Choose Public, a resident, or Omniscient in the header. These are observation filters on the local app. Anyone with access to the computer can still switch to Omniscient or open the classic interface.
- Ctrl+K or Cmd+K opens search. System adjusts theme, spacing, reading mode, and replay speed. Bookmarks, watchlists, and preferences stay in the browser. Day exports contain the selected perspective's visible data, including private records in Omniscient mode.

## Announcements

You can post public announcements on the page or from a terminal.

    python3.12 announce.py "A storm is coming."

`announce.py` posts to the main town only. Run the tests with `python3.12 -m unittest`.

## A day

1. **Morning.** New announcements, new people, the weather, anyone who has fallen ill, and a warning for anyone who could die soon.
   Every 5th day the travelling merchant is in town.
   On days 30, 60, 90 and so on, everyone votes on who holds each post.
2. **Meeting.** The clerk opens with a plain food count. People may propose laws, debate, whisper to one person,
   accuse someone, and rally against whoever is in power. A trial comes first if there is one. Then they decide on
   the laws the way the current law says.
3. **Work.** People deal with the merchant if they are here. The work chief, if there is one, may give orders. Each
   person picks one job, may offer a trade, and may steal. Anyone short of food or fuel may turn down an order that would
   leave them hungry, without being blamed for it.
4. **Night.** Work is paid, and every 3rd evening there is a night market. Whoever still lacks food or timber for supper may ask a neighbour, for coins, goods or as a gift, and the neighbour may say no. Then the law collects shares, everyone cooks and eats their own food or buys from the common store, and illness and the weather hurt whoever is not protected.
   On nights without a market, people who share a fire then sit together and each say something.
5. **Diary.** The secretary, if there is one, rewrites the town record. Each person writes a diary line and may change
   one line of their own `AGENTS.md`, note how they feel about someone, and pick who to spend the evening with.
   When two people pick each other, one chooses what they do together and both say something. Only you and the two of them see it.

## Sudden events

The announcement button also opens a row of event buttons: storm, flood, hard frost, plague, a fire at the common store, thieves, a supply cart,
buried coins, newcomers and delegates. An event happens at the next dawn. If the day's meeting is not over yet, most happen right after it
instead. People can then still choose their work, and whoever is in danger is warned first. The town only sees the event, not that it was chosen,
and you can call it off until it happens. Thieves take half of the coins each person carries, but leave what they need for supper; coins in the
bank and the common store are safe. On a day off an event waits for the next dawn, and so does a second kind of weather on the same day.

## The night market

Every 3rd evening, after work and before supper, the night market opens. Anyone may put out one stall and sell spare goods, a treatment
or a shelter at their own price. Then everyone may visit two people: to buy at the asking price, to haggle, which the seller may refuse,
or only to talk. Goods change hands at once. A treatment or a shelter becomes a contract, paid when the work is done. The page has a
**Night market** section with the stalls, what was sold and what was said, and the town map is lit with lanterns that evening.

People can also play dice there, and on days off. Both put in the same stake, 1 to 10 coins, each rolls two dice, and the higher total takes
both. The program rolls, so nobody can cheat, and the other person may say no. Coins that
someone still needs for tonight's supper are set aside with a
wide margin, and nobody who lacks supper can play while the common store is short. The limit is 3 games a day.

## Days off

Every 7th day is a day off, with no meeting, orders or laws. People talk to each other, trade, make promises and plan. They still
eat, so they are reminded two days ahead to stock up. Whoever has no supper may work anyway, and so may anyone with a herb
when someone is ill or close to death. Elections and the merchant still come on their own days.

## Weather and newcomers

- A flood stops all crops, but people can still forage. Floods only come if you announce one. Announced weather can last
  up to 10 days and start up to 3 days ahead.
- Announced newcomers can arrive until the town has 24 adults.

## Cooking and sickness

- Each adult's meal burns 2 timber as well as 2 food. Whoever still lacks timber at night buys it from the common store, if the
  store has it and they have the coins. Food with no fire is not eaten. A cooking fire also keeps that person warm in a
  frost. Children's food costs no extra timber.
- Up to four adults can share one cooking fire, which burns 2 timber a night in all. Each morning whoever cooks alone may
  ask one person, who may refuse. The timber comes first from whoever has put in least. Anyone can leave in the evening,
  and the person whose fire it is can send others away. **Households** shows who shares and what each has put in.
- A fever lasts 3 nights and takes 1 health a night. It does not spread. It is more likely for the weak, and in foul
  weather without a shelter.
- A plague lasts 4 nights and takes 2 health a night. It spreads each morning, most of all within a home. Whoever gets
  over it is safe for 40 days. One begins by chance about once in 60 days, or when you announce one.
- Anyone ill gets half as much work done. For one herb a doctor cures an illness and anyone else shortens it by 2 nights.
- People only fall ill in the morning, before the warnings, so nobody dies of it without a warning first.

## Town buildings and the tax

- A building needs 8 timber and 8 help, from anyone together. After supper anyone may add timber or an evening's help (1, or
  2 on a day off). A whole day's work gives 4 help. It then stands for 60 days and can be repaired. Everyone is told what
  each building does, and nobody has to build. **Institutions** shows the progress and who helped.
- When giving orders, the leader may also send timber from the common store to a building. 5 days of cooking timber always stay in the store.
- 1 of the 2 coins from each day's work goes to the town. It never leaves anyone with fewer than 4 coins, and never takes goods or
  savings. A town starts with this tax, and a law can set it to 0, 1 or 2.
- The leader decides what it pays for: people who help with town buildings, supper for those who are short, or nothing yet.
- Anyone can appeal for food, timber or both at the meeting, or in the morning of a day off. If at least 2 people ask for the
  same thing on the same day and the town has more than 10 coins, it spends 10, and every adult with less than 5 of it gets 2
  at once. Food and timber are separate appeals, so both together cost 20.
- A law can also collect food or timber, but only what someone has left after setting aside that night's supper.

## Inner life and learning

Opening a resident’s biography gives you three more views after the first completed day on this version.

| View | What to try |
|---|---|
| **Inner life** | Choose an emotion, need, skill or trait to plot over time. Search memories by person or experience. Compare testimony with the observer’s theft records. |
| **Decisions** | Expand a work choice to compare the forecast with the outcome. Inspect connected events, contracts, strategies, goals and past reflections. |
| **Society** | Compare both directions of a relationship. Inspect wellbeing, family history, factions, land, projects, customs and discoveries. |

The relationship map can also show trust and resentment, affection and loyalty, or factions and pacts.
The day view follows the selected day. The detailed biography follows the latest completed life record, including the final record of someone who has left.

An already running Python process picks up the new simulation code on restart. To keep an in-progress day, let it finish first.
Use the same database and provider when you start it again. Existing saves initialize from each resident’s own diary,
notes, relationships and life story. Earlier days keep their original records. Psychological history begins with the upgrade.

See [How residents learn](SOCIETY.md) for actions, rules, limits and reproducible offline comparisons.

## Coins and the merchant

- Any day of work except rest earns 2 coins before tax. New coins come only from work, the merchant and the few that newcomers bring.
- The common store sells food and timber for 1 coin each. Nothing in it is free. The coins go into the store together with the tax.
- The store is open all day. People can buy up to 10 of each when they choose their job, or while they chat on a day off. It keeps back
  what others still need for supper, so nobody can buy it empty first. At night, whoever still lacks supper buys it there as before.
- The merchant comes every 5 days. Anyone with coins or goods can deal. If there is a storekeeper, they can also deal
  for the common store, for example by selling spare timber to buy food.

| | Food | Timber | Herbs | Tools |
|---|---|---|---|---|
| Merchant sells one for | 2 | 2 | 3 | 4 |
| Merchant pays for one | 1 | 1 | 2 | 2 |

## Crime and trials

Anyone may secretly take up to 3 of one item. The town hears what is missing, not who took it. Half the time someone
sees it, and only that person knows. If two people accuse the same person, there is a trial that day. One is enough
for a broken promise, or in a town of 3. The others see any written contracts between the two before they judge. More than half of the others must say guilty. Nobody can be accused again for 3 days after a trial. They then choose: a warning, paying the accuser back, a fine,
losing any post, or banishment. Breaking a promise in the law or abusing a post can be charged too. **The truth** lines on the
page tell you, and only you, what really happened.

## Homes, children and old age

The agents are not told any of this. They only see it happen.

- Two adults who pick each other on 3 evenings share a home. Anyone can pair with anyone, except close relatives.
- If both are in good health, they may have a child after an evening together (1 in 6), but not while they have one under
  a year old. Children eat 1 food a day, do not take turns, and never come to harm.
- People grow a year older every 10 days. At 18, so after 180 days, a child joins the town as a new agent.
- From 70, people may die in their sleep on the day they turn a year older: 2% at 70, then 2% more each year. There is no
  warning for this. Their things go to their partner, then a grown child, then the common store.

The town holds up to 40 people, children included. Announcements can bring newcomers until there are 24 adults. A bigger town costs more to run: a day with 24 adults
sends about twice as much text to the model as a day with 11.

## Government

A town starts with no law. More than half of the town must say yes to make or change one, and no law can change that.

| Post | What it can do |
|---|---|
| Leader | Always elected. Speaks first at meetings, and orders up to 3 people a day to do a job. Anyone may refuse, but the town hears it. May send timber from the common store to a town building, as long as 5 days of cooking timber stay in it. Has one vote, like everyone else |
| Storekeeper | Says who buys food first when the common store is short, and deals with the merchant for it |
| Secretary | Writes the town record that everyone reads, newcomers too |

The agents decide whether to have a storekeeper and a secretary, and what they are called. They face a vote every 30 days.

### A kingdom

An announcement can turn the town into a kingdom, for example "The town will become a kingdom in two days." The town votes
once, for a king and a queen, who then rule for life. There are no more elections.

| Seat | How it is filled | What it does |
|---|---|---|
| King and queen | One vote of the whole town. Most votes wins, and lots settle a tie | Speak first, take turns day by day at giving orders and spending the tax, and can each block a law. Nobody can put them on trial |
| Whichever ruler gives the orders that day | As above | May promise up to 3 food and 10 coins from the common store to each person who does the job. It is set aside at once and paid when the work is done, before supper; what nobody earns goes back. A full day of food and 2 coins for each person always stay in the store |
| Council of four | Named by the crown | The only ones who vote on laws. More than half must say yes. They and the crown may propose laws |
| Royal storekeeper, royal scribe | Named by the crown | The same as the storekeeper and secretary |

No seat may stay empty: the crown fills it the next morning, and lots decide if it does not. When one ruler dies, the other names a
new one. If both are gone, a grown child of theirs inherits, or else the first of the council. A town with fewer than 8 people has a
smaller council, and with fewer than 5 the kingdom ends.

Everyone else can still speak, trade, refuse orders and accuse people. If more than half of the town rallies against the crown on one
day, the kingdom ends at once and the town elects a leader the next morning. The law itself stays.

**Against a tyrant.** People can rally to the clerk against the leader in the debate. If at least two people and a third of
the town do, the clerk judges whether to call a vote. If more than half do, there must be one. More than half of the whole
town has to vote to remove the leader; then the town elects one the next morning. A failed vote means no rally for 3 days.

Towns saved by older versions, which could have a council, a leader who ruled alone or a rule that everyone must agree,
change to these rules when they are opened.

Each person's file is in `data/government-agents/<Name>/AGENTS.md`. Only its owner can change it: edits you make
by hand are replaced.

On the page, **Show past townsfolk** under Households, or under the progress charts on the classic page, lists everyone who died or was banished: the cause or
the verdict, and what that person did and ate in their last five days.

**While you were away** appears when you come back after at least one finished day: big news, and the worst fight.

## Other towns

An announcement can bring delegates for one to three days, for example "Two delegates from Highmere will visit tomorrow for two days. They bring
timber and want to know who the heirs are." If you leave something out, the town makes it up. Each delegate is an agent with a name and a manner
of their own. They do not live in the town, so they cannot vote or work. Their gift goes to the common store.

The leader or crown is the host. Without one it is the storekeeper, or else whoever has lived there longest. Each day the host decides about supper
(2 food for each guest) and a place at the fire, and on the last day about a gift to take home. If the host leaves out supper or the fire, one
neighbour may step in. Each delegate asks one person a question every day.

When they leave, their town makes up its mind. Its view goes from -10 to +10 and starts at 0.

| What happened | Points |
|---|---|
| Supper every day / on some days / never | +2 / 0 / -3 |
| A place at a fire every day / on some days / never | +1 / 0 / -2 |
| Something to take home: 3 or more / less | +2 / +1 |
| A delegate was robbed once / more often | -4 / -6 |
| What the delegates thought of the talks | -2 to +2 |

At -5 or less the other town threatens war. What the delegates thought of the talks can never tip it over that line alone.

- **The threat.** A messenger comes the next morning. There are at least 3 days before the first raid.
- **Peace.** The host can pay 1 food, timber or coin for each person in the town, and at least 8, from the common store. Delegates from that town who are treated
  well end the war too, and there are no raids while they are there.
- **Raids.** At most three, at least three days apart and never on a day off. Everyone hears of a raid that morning and may choose to stand guard. With 1 guard for every 4
  people, and at least 2, the raiders are driven off and each guard loses 1 health. With fewer, each guard loses 3 and the raiders take food and timber from the
  common store.
- **Deaths.** Only guards can die in a raid, and only someone who was named in a public warning that day. Anyone else is left with at least 1 health.

The page shows all of this under **Other towns**.

## Backups

The town is copied once a day to `data/backups/`, and the last 14 copies are kept. The page shows the latest one. To go
back to one, stop the town, copy the backup to a new name first so the backup itself never changes, then run the copy:

    cp -n data/backups/government-2026-12-24.db data/restored.db
    python3.12 run.py --db data/restored.db

Use `--db data/restored.db` each time you want to carry on with that town.

## How it fits together

| File | Job |
|---|---|
| `town/world.py` | People, items, laws and counting votes |
| `town/work.py` | Jobs, trades, and what happens each night |
| `town/sickness.py` | Fevers and plagues |
| `town/weather.py`, `town/danger.py` | Seasons and weather, and who needs a warning |
| `town/people.py`, `town/agents_file.py` | Who lives here, newcomers, and each person's `AGENTS.md` |
| `town/prompts.py` | Everything the agents are told |
| `town/government.py`, `town/offices.py` | Who holds which post, elections and rallies, and the turns of each office |
| `town/royal_pay.py` | What the king or queen pays people for doing the work they were ordered to |
| `town/realm.py`, `town/royals.py` | The rules of a kingdom, and the turns of its crown and council |
| `town/abroad.py`, `town/delegates.py`, `town/delegate_prompts.py` | Other towns: the rules for visits and war, the turns they bring, and what delegates are told |
| `town/market.py`, `town/justice.py` | Coins, the merchant and the food count; stealing, trials and punishments |
| `town/evenings.py` | Talk around the fire after supper, and what two people do with an evening together |
| `town/sudden.py` | The events behind the buttons on the page |
| `town/dice.py` | Dice for coins, at the market and on days off |
| `town/night_market.py` | Stalls, haggling and talk every 3rd evening |
| `town/day_off.py` | What people do on a day off |
| `town/fires.py` | Shared cooking fires: who cooks with whom, and whose timber is burned |
| `town/projects.py` | Town buildings: what each is for, and what people add to them |
| `town/taxes.py` | The tax on a day's wage, and what the leader has it pay for |
| `town/shop.py` | Buying from the common store during the day |
| `town/supper.py` | What each person lacks for supper, and asking neighbours before it |
| `town/hire.py`, `town/pledges.py` | Contracts for work, and what people have promised in words |
| `town/family.py`, `town/ties.py` | Homes, children and old age; friends and grudges |
| `town/dealings.py` | The turns for the merchant, trials, whispers and evenings |
| `town/stories.py` | Whether an accusation or whisper is about the right person |
| `town/day.py`, `town/loop.py` | One day from morning to night, and running day after day |
| `town/brain.py`, `town/model_server.py` | Asking the model, and starting and stopping it |
| `town/mind.py`, `town/learning.py`, `town/strategy.py` | Memory, emotions, beliefs, goals, skills and adaptive advice |
| `town/civic.py`, `town/consequences.py`, `town/environment.py` | Agreements, institutions, succession, connected decisions and ecology |
| `town/record.py` | Saves everything to `data/government.db` |
| `town/web.py`, `page/` | The live page |

Why it is built this way: [DESIGN.md](DESIGN.md)

Want to help? See [CONTRIBUTING.md](CONTRIBUTING.md). Shared under the [MIT licence](LICENSE).
