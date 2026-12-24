# Design choices

- **Code keeps the facts.** Agents only talk, choose and vote. Code moves items, counts votes and applies laws, so
  nobody can talk their way into food. Agents have no file or internet access.
- **You are the notice board.** Agents see announcements, not who wrote them, and cannot reply.
- **The clerk has a secret.** Your announcements can make the clerk change the weather or bring in people. Only the
  clerk is told this. It is kept out of the townspeople's prompts, and marked "Only you see this" on the page.
- **Votes, thoughts and diaries are private** between agents. You can read them.
- **Warnings are a promise.** Each morning code works out who could die if they do nothing for two days. It uses
  today's weather only, so it cannot give away a storm the clerk is planning. It checks again after a new
  law, an election, a trade, a theft, a trial and every deal with the merchant. Each person is judged as if everyone
  else had plenty of coins to buy the store empty. Someone with no coins is warned even beside a full store.
  If a late theft takes the timber they need, the warning may come after they have already chosen their work. A storekeeper may serve anyone last, so each person is judged as if they were.
- **Elections are on fixed days.** Day 1 and every 30 days, so nobody in power can put one off. The town also elects a
  leader the morning after that post falls empty. The other posts stay empty until the next election or a new law.
- **Nobody can rule alone.** More than half of the town must say yes to every law. No plan can change that, or name or
  remove the leader.
- **The clerk cannot remove anyone.** It can only call a vote. Losing power leaves the rest of the law as it was.
- **What agents write cannot pass for a fact.** Speeches are one line, promises and the town record cannot close their
  own quotation marks, campaign words and the names of groups and customs are always quoted, and a post cannot be called "leader", "clerk" or someone's name.
- **A day counts only when it is finished.** Luck depends only on the town and the day number, so replaying a day
  gives the same dice. The agents may still say different things.
- **Shortages are public, belongings are not.** The town hears each morning who lacks food or fuel for supper, but never how
  much anyone has. If a neighbour turns someone down, only what was asked for is announced.
- **Announcements wait at night.** One posted after work ends is read the next morning, so everyone hears it.
- **Memory is limited on purpose.** Recent diary pages are kept and older ones are folded into a short life story,
  and the agent recalls up to four ranked experiences. The observer archive retains the daily records.
- **The town never dies out.** It is topped up to 3 people, and newcomers stop at 14. Children of the town have no such limit,
  apart from a technical one of 20 people and children together, because more would not fit in the model's memory.
- **Code knows the truth, the town does not.** Code records who stole and shows it only to you. The town has to judge by
  what people saw and said, so it can convict the innocent.
- **Families are found out, not explained.** The agents choose who to spend time with. No prompt
  explains homes, children or ageing. Everyone in town is an adult, so only adults can share a home. Children are not
  agents until they are 18.
- **Land wears out by the share of the town working it,** not the number of people, so a bigger town does not starve just
  by being bigger. Tired land gives less, but never less than a worker's own food for the day in weather that allows it.
- **Coins come from work.** Paying for each day of work means anyone who works can afford to eat, as long as there is food to
  buy. The merchant buys for less than they sell, so nobody can get rich by trading in circles.
- **A prompt always fits.** The day's talk is cut to the room that is left after what a person knows and is asked.
- **Backups are whole copies.** They use SQLite's own backup, under a temporary name until finished, so a half-made copy
  is never mistaken for a good one. If one fails, the page says so and the town goes on.
- **The page is for this Mac only.** It listens on 127.0.0.1 and refuses requests from other websites.

## Known limits

- The 9B model sometimes misremembers or accuses people of things that did not happen. The facts on the cards and
  in the "work" lines are always from code.
- The town record is the secretary's own words, so it can be wrong or unfair. Code stops it only from inventing deaths
  while nobody has ever died.
- Code checks that the proof is about the person accused, and that a whisper does not talk about its own listener as
  someone else (`town/stories.py`). A mixed-up reply is asked for once more, then only that part is dropped and noted as
  trouble. Code never checks if the proof is true, so people can still lie.
- Structured delivery pledges are checked automatically. The town interprets free-form promises and decides whether to accuse anyone.
- Backups are on the same disk as the town, so they do not protect against losing the Mac.
- More people make longer days, because they take turns on one model.
- With a cloud model the town's words leave the computer. That has to be chosen, never happens by default, and a key is only
  sent over https and never follows a redirect.
- The security scan flags the model address, the file paths and the weather dice. Checked by hand: the local address must be
  on this computer, the page serves a fixed list of files, `--db` is typed by you, and the dice protect nothing.
