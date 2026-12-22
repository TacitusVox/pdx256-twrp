# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from unittest.mock import patch
import foxfix550 as fox
import holders571 as holders
import screen571 as screen

class Edits(unittest.TestCase):
    def test_different_inputs_rejected(self):
        for fn, args in [(holders._no_automap, (b'',)),
                         (screen.edit, (b'<xml/>',b'<xml/>')),
                         (fox._edit,(fox.PM,b'unknown'))]:
            with self.assertRaises(ValueError):
                fn(*args)

    def test_target_branch(self):
        self.assertEqual(len(holders.BLOCK), holders.AFTER-holders.BRANCH)
        for offset, data in holders.UNLOCK_CALLS:
            op = int.from_bytes(data, 'little')
            delta = (op & 0x3ffffff) - ((op & 0x2000000) << 1)
            self.assertEqual(op >> 26, 0b100101)
            self.assertEqual(offset + 4 * delta, 0xfa6a0)

    def test_three_surface_sites(self):
        for name,anchor in fox.ANCHORS.items():
            src = b'\n\t'.join([anchor,fox.ALLOC,fox.ZERO,fox.OLD])
            with patch.dict(fox.PINS, {name:fox.sha(src)}):
                result = fox._edit(name,src)
                self.assertNotIn(fox.OLD, result)
                self.assertIn(fox.NEW, result)
                self.assertIn(fox.MARKERS[name], result)
