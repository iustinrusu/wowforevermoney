"""TSM's disenchant table (wfm/tsmdestroy.py): only its Forever section is read, its first matching row per material
counts, and its list of exceptions is honoured. The file below is a made-up stand-in in TSM's layout."""
import tempfile
import unittest
from pathlib import Path

from wfm import tsmdestroy

TABLE = '''local LibTSMData = select(2, ...).LibTSMData
local Disenchant = LibTSMData:Init("Disenchant")
DATA.Vanilla = {
	["i:10940"] = { -- Strange Dust
		minLevel = 1,
		sourceInfo = {
			{class = Disenchant.ITEM_CLASSES.ARMOR, quality = 2, minItemLevel = 5, maxItemLevel = 15, matRate = 0.500, minAmount = 1, maxAmount = 2, amountOfMats = 0.750},
		},
	},
}

-- ============================================================================
-- Forever
-- ============================================================================

DATA.Forever = {
	-- Dust
	["i:10940"] = { -- Strange Dust
		minLevel = 1,
		maxLevel = 20,
		sourceInfo = {
			{class = Disenchant.ITEM_CLASSES.ARMOR, quality = 2, minItemLevel = 5, maxItemLevel = 15, matRate = 0.800, minAmount = 1, maxAmount = 2, amountOfMats = 1.200},
			{class = Disenchant.ITEM_CLASSES.ARMOR, quality = 3, minItemLevel = 5, maxItemLevel = 15, matRate = 0.800, minAmount = 2, maxAmount = 3, amountOfMats = 2.000},
			{class = Disenchant.ITEM_CLASSES.WEAPON, quality = 2, minItemLevel = 5, maxItemLevel = 15, matRate = 0.200, minAmount = 1, maxAmount = 2, amountOfMats = 0.300},
			{class = Disenchant.ITEM_CLASSES.PROFESSION, quality = 2, minItemLevel = 5, maxItemLevel = 15, matRate = 0.200, minAmount = 1, maxAmount = 2, amountOfMats = 0.300},
		},
	},
	-- Shards
	["i:10978"] = { -- Small Glimmering Shard
		sourceInfo = {
			{class = Disenchant.ITEM_CLASSES.ARMOR, quality = 2, minItemLevel = 5, maxItemLevel = 15, matRate = 0.050, minAmount = 1, maxAmount = 1, amountOfMats = 0.050},
			{class = Disenchant.ITEM_CLASSES.ARMOR, quality = 2, minItemLevel = 10, maxItemLevel = 15, matRate = 0.900, minAmount = 1, maxAmount = 1, amountOfMats = 0.900},
		},
	},
}

-- ============================================================================
-- Burning Crusade
-- ============================================================================

DATA.BCC = {
	["i:22445"] = { -- Arcane Dust
		sourceInfo = {
			{class = Disenchant.ITEM_CLASSES.ARMOR, quality = 2, minItemLevel = 5, maxItemLevel = 15, matRate = 1.000, minAmount = 9, maxAmount = 9, amountOfMats = 9.000},
		},
	},
}
'''
EXCEPTIONS = '''NonDisenchantable.All = {
	["i:38"] = true,
	["i:2575"] = true,
}
'''


class TsmDestroyTests(unittest.TestCase):
    def test_only_the_forever_section_is_read(self):
        rows = tsmdestroy.parse(TABLE)
        self.assertEqual({r[0] for r in rows}, {10940, 10978})                 # not Vanilla's or BCC's Arcane Dust
        self.assertIn((10940, 4, 2, 5, 15, 0.8, 1, 2, 1.2), rows)              # Forever's 0.8, not Vanilla's 0.5
        self.assertEqual(len(rows), 5)                                         # PROFESSION (retail only) left out

    def test_first_matching_row_per_material_as_tsm_does(self):
        td = tsmdestroy.TsmDisenchant(rows=tsmdestroy.parse(TABLE))
        self.assertEqual(tsmdestroy.materials(td, 1, 4, 2, 12),
                         [(10940, 0.8, 1, 2, 1.2), (10978, 0.05, 1, 1, 0.05)])  # the shard's later row never counts
        self.assertEqual(tsmdestroy.materials(td, 1, 4, 3, 12), [(10940, 0.8, 2, 3, 2.0)])

    def test_load_from_the_addons_folder(self):
        with tempfile.TemporaryDirectory() as d:
            addons = Path(d)
            self.assertIsNone(tsmdestroy.load(addons))                          # TSM not there
            table, exceptions = tsmdestroy.files(addons)
            table.parent.mkdir(parents=True)
            table.write_text(TABLE, encoding='utf-8')
            exceptions.parent.mkdir(parents=True)
            exceptions.write_text(EXCEPTIONS, encoding='utf-8')
            td = tsmdestroy.load(addons)
            self.assertEqual((len(td.rows), td.materials, td.excluded), (5, 2, {38, 2575}))
            self.assertEqual(tsmdestroy.materials(td, 2575, 4, 2, 12), [])


if __name__ == '__main__':
    unittest.main()
