"""Run the distributed backend from a copied .app with no shell tools on PATH."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

app = Path(sys.argv[1]).resolve()
helper = app / "Contents/MacOS/SkillBackend"
for cpu in sys.argv[2:] or [os.uname().machine]:
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory).resolve()
        skill = home / ".agents/skills/example"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: example\ndescription: 测试技能\n---\nBody"
        )

        def request(**kwargs):
            result = subprocess.run(
                ["/usr/bin/arch", "-" + cpu, str(helper)],
                env={"HOME": str(home), "PATH": "/nonexistent"},
                input=json.dumps(kwargs).encode(),
                capture_output=True,
                cwd=home,
                check=True,
            )
            data = json.loads(result.stdout)
            assert "error" not in data, data
            return data

        state = request()
        assert state["items"][0]["brief"] == "测试技能"
        for bits in [[False, False, False, False, False, True], [True] * 6]:
            item = state["items"][0]
            state = request(
                stamp=state["stamp"], changes={item["id"]: bits}, allowMove=False
            )
            assert state["items"][0]["enabled"] == bits
            assert (skill / "SKILL.md").is_file()
            assert not (home / ".agents/skill-switch/library").exists()
        dest = home / "export.zip"
        request(
            stamp=state["stamp"],
            exportID=state["items"][0]["id"],
            destination=str(dest),
        )
        with zipfile.ZipFile(dest) as archive:
            assert archive.read("example/SKILL.md") == (skill / "SKILL.md").read_bytes()
        print(cpu, "scan, save, disable in place, re-enable and export passed")
