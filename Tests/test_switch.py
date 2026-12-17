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
        folder = self.skill(t.shared, "example")
        inode = folder.stat().st_ino
        original = (folder / "SKILL.md").read_bytes()
        self.assertEqual(
            self.tool.snapshot()["items"][0]["enabled"], [True] * 5 + [False]
        )
        self.apply([True] * 6, False)
        t.claude.write_text('{"theme":"dark","skillOverrides":{"other":"name-only"}}')
        patterns = list(itertools.product([True, False], repeat=6))
        random.Random(31).shuffle(patterns)
        for flags in patterns:
            with self.subTest(flags=flags):
                result = self.apply(flags, False)
                self.assertEqual(result["items"][0]["enabled"], list(flags))
                root = t.shared
                self.assertEqual(folder.stat().st_ino, inode)
                self.assertEqual((folder / "SKILL.md").read_bytes(), original)
                self.assertFalse(t.library.exists())
                self.assertEqual((t.roots[3] / "example").exists(), not flags[3])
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
                self.assertEqual(row["parked"], not value and row["owner"] == 3)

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

    def test_legacy_restore(self):
        t = self.tool
        source = self.skill(t.library, "example")
        for i in (0, 2, 3, 5):
            backend.link_to(t.roots[i] / "example", source)
        t.claude.write_text('{"skillOverrides":{"example":"off"}}')
        flags = [True, False, True, True, False, False]
        self.assertEqual(t.snapshot()["items"][0]["enabled"], flags)
        with self.assertRaises(ValueError):
            self.apply(flags, False)
        with patch.object(backend, "move", side_effect=OSError("failure")):
            with self.assertRaises(OSError):
                self.apply(flags)
        self.assertFalse(t.manifests[4].exists())
        self.assertFalse(t.cfg[1].exists())
        self.assertTrue(source.is_dir())
        self.assertEqual((t.roots[5] / "example").resolve(), source)
        self.assertEqual(t.snapshot()["items"][0]["enabled"], flags)
        result = self.apply(flags)
        self.assertEqual(result["items"][0]["id"], "S/example")
        self.assertEqual(result["items"][0]["enabled"], flags)
        self.assertEqual((t.roots[5] / "example").resolve(), t.shared / "example")
        self.assertFalse(source.exists())
        for root in t.roots[:5]:
            self.assertFalse(os.path.lexists(root / "example"))

    def test_restore_without_deepseek(self):
        t = self.tool
        self.skill(t.library, "example")
        result = self.apply([False] * 6)
        self.assertEqual(result["items"][0]["enabled"], [False] * 6)
        self.assertTrue((t.shared / "example/SKILL.md").exists())
        self.assertTrue(
            backend.is_mask(t.roots[3] / "example", backend.mask_data("example"))
        )

    def test_native_settings(self):
        t = self.tool
        folder = self.skill(t.shared, "example")
        entry = folder / "SKILL.md"
        entry.write_text(entry.read_text().replace("name: example", "name: alias"))
        ag, z = t.manifests.values()
        for path in (ag, z):
            path.parent.mkdir(parents=True)
        ag.write_text('{"entries":[{"path":"other"}],"exclude":["keep"]}')
        z.write_text(
            json.dumps({"mcp": {"unrelated": 1}, "skills": {str(entry): {"x": 2}}})
        )
        self.apply([True, True, False, False, False, False], False)
        self.assertEqual(json.loads(ag.read_bytes())["exclude"], ["keep", "example"])
        self.assertEqual(
            json.loads(z.read_bytes())["skills"][str(entry)], {"enable": False, "x": 2}
        )
        self.assertTrue(
            backend.is_mask(t.roots[3] / "example", backend.mask_data("alias"))
        )
        self.apply([True] * 5 + [False], False)
        self.assertEqual(
            json.loads(ag.read_bytes()),
            {"entries": [{"path": "other"}], "exclude": ["keep"]},
        )
        self.assertEqual(
            json.loads(z.read_bytes()),
            {"mcp": {"unrelated": 1}, "skills": {str(entry): {"x": 2}}},
        )
        self.assertFalse((t.roots[3] / "example").exists())

    def test_invalid_native_config_isolated(self):
        t = self.tool
        self.skill(t.shared, "example")
        for i, raw in [(2, '{"exclude":"x"}'), (4, '{"skills":{},"skills":{}}')]:
            file = t.manifests[i]
            file.parent.mkdir(parents=True)
            file.write_text(raw)
            row = t.snapshot()["items"][0]
            self.assertTrue(row["problems"][i])
            bits = row["enabled"]
            bits[i] = True
            with self.assertRaises(ValueError):
                self.apply(bits)
            bits[i] = False
            bits[0] = not bits[0]
            self.apply(bits, False)
            self.assertEqual(file.read_text(), raw)

    def test_no_mask_overwrites(self):
        t = self.tool
        self.skill(t.shared, "example")
        original = self.skill(t.roots[3], "example") / "SKILL.md"
        snap = t.snapshot()
        row = snap["items"][0]
        self.assertTrue(row["problems"][3])
        flags = row["enabled"]
        flags[3] = False
        with self.assertRaises(ValueError):
            t.save(dict(stamp=snap["stamp"], changes={row["id"]: flags}))
        flags[3] = True
        flags[4] = False
        t.save(dict(stamp=snap["stamp"], changes={row["id"]: flags}))
        self.assertTrue(original.read_text().endswith("Example"))

    def test_edited_mask_preserved(self):
        t = self.tool
        self.skill(t.shared, "example")
        self.apply([True, True, True, False, True, False], False)
        folder = t.roots[3] / "example"
        extra = folder / "manual.txt"
        extra.write_text("keep")
        with self.assertRaises(ValueError):
            backend.remove_mask(folder, backend.mask_data("example"))
        self.assertEqual(extra.read_text(), "keep")
        self.assertTrue(t.snapshot()["items"][0]["problems"][3])
        self.assertTrue((folder / "SKILL.md").is_file())

    def test_existing_native_rules(self):
        t = self.tool
        folder = self.skill(t.shared, "example")
        for path in t.manifests.values():
            path.parent.mkdir(parents=True)
        t.manifests[2].write_text('{"exclude":["example","other"]}')
        t.manifests[4].write_text(
            json.dumps({"skills": {str(folder / "SKILL.md"): {"enable": False}}})
        )
        snap = t.snapshot()
        self.assertEqual(
            snap["items"][0]["enabled"], [True, True, False, True, False, False]
        )
        t.manifests[4].write_text("{}")
        with self.assertRaises(ValueError):
            t.save(dict(stamp=snap["stamp"], changes={"S/example": [True] * 6}))
        self.assertEqual(t.manifests[4].read_text(), "{}")

    def test_rollback_config_failure(self):
        t = self.tool
        folder = self.skill(t.shared, "example")
        real = backend.replace

        def fail_zcode(path, *args):
            if path == t.manifests[4]:
                raise OSError("simulated failure")
            return real(path, *args)

        with patch.object(backend, "replace", side_effect=fail_zcode):
            with self.assertRaises(OSError):
                self.apply([False] * 6, False)
        self.assertTrue((folder / "SKILL.md").is_file())
        self.assertFalse((t.roots[3] / "example").exists())
        self.assertFalse(any(p.exists() for p in [*t.cfg, *t.manifests.values()]))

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
