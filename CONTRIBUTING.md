# Contributing

Pull requests are welcome. For anything big, open an issue first so we can agree on the idea before you build it.

## Make a change

1. Fork the repo and clone your fork.
2. Make a branch: `git checkout -b my-change`.
3. Make the change, and add a test that fails without it.
4. Run the tests: `python3.12 -m unittest`. They take a few seconds and need Python 3.12, but not LM Studio or the model.
5. Open a pull request to `main`. Say what changed, why, and how you checked it.

To see your change in a running town you need a Mac with LM Studio (see [README.md](README.md)). Try it on a separate
town, so your own is safe:

    python3.12 run.py --db data/try.db --port 8751 --days 3

## Rules a change must keep

[DESIGN.md](DESIGN.md) explains why. In short:

- **Code keeps the facts.** Agents talk, choose and vote. Only code moves items, counts votes and applies laws.
- **The clerk's secret stays secret.** Townspeople must never learn that the clerk can change the weather or bring in people.
- **Agents never learn who writes the announcements,** and people outside the town can only post announcements and set off sudden events. Agents never learn that anyone sets those off.
- **Families are found out, not explained.** No prompt may tell agents about homes, children or ageing.
- **Nobody dies of hunger or weather without a warning first.**
- **Nothing leaves the computer unless its owner chooses a cloud model.** The local model is the default. Agents get no
  internet or file access, and the page listens on 127.0.0.1 only.
- **Saved towns still open.** If you add a field, give it a default so older towns keep working.

## Style

- The Python standard library only: nothing to install with pip. The page is plain HTML, CSS and JavaScript.
- Plain words and short functions. Agents run on a small model, so keep prompts short too.
- Commit messages start with a type, such as `feat:`, `fix:`, `docs:` or `test:`.
- Do not commit anything from `data/`, or any passwords, keys or personal details.

By opening a pull request you agree that your work is shared under the [MIT licence](LICENSE).
