"""Deterministic fantasy combat mechanic ordering and bounded pools."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_arena_rules import damage, guard, pay


def fighter(**patch):
    return {"life": 100, "shield": 20, "energy": 12, "mana": 5, "stamina": 40,
            "armor": 5, "resist": {"physical": 200_000, "magic": 500_000},
            "guard": None, "stagger_until": 0, "invulnerable_until": 0, **patch}


def attack(**patch):
    return {"kind": "physical", "damage": 100, "critical_ppm": 500_000, "critical_multiplier_ppm": 2_000_000,
            "stagger": 3, "invulnerability": 2, **patch}


class ArenaRules(unittest.TestCase):
    def test_block_then_resist_armor_crit_shield_life(self):
        target = fighter()
        self.assertTrue(guard(target, "block", 0))
        self.assertEqual(target["stamina"], 32)
        result = damage(target, attack(), 1, 499_999)
        self.assertEqual(result, {"status": "block", "life_damage": 10, "shield_damage": 20,
                                  "critical": True, "amount": 30, "defeated": False})
        self.assertEqual((target["life"], target["shield"]), (90, 0))
        self.assertEqual((target["stagger_until"], target["invulnerable_until"]), (4, 3))
        self.assertEqual(damage(target, attack(), 2, 0)["status"], "invulnerable")
        self.assertEqual(damage(target, attack(), 3, 500_000)["amount"], 15)

    def test_dodge_parry_and_exact_half_open_window(self):
        target = fighter(invulnerable_until=4)
        self.assertTrue(guard(target, "dodge", 1))
        self.assertEqual(damage(target, attack(), 3, 0)["status"], "dodge")
        self.assertEqual(damage(target, attack(critical_ppm=0), 4, 0)["status"], "hit")
        target = fighter()
        self.assertTrue(guard(target, "parry", 4))
        result = damage(target, attack(), 5, 0)
        self.assertEqual((result["status"], result["amount"], result["critical"]), ("parry", 0, False))
        self.assertEqual(damage(target, attack(), 6, 0)["status"], "hit")

    def test_typed_nonphysical_damage_and_defeat_clamps(self):
        target = fighter(life=8, shield=1, armor=99)
        result = damage(target, attack(kind="magic", damage=50), 0, 999_999)
        self.assertEqual(result, {"status": "hit", "life_damage": 8, "shield_damage": 1,
                                  "critical": False, "amount": 25, "defeated": True})
        self.assertEqual((target["life"], target["shield"]), (0, 0))

    def test_atomic_resource_payment(self):
        target = fighter(stamina=4)
        self.assertFalse(pay(target, "mana", 6))
        self.assertFalse(pay(target, "energy", -1))
        self.assertFalse(pay(target, None, 1))
        self.assertTrue(pay(target, "none", 0))
        self.assertTrue(pay(target, "mana", 5))
        self.assertEqual(target["mana"], 0)
        self.assertFalse(guard(target, "block", 9))
        self.assertEqual((target["stamina"], target["guard"]), (4, None))


if __name__ == "__main__":
    unittest.main()
