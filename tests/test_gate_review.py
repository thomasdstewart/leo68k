import unittest

from scripts.gate_review import pairs, review


class GateReviewTests(unittest.TestCase):
    def test_placement_and_gate_count(self):
        positions, blocks, groups = review()
        self.assertEqual(sum(r.startswith("U") for r in positions), 123)
        self.assertEqual(blocks, dict(dram=28, refresh=14, local=49, interface=12, reset=4))
        outputs = [nets for chips in groups.values() for _, _, _, nets in chips.values()]
        self.assertEqual((len(outputs), sum(map(len, outputs)), sum(n.count("NC") for n in outputs)),
                         (57, 195, 32))
        self.assertEqual(groups["SN74LS07DR"]["U145"][3],
                         ["CPU_RESET#", "LED_K", "RESET_LED_K", "HALT_LED_K", "NC", "NC"])

    def test_consolidation(self):
        candidates = list(pairs(review()[2]))
        self.assertEqual(len(candidates), 7)
        self.assertTrue(all(row[3] != row[4] for row in candidates))
        self.assertEqual(min(candidates, key=lambda row: row[5])[1:],
                         ("U142", "U198", "refresh", "interface", 36.5, "bottom", "bottom"))
        self.assertFalse(any("08PWR" in part for part, *_ in candidates))
