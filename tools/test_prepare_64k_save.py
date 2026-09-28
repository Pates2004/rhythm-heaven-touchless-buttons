from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import patch

from prepare_64k_save import convert


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'save' / 'Rhythm Heaven Touchless.sav'
PREPARED = ROOT / 'save' / 'Rhythm Heaven Touchless 64Kbit.sav'
INVALID_OUTPUT = ROOT / 'Workspace' / 'rejected_64k_save.sav'


class Prepare64KSaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assertFalse(INVALID_OUTPUT.exists())
        self.raw = SOURCE.read_bytes()

    def test_prepared_copy_matches_original_prefix(self) -> None:
        self.assertEqual(PREPARED.read_bytes(), self.raw[:8192])
        self.assertEqual(len(PREPARED.read_bytes()), 8192)

    def test_rejects_nonzero_tail(self) -> None:
        altered = bytearray(self.raw)
        altered[-1] = 1
        with patch.object(Path, 'read_bytes', return_value=bytes(altered)):
            with self.assertRaisesRegex(ValueError, 'padded area contains data'):
                convert(SOURCE, INVALID_OUTPUT)
        self.assertFalse(INVALID_OUTPUT.exists())

    def test_rejects_mismatched_mirror(self) -> None:
        altered = bytearray(self.raw)
        altered[4096] = 1
        with patch.object(Path, 'read_bytes', return_value=bytes(altered)):
            with self.assertRaisesRegex(ValueError, 'two save blocks differ'):
                convert(SOURCE, INVALID_OUTPUT)
        self.assertFalse(INVALID_OUTPUT.exists())

    def test_rejects_missing_profile_header(self) -> None:
        altered = bytearray(self.raw)
        altered[0x400] = 0
        altered[0x1400] = 0
        with patch.object(Path, 'read_bytes', return_value=bytes(altered)):
            with self.assertRaisesRegex(ValueError, 'profile headers are missing'):
                convert(SOURCE, INVALID_OUTPUT)
        self.assertFalse(INVALID_OUTPUT.exists())

    def test_refuses_to_overwrite_existing_save(self) -> None:
        with self.assertRaises(FileExistsError):
            convert(SOURCE, PREPARED)


if __name__ == '__main__':
    unittest.main()
