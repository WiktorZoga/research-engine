import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rengine import skills


class SkillsTest(unittest.TestCase):
    def test_install_upgrades_known_versions_and_keeps_local_edits(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            skills.install(root)
            target = root / ".agents/skills/math-prove/SKILL.md"
            packaged = target.read_bytes()
            old = b"an earlier packaged procedure\n"
            target.write_bytes(old)
            with patch.dict(skills.PREVIOUS, {"math-prove": {hashlib.sha256(old).hexdigest()}}):
                skills.install(root)
            self.assertEqual(target.read_bytes(), packaged)
            target.write_bytes(b"a local edit by the operator\n")
            with self.assertRaises(ValueError):
                skills.install(root)
