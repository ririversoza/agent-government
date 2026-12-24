"""Everyone is told their own nature, and nobody else's."""
import unittest

from town import mind
from town.character import NATURE, nature, nature_of
from town.mind import TRAITS
from town.people import starting_town
from town.prompts import clerk_public_role, person_role


class Character(unittest.TestCase):
    def test_every_trait_has_words_for_both_ends(self):
        self.assertEqual(set(NATURE), set(TRAITS))
        words = [text for pair in NATURE.values() for text in pair]
        self.assertEqual(len(set(words)), 2 * len(TRAITS))

    def test_the_strongest_traits_are_described(self):
        told = nature({**dict.fromkeys(TRAITS, 50), "honesty": 5, "ambition": 90, "risk": 80, "courage": 25, "patience": 51})
        self.assertIn("You lie easily", told)
        self.assertIn("You want to run this town", told)
        self.assertNotIn("You wait, watch", told)

    def test_only_the_person_knows_their_nature(self):
        town = mind.prepare(starting_town())
        natures = {p.name: nature_of(town, p.name) for p in town.people}
        self.assertEqual(len(set(natures.values())), len(natures))
        for person in town.people:
            role = person_role(person, town, 1)
            self.assertEqual([n for n, told in natures.items() if told in role], [person.name])
            self.assertNotIn(natures[person.name], clerk_public_role(town, 1))

    def test_a_newborn_town_without_minds_still_works(self):
        town = starting_town()
        self.assertNotIn("Your nature", person_role(town.people[0], town, 1))


if __name__ == "__main__":
    unittest.main()
