"""Exercise the packaged backend under a temporary home on macOS."""

import itertools
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

resources = (
    Path(sys.argv.pop(1)).resolve()
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1] / "build/技能开关.app/Contents/Resources"
)
sys.path.insert(0, str(resources))
import settings as backend  # noqa: E402


class SwitchTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(
            os.environ,
            {
                k: ""
                for k in (
                    "CODEX_HOME",
                    "KIMI_CODE_HOME",
                    "CLAUDE_CONFIG_DIR",
                    "DSH_HOME",
                )
            },
        )
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.tool = backend.Switches(self.home)

    def skill(self, root, name):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: 测试技能\n---\nExample"
        )
        (folder / "helper.md").write_text("Example resource")
        return folder

    def apply(self, flags, allow=True):
        snap = self.tool.snapshot()
        self.assertEqual(len(snap["items"]), 1)
        return self.tool.save(
            {
                "stamp": snap["stamp"],
                "changes": {snap["items"][0]["id"]: list(flags)},
                "allowMove": allow,
            }
        )

    def test_all_64_shared_states(self):
        t = self.tool
        self.skill(t.shared, "example")
        self.assertEqual(
            self.tool.snapshot()["items"][0]["enabled"], [True] * 5 + [False]
        )
        self.apply([True] * 6, False)
        t.claude.write_text('{"theme":"dark","skillOverrides":{"other":"name-only"}}')
        patterns = list(itertools.product([True, False], repeat=6))
        random.Random(31).shuffle(patterns)
        for flags in patterns:
            with self.subTest(flags=flags):
                result = self.apply(flags)
                self.assertEqual(result["items"][0]["enabled"], list(flags))
                root = t.shared if all(flags[2:5]) else t.library
                self.assertEqual((t.roots[5] / "example").resolve(), root / "example")
                self.assertTrue((root / "example/helper.md").is_file())
                cfg = json.loads(t.claude.read_text())
                self.assertEqual(cfg["theme"], "dark")
                self.assertEqual(cfg["skillOverrides"]["other"], "name-only")
                self.assertEqual(
                    cfg["skillOverrides"].get("example", "on") != "off", flags[5]
                )

    def test_private_skills(self):
        for i, root in enumerate(self.tool.roots):
            self.skill(root, "same-name")
        for value in (False, True):
            snap = self.tool.snapshot()
            self.assertEqual(len(snap["items"]), 6)
            changes = {}
            for row in snap["items"]:
                flags = [False] * 6
                flags[row["owner"]] = value
                changes[row["id"]] = flags
            self.assertEqual(len(changes), 6)
            result = self.tool.save(
                dict(stamp=snap["stamp"], changes=changes, allowMove=True)
            )
            for row in result["items"]:
                self.assertEqual(row["enabled"], changes[row["id"]])
                self.assertTrue(Path(row["path"]).is_file())
                self.assertEqual(row["parked"], not value and row["owner"] in (2, 3, 4))

    def test_export(self):
        folder = self.skill(self.tool.roots[5], "local")
        self.skill(self.tool.roots[5] / "synced", "synced-example")
        (folder / ".env").write_text("test")
        (folder / "alias").symlink_to(folder / "helper.md")
        entries = self.tool.snapshot()["items"]
        self.assertEqual(len(entries), 1)
        out = self.home / "test.zip"
        backend.archive(entries[0], out)
        with zipfile.ZipFile(out) as f:
            self.assertEqual(
                sorted(f.namelist()), ["local/SKILL.md", "local/helper.md"]
            )

    def test_rollback_and_confirmation(self):
        folder = self.skill(self.tool.shared, "example")
        flags = [True, True, False, True, True, False]
        with self.assertRaises(ValueError):
            self.apply(flags, False)
        with patch.object(backend, "link_to", side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                self.apply(flags)
        self.assertTrue((folder / "SKILL.md").is_file())
        self.assertFalse((self.tool.library / "example").exists())

    def test_reject_stale_changes(self):
        self.skill(self.tool.roots[0] / ".system", "example")
        snap = self.tool.snapshot()
        config = self.tool.cfg[0]
        config.write_text("# external edit\n")
        with self.assertRaises(ValueError):
            self.tool.save(
                dict(stamp=snap["stamp"], changes={snap["items"][0]["id"]: [False] * 6})
            )
        self.assertEqual(config.read_text(), "# external edit\n")


if __name__ == "__main__":
    unittest.main()
