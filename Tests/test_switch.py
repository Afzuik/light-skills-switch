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
                    "DSH_BUNDLED_SKILL_DIR",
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

    def change(self, ids, value, plugins=False):
        snap = self.tool.snapshot()
        changes = {}
        for row in snap["items"]:
            if row["id"] in ids:
                flags = row["enabled"].copy()
                flags[row["owner"]] = value
                changes[row["id"]] = flags
        self.assertEqual(set(changes), set(ids))
        return self.tool.save(
            dict(stamp=snap["stamp"], changes=changes, allowPlugins=plugins)
        )

    def test_zcode_plugin_group(self):
        base = self.home / ".zcode/cli/plugins"
        market = "zcode-plugins-official"
        root = base / "cache" / market / "pdf"
        for version in ("0.2.1", "0.2.11"):
            plugin = root / version
            (plugin / ".zcode-plugin").mkdir(parents=True)
            (plugin / ".zcode-plugin/plugin.json").write_text(
                '{"name":"pdf","skills":"./skills"}'
            )
            parent = self.skill(plugin / "skills", "read")
            self.skill(parent / "examples", "not-a-skill")
            self.skill(plugin / "skills", "write")
        index = base / "marketplaces" / market
        index.mkdir(parents=True)
        (index / "marketplace.json").write_text(
            '{"plugins":[{"name":"pdf","version":"0.2.11"}]}'
        )
        config = self.tool.manifests[4]
        config.write_text(
            '{"mcp":{"keep":true},"plugins":{"enabledPlugins":{"other":false}}}'
        )
        rows = self.tool.snapshot()["items"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all("/0.2.11/" in r["path"] and r["enabled"][4] for r in rows))
        ids = [r["id"] for r in rows]
        with self.assertRaises(ValueError):
            self.change(ids, False)
        with self.assertRaises(ValueError):
            self.change(ids[:1], False, True)
        result = self.change(ids, False, True)
        self.assertTrue(all(not r["enabled"][4] for r in result["items"]))
        data = json.loads(config.read_text())
        self.assertEqual(
            data["plugins"]["enabledPlugins"], {"other": False, "pdf@" + market: False}
        )
        self.assertTrue(data["mcp"]["keep"])
        self.change(ids, True, True)

    def test_antigravity_sources(self):
        ag = self.home / ".gemini"
        root = ag / "antigravity/builtin"
        file = self.skill(root / "skills", "one") / "SKILL.md"
        original = file.read_bytes()
        self.skill(root / "contrib/skills", "one")
        self.skill(ag / "skills", "legacy")
        self.skill(ag / "config/plugins/demo/skills", "two")
        rows = self.tool.snapshot()["items"]
        self.assertEqual(len(rows), 3)
        ids = [r["id"] for r in rows if r["origin"] != "personal"]
        self.assertTrue(next(r for r in rows if r["name"] == "legacy")["issue"])
        self.change(ids, False)
        self.assertEqual(
            set(json.loads((ag / "config/skills.json").read_text())["exclude"]),
            {"one", "two"},
        )
        self.change(ids, True)
        self.assertEqual(file.read_bytes(), original)

    def test_kimi_managed_and_extra(self):
        t = self.tool
        home = t.roots[1].parent
        plugin = home / "plugins/managed/demo"
        self.skill(plugin / "custom", "example")
        self.skill(self.home / "extra", "second")
        (plugin / "kimi.plugin.json").write_text('{"id":"demo","skills":["./custom"]}')
        t.cfg[1].write_text(
            'extra_skill_dirs=["~/extra"]\n[[skills.config]]\nname="demo:example"\nenabled=false\n'
        )
        rows = t.snapshot()["items"]
        self.assertEqual(len(rows), 2)
        self.assertFalse(next(r for r in rows if r["origin"] == "plugin")["enabled"][1])
        self.change([r["id"] for r in rows], True)
        self.change([r["id"] for r in rows], False)
        self.assertTrue((plugin / "custom/example/SKILL.md").exists())

    def test_claude_command_and_plugin(self):
        t = self.tool
        home = t.claude.parent
        (home / "commands").mkdir(parents=True)
        (home / "commands/hello.md").write_text("Say hello")
        root = home / "plugins/cache/market/demo/1"
        self.skill(root / "skills", "review")
        (home / "plugins/installed_plugins.json").write_text(
            json.dumps(
                {
                    "plugins": {
                        "demo@market": [{"scope": "user", "installPath": str(root)}]
                    }
                }
            )
        )
        rows = t.snapshot()["items"]
        self.assertEqual(len(rows), 2)
        self.change([r["id"] for r in rows], False)
        self.assertEqual(
            json.loads(t.claude.read_text())["skillOverrides"],
            {"hello": "off", "demo:review": "off"},
        )

    def test_builtin_presets_separate(self):
        t = self.tool
        self.assertFalse(t.snapshot()["items"])
        t.presets = True
        rows = t.snapshot()["items"]
        self.assertTrue(all(not r["path"] and r["origin"] == "preset" for r in rows))
        ids = [r["id"] for r in rows if r["name"] in ("debug", "mcp-config")]
        self.assertEqual(len(ids), 2)
        self.change(ids, False)
        self.assertEqual(
            backend.rules(backend.load(t.cfg[1].read_bytes())),
            [{"name": "mcp-config", "enabled": False}],
        )
        self.assertEqual(
            json.loads(t.claude.read_text())["skillOverrides"], {"debug": "off"}
        )
        self.change(ids, True)
        self.assertFalse(t.shared.exists())

    def test_dsh_bundled(self):
        t = self.tool
        root = self.home / "Applications/DeepSeek Harness.app/Contents/Resources/skills"
        source = self.skill(root, "alpha")
        rows = t.snapshot()["items"]
        ids = [rows[0]["id"]]
        self.assertEqual(rows[0]["origin"], "builtin")
        self.assertEqual(len(self.change(ids, False)["items"]), 1)
        self.assertTrue(
            backend.is_mask(t.roots[3] / "alpha", backend.mask_data("alpha"))
        )
        self.change(ids, True)
        self.assertFalse((t.roots[3] / "alpha").exists())
        self.assertTrue((source / "SKILL.md").exists())

    def test_invalid_kimi_isolated(self):
        t = self.tool
        t.cfg[1].parent.mkdir(parents=True)
        t.cfg[1].write_text("malformed TOML")
        self.skill(t.shared, "demo")
        row = t.snapshot()["items"][0]
        self.assertTrue(row["problems"][1])
        self.apply([True, True, True, True, False, False], False)
        self.assertEqual(t.cfg[1].read_text(), "malformed TOML")

    def test_export(self):
        folder = self.skill(self.tool.roots[5], "local")
        self.skill(self.tool.roots[5] / "synced", "synced-example")
        (folder / ".env").write_text("test")
        (folder / "alias").symlink_to(folder / "helper.md")
        entries = self.tool.snapshot()["items"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[1]["origin"], "sync")
        self.assertTrue(entries[1]["issue"])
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
