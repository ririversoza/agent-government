"""Reproducible offline endurance run. python -m tests.simulate --days 1000"""

import argparse
import json

from tests.fake_model import FakeModel, speaker
from town.day import MOST_PROMPT, Day
from town.people import starting_town
from town.record import Record


def simulate(seed, days, path=":memory:", follow=False):
    store = Record(path)
    try:
        town = store.load_town(lambda: starting_town(seed))
        longest = calls = 0
        winters = []
        meals = missed = 0
        for d in range(1, days + 1):

            def initiative(role, prompt):
                if speaker(role) == "Tamsin":
                    return {1: "promise", 3: "pay", 4: "join", 5: "found custom"}.get(d % 40, "none")
                return "none"

            def work(role, prompt):
                # Deliberately controlled policy. No network or model weights.
                return prompt.rsplit("Your experience suggests ", 1)[1].split(" (")[0] if follow else "farm"

            model = FakeModel(
                work=work,
                initiative=initiative,
                with_person="Odo",
                topic_detail="Harvest circle",
                quantity=1,
                within=1,
                goal="master a skill",
                chance=71,
                tomorrow="Check winter supplies.",
                lesson="Keep enough grain for a storm.",
                evening_with=lambda role, _: {"Odo": "Tamsin", "Tamsin": "Odo"}.get(speaker(role), "nobody"),
            )
            town = Day(town, store, model).live()
            report = next(e["data"] for e in store.events_of(d) if e["kind"] == "work")
            meals += len(report)
            missed += sum(bool(r["hunger_harm"]) for r in report)
            if 30 <= (d - 1) % 40:
                if (d - 1) % 40 == 30:
                    winters.append([0, 0])
                winters[-1][0] += sum(bool(r["hunger_harm"]) for r in report)
                winters[-1][1] += len(report)
            longest = max(longest, max(len(a) + len(b) for a, b in model.seen))
            calls += len(model.seen)
            assert longest <= MOST_PROMPT, (d, longest)
            assert all(len(m["memories"]) <= 96 for m in town.society["minds"].values())
            assert all(min(p.items.values()) >= 0 for p in town.people)
            if d % 50 == 0 or d == days:
                assert store.load_town(None) == town
        return dict(
            seed=seed,
            days=days,
            follow=follow,
            missed=missed,
            meals=meals,
            winters=winters,
            longest=longest,
            calls=calls,
            deaths=len(town.dead),
            living=len(town.people),
            resources=town.society["resources"],
            archive_bytes=len(json.dumps(store.biography("Tamsin"))),
        )
    finally:
        store.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=100)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 17, 35])
    parser.add_argument("--follow", action="store_true")
    args = parser.parse_args()
    for seed in args.seeds:
        print(simulate(seed, args.days, follow=args.follow), flush=True)
