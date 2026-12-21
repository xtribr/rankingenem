"""Tests for scripts/extract_habilidades_escola.py — per-skill scoring logic.

Validates the pure functions that map microdata responses to per-habilidade
accuracy, including LC language slicing and annulled-item handling.
"""

import sys
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "scripts"))

from extract_habilidades_escola import (  # noqa: E402
    build_item_maps,
    derive_lc_gabarito,
    score_area,
)


class ScoreAreaTest(unittest.TestCase):
    def test_basic_correct_and_wrong(self):
        # positions 1,2 -> hab 10 ; positions 3,4 -> hab 11
        resp = "ABCD"
        gab = "ABXD"  # pos3 annulled
        habs = [10, 10, 11, 11]
        out = score_area(resp, gab, habs)
        # hab10: both answered, both correct
        self.assertEqual(out[10], (2, 2))
        # hab11: pos3 annulled -> dropped; pos4 correct
        self.assertEqual(out[11], (1, 1))

    def test_annulled_chars_dropped(self):
        # every annulled marker removes the item from the denominator
        out = score_area("AAAA", "X*.A", [1, 1, 1, 1])
        self.assertEqual(out[1], (1, 1))  # only the 4th item counts

    def test_all_wrong(self):
        out = score_area("AAA", "BBB", [5, 5, 5])
        self.assertEqual(out[5], (0, 3))


class DeriveLcGabaritoTest(unittest.TestCase):
    def setUp(self):
        # 50-char key: [0:5] esp, [5:10] ing, [10:50] 40 common
        self.gab50 = "ESPAN" + "INGLE" + ("C" * 40)

    def test_espanhol_uses_first_five(self):
        out = derive_lc_gabarito(self.gab50, "0")
        self.assertEqual(len(out), 45)
        self.assertEqual(out[:5], "ESPAN")
        self.assertEqual(out[5:], "C" * 40)

    def test_ingles_uses_second_five(self):
        out = derive_lc_gabarito(self.gab50, "1")
        self.assertEqual(out[:5], "INGLE")
        self.assertEqual(out[5:], "C" * 40)


class BuildItemMapsTest(unittest.TestCase):
    def _item(self, prova, area, pos, hab, lingua=""):
        return {
            "CO_PROVA": prova,
            "SG_AREA": area,
            "CO_POSICAO": str(pos),
            "CO_HABILIDADE": str(hab),
            "TP_LINGUA": lingua,
        }

    def test_nonlc_ordered_by_position(self):
        rows = [
            self._item("100", "MT", 3, 13),
            self._item("100", "MT", 1, 11),
            self._item("100", "MT", 2, 12),
        ]
        nonlc, lc = build_item_maps(rows)
        self.assertEqual(nonlc["100"], [11, 12, 13])
        self.assertEqual(lc, {})

    def test_lc_language_then_common(self):
        rows = [
            # common items pos 6,7
            self._item("200", "LC", 6, 26),
            self._item("200", "LC", 7, 27),
            # language items pos 1 (esp + ing)
            self._item("200", "LC", 1, 1, lingua="0"),
            self._item("200", "LC", 1, 5, lingua="1"),
        ]
        nonlc, lc = build_item_maps(rows)
        # esp first: hab1 (lang) then common 26,27
        self.assertEqual(lc[("200", "0")], [1, 26, 27])
        # ing first: hab5 (lang) then common 26,27
        self.assertEqual(lc[("200", "1")], [5, 26, 27])


if __name__ == "__main__":
    unittest.main()
