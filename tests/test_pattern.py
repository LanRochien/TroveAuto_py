from __future__ import annotations

import unittest

from troveautopy.core.pattern import find_aob, parse_aob


class AobPatternTests(unittest.TestCase):
    def test_parse_wildcards(self) -> None:
        pattern = parse_aob("48 8B ?? XX 90")
        self.assertEqual(pattern.bytes_, bytes([0x48, 0x8B, 0x00, 0x00, 0x90]))
        self.assertEqual(pattern.mask, bytes([0xFF, 0xFF, 0x00, 0x00, 0xFF]))

    def test_find_aob(self) -> None:
        data = bytes.fromhex("90 48 8B 11 22 90 48 8B AA BB 90")
        pattern = parse_aob("48 8B ?? ?? 90")
        self.assertEqual(find_aob(data, pattern), [1, 6])

    def test_invalid_token(self) -> None:
        with self.assertRaises(ValueError):
            parse_aob("48 8B ZZZ")


if __name__ == "__main__":
    unittest.main()
