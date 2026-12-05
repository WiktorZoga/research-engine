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

    def test_every_released_version_of_a_project_skill_can_be_upgraded(self):
        repository = Path(__file__).resolve().parents[1]
        if not (repository / ".git").exists():
            self.skipTest("needs the engine's Git history")
        import subprocess
        for name in skills.PROJECT_SKILLS:
            path = f"rengine/skills/{name}/SKILL.md"
            current = hashlib.sha256((repository / path).read_bytes()).hexdigest()
            commits = subprocess.run(["git", "-C", repository, "log", "--format=%H", "--", path],
                                     capture_output=True, text=True, check=True).stdout.split()
            for commit in commits:
                shown = subprocess.run(["git", "-C", repository, "show", f"{commit}:{path}"], capture_output=True)
                if shown.returncode:
                    continue
                digest = hashlib.sha256(shown.stdout).hexdigest()
                self.assertTrue(digest == current or digest in skills.PREVIOUS.get(name, ()),
                                f"{name} at {commit[:7]} is neither current nor listed in PREVIOUS")
