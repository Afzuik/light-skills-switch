"""Local per-agent skill preferences. No network access."""

import hashlib, json, os, re, sys, tempfile, tomllib
from pathlib import Path
import fcntl
from collections import Counter
from contextlib import ExitStack

BEGIN = "# BEGIN Codex Skill Switches v1"
END = "# END Codex Skill Switches v1"


def load(raw):
    return tomllib.loads(raw.decode("utf-8"))


def rules(data):
    return data.get("skills", {}).get("config", [])


sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import yaml  # noqa: E402


def metadata(text):
    try:
        obj = yaml.safe_load(text)
        return obj if isinstance(obj, dict) else {}
    except (yaml.YAMLError, ValueError, RecursionError):
        return {}


def descriptions(folder, content):
    header = (
        metadata(content.split("\n---", 1)[0][4:])
        if content.startswith("---\n")
        else {}
    )
    ui = {}
    file = folder / "agents/openai.yaml"
    if file.is_file() and not file.is_symlink():
        try:
            with file.open("rb") as f:
                ui = metadata(f.read(32768).decode("utf-8-sig", errors="ignore")).get(
                    "interface", {}
                )
        except OSError:
            pass
    if not isinstance(ui, dict):
        ui = {}
    meta = header.get("metadata", {})
    if not isinstance(meta, dict):
        meta = {}

    def clean(s):
        return " ".join(s.split())[:1800] if isinstance(s, str) else ""

    def chinese(s):
        return bool(re.search("[\u3400-\u9fff]", s))

    title = clean(ui.get("display_name"))
    candidates = [
        clean(v)
        for v in [
            ui.get("short_description"),
            meta.get("short-description"),
            header.get("description"),
        ]
    ]
    brief = next((s for s in candidates if chinese(s)), "")
    original = next((s for s in candidates if s), "")
    return dict(
        title=title if chinese(title) else "",
        brief=brief,
        original=original,
        detail=clean(header.get("description")),
    )


BUILTINS = {
    "create-statusline": ("终端状态栏", "在 Codex 命令行底部显示自定义状态信息。"),
    "imagegen": (
        "图片生成与编辑",
        "根据文字生成图片，或修改已有图片的内容、背景和风格。",
    ),
    "match-settings-to-the-task": (
        "任务设置",
        "根据任务需求，调整 Codex 的推理深度、响应速度和并行设置。",
    ),
    "openai-docs": (
        "OpenAI 文档",
        "查询官方文档，解答 Codex、ChatGPT 和 API 的使用问题。",
    ),
    "review-agent": ("代码审查", "只读检查代码改动，找出可复现的缺陷并给出修复建议。"),
    "skill-creator": ("技能创建", "创建或更新技能，编写使用说明并检查目录和文件格式。"),
    "skill-installer": ("技能安装", "从精选目录或 GitHub 仓库安装 Codex 技能。"),
}

SLUGS = ["codex", "kimi-code", "antigravity", "deepseek", "zcode", "claude"]
CLAUDE = 5


def read_claude(raw):
    def distinct(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("重复字段")
            result[key] = value
        return result

    try:
        data = (
            json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct)
            if raw.strip()
            else {}
        )
        if not isinstance(data, dict) or not isinstance(
            data.get("skillOverrides", {}), dict
        ):
            raise ValueError()
        return data
    except (ValueError, RecursionError):
        return None


def archive(row, destination):
    import zipfile

    root = Path(row["path"]).parent
    if not (root / "SKILL.md").is_file() or (root / "SKILL.md").is_symlink():
        raise ValueError("未找到可打包的 SKILL.md。")
    target = Path(destination)
    if (
        target.exists()
        or target.is_symlink()
        or target.suffix != ".zip"
        or target.resolve().is_relative_to(root)
    ):
        raise ValueError("导出位置不可用。")

    def ignore(f):
        return (
            f.name.startswith(".")
            or f.name
            in {
                "__pycache__",
                "node_modules",
                "venv",
                "target",
                "credentials.json",
                "secrets.json",
                "id_rsa",
                "id_ed25519",
            }
            or f.suffix.lower() in {".pem", ".key", ".p12", ".pfx", ".pyc", ".env"}
            or f.is_symlink()
        )

    total = 0
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as out:
        for base, dirs, files in os.walk(root):
            base = Path(base)
            dirs[:] = [d for d in dirs if not ignore(base / d)]
            for name in sorted(files):
                f = base / name
                if ignore(f) or not f.is_file():
                    continue
                total += f.stat().st_size
                if total > 100 * 1024 * 1024:
                    raise ValueError("技能内容超过 100 MB，无法直接打包。")
                out.write(f, Path(row["folder"]).name + "/" + str(f.relative_to(root)))
    return {"exported": True}


def scan(root, flat=False):
    found = {}

    def visit(folder, parents):
        target = folder.resolve()
        if target in parents:
            return
        md = folder / "SKILL.md"
        if folder != root and md.is_file():
            with md.open("rb") as f:
                content = (
                    f.read(16384)
                    .decode("utf-8-sig", errors="ignore")
                    .replace("\r\n", "\n")
                )
            name = folder.name
            if content.startswith("---\n"):
                match = re.search(
                    r"(?m)^name:[ \t]*([^\n]+)", content.split("\n---", 1)[0]
                )
                if match:
                    name = match.group(1).split(" #", 1)[0].strip().strip("\"'")
            path = str(md.resolve())
            found[str(folder)] = dict(
                path=path,
                name=name,
                folder=str(folder.relative_to(root)),
                **descriptions(folder, content),
            )
            return
        for child in sorted(folder.iterdir()):
            if (
                not child.name.startswith(".")
                and child.is_dir()
                and (not child.is_symlink() or (child / "SKILL.md").is_file())
            ):
                visit(child, parents | {target})

    if root.is_dir():
        visit(root, set())
        if flat:
            for f in sorted(root.iterdir()):
                if (
                    f.name.startswith(".")
                    or f.name.lower() == "skill.md"
                    or f.suffix.lower() != ".md"
                    or not f.is_file()
                ):
                    continue
                with f.open("rb") as fd:
                    text = (
                        fd.read(32768)
                        .decode("utf-8-sig", errors="replace")
                        .replace("\r\n", "\n")
                    )
                if not text.startswith("---\n"):
                    continue
                header = metadata(text[4:].split("\n---", 1)[0])
                if not isinstance(header.get("description"), str):
                    continue
                name = header.get("name") or f.stem
                if not isinstance(name, str):
                    continue
                found[str(f)] = dict(
                    path=str(f.resolve()),
                    name=name,
                    folder=f.name,
                    flat=True,
                    **descriptions(root, text),
                )
    return sorted(found.values(), key=lambda x: x["folder"].casefold())


def read_config(p):
    return p.read_bytes() if p.exists() else b""


def block(states):
    if not states:
        return ""
    out = [BEGIN]
    for path, value in sorted(states.items()):
        out += [
            "[[skills.config]]",
            "path = " + json.dumps(path, ensure_ascii=False),
            "enabled = " + str(value).lower(),
        ]
    return "\n".join(out + [END, ""])


def update(raw, changes):
    text = raw.decode()
    options = {}
    base = text
    if BEGIN in text or END in text:
        # Preserve previous choices even for temporarily uninstalled skills.
        if text.count(BEGIN) != 1 or text.count(END) != 1:
            raise ValueError("配置中的开关区块不完整，请检查 config.toml。")
        prefix, _, tail = text.partition(BEGIN)
        inside, end, after = tail.partition(END)
        if not end or not prefix.endswith(("\n", "\r")) and prefix:
            raise ValueError("无法安全识别开关区块。")
        segment = BEGIN + inside + END + "\n"
        options = {r["path"]: r["enabled"] for r in rules(tomllib.loads(segment))}
        if block(options) != segment or (after and not after.startswith("\n")):
            raise ValueError("开关区块曾被手动编辑，请先核对 config.toml。")
        base = prefix + after.removeprefix("\n")
    options.update(changes)
    if base and not base.endswith("\n"):
        base += "\n"
    result = (base + block(options)).encode()
    expected = load(base.encode())
    expected.setdefault("skills", {}).setdefault("config", []).extend(
        rules(tomllib.loads(block(options)))
    )
    if load(result) != expected:
        raise ValueError("无法保持原有配置，已取消保存。")
    return result


# The order matches the five columns in the app.
class Switches:
    def __init__(self, home):
        self.home = home
        self.shared = home / ".agents/skills"
        self.library = home / ".agents/skill-switch/library"

        def env(key, default):
            return Path(os.environ.get(key) or home / default).expanduser().absolute()

        self.roots = [
            env("CODEX_HOME", ".codex") / "skills",
            env("KIMI_CODE_HOME", ".kimi-code") / "skills",
            home / ".gemini/config/skills",
            env("DSH_HOME", ".dsh") / "skills",
            home / ".zcode/skills",
            env("CLAUDE_CONFIG_DIR", ".claude") / "skills",
        ]
        self.claude = self.roots[CLAUDE].parent / "settings.json"
        self.off = [self.library.parent / "disabled" / key for key in SLUGS]
        self.cfg = [r.parent / "config.toml" for r in self.roots[:2]]

    def allowed(self, index, row, path, alt=None):
        enabled = True
        for rule in rules(self.conf[index]):
            if rule.get("name") == row["name"] or rule.get("path") in (
                str(path),
                str(alt or path),
            ):
                enabled = rule["enabled"]
        return enabled

    def snapshot(self):
        self.raw = [read_config(p) for p in self.cfg]
        self.conf = [load(b) for b in self.raw]
        raw = read_config(self.claude)
        self.claudeRaw = raw
        self.settings = read_claude(raw)
        overrides = (self.settings or {}).get("skillOverrides", {})
        rows = []
        for source in (self.shared, self.library):
            for row in scan(source):
                split = source == self.library
                rel = row["folder"]
                src = source / rel
                dst = self.library / rel
                row.update(split=split, id=("L/" if split else "S/") + rel, issue="")
                status = []
                for i, root in enumerate(self.roots):
                    link = root / rel
                    if i == CLAUDE:
                        ok = link.is_symlink() and os.readlink(link) == str(src)
                        row["claudeLink"] = ok
                        if os.path.lexists(link) and not ok:
                            row["claudeIssue"] = (
                                "Claude 已有同名目录或其他链接，未覆盖。"
                            )
                        if rel.casefold() == "synced":
                            row["claudeIssue"] = "synced 是 Claude 的账号同步目录。"
                        status.append(ok and overrides.get(row["name"]) != "off")
                        continue
                    owned = link.is_symlink() and os.readlink(link) == str(dst)
                    if os.path.lexists(link) and not (split and owned):
                        row["issue"] = (
                            "专属目录已存在同名条目，无法安全分配。请先核对 "
                            + str(link)
                        )
                    if split:
                        flag = owned
                        if i < 2:
                            flag = flag and self.allowed(
                                i, row, link / "SKILL.md", row["path"]
                            )
                    else:
                        flag = self.allowed(i, row, row["path"]) if i < 2 else True
                    status.append(flag)
                if split and os.path.lexists(self.shared / rel):
                    row["issue"] = "共享目录已有同名条目，无法恢复。"
                if "/" in rel or src.is_symlink() or (src / "SKILL.md").is_symlink():
                    row["issue"] = (
                        "仅支持顶层独立的技能文件夹。此条目为嵌套目录或链接。"
                    )
                row["enabled"] = status
                rows.append(row)
        counts = Counter(r["name"].casefold() for r in rows)
        for row in rows:
            if counts[row["name"].casefold()] > 1:
                row["issue"] = "技能名称重复，请先处理重名。"
        # Shared links appear in the shared list only. Private entries retain their owner.
        seen_shared = {r["path"] for r in rows}
        for row in rows:
            row.update(origin="shared", owner=-1, parked=False)
        for owner, personal in enumerate(self.roots):
            seen = set(seen_shared)
            roots = [("personal", personal, False)]
            if owner == 0:
                roots.insert(0, ("builtin", personal / ".system", False))
            if 2 <= owner < CLAUDE:
                roots.append(("personal", self.off[owner], True))
            for origin, root, parked in roots:
                for row in scan(root, flat=owner in (1, 3)):
                    rel = row["folder"]
                    if owner == CLAUDE and rel.split("/")[0].casefold() == "synced":
                        continue
                    src = root / rel
                    if row["path"] in seen and not parked:
                        continue
                    seen.add(row["path"])
                    entry = src if row.get("flat") else src / "SKILL.md"
                    enabled = [False] * len(self.roots)
                    enabled[owner] = (
                        self.allowed(owner, row, entry, row["path"])
                        if owner < 2
                        else not parked
                    )
                    if owner == CLAUDE:
                        enabled[owner] = overrides.get(row["name"]) != "off"
                        if "/" in rel:
                            row["claudeIssue"] = "Claude 仅管理顶层个人技能。"
                    prefix = "" if owner == 0 else SLUGS[owner] + "/"
                    row.update(
                        origin=origin,
                        owner=owner,
                        id=prefix + origin + "/" + rel,
                        split=False,
                        issue="",
                        entry=str(entry),
                        enabled=enabled,
                        parked=parked,
                    )
                    if 2 <= owner < CLAUDE:
                        other = (personal if parked else self.off[owner]) / rel
                        if os.path.lexists(other):
                            row["issue"] = (
                                "启用和停用目录中存在同名条目，未覆盖任何文件。请检查 "
                                + str(other)
                            )
                            if parked:
                                row["id"] = "conflict/" + row["id"]
                        elif "/" in rel:
                            row["issue"] = (
                                "嵌套技能仅供查看，避免单独移动时破坏所属技能包。"
                            )
                        elif src.is_symlink() and not os.path.isabs(os.readlink(src)):
                            row["issue"] = (
                                "相对路径链接仅供查看，移动后可能无法找到原文件。"
                            )
                        elif (
                            not row.get("flat")
                            and not src.is_symlink()
                            and entry.is_symlink()
                        ):
                            row["issue"] = "入口文件是链接，为保留相对路径仅供查看。"
                    if origin == "builtin" and row["name"] in BUILTINS:
                        title, brief = BUILTINS[row["name"]]
                        row.update(
                            title=row["title"] or title, brief=row["brief"] or brief
                        )
                    rows.append(row)
        claude_names = Counter(
            r["name"].casefold() for r in rows if r["owner"] == CLAUDE
        )
        for r in rows:
            if r["owner"] not in (-1, CLAUDE):
                continue
            r["claudeMode"] = (
                overrides.get(r["name"], "on")
                if isinstance(overrides.get(r["name"], "on"), str)
                else "on"
            )
            if self.settings is None:
                r["claudeIssue"] = (
                    "Claude 的 settings.json 不能安全解析，已暂停 Claude 开关。"
                )
            elif claude_names[r["name"].casefold()] > (
                1 if r["owner"] == CLAUDE else 0
            ):
                r["claudeIssue"] = "Claude 中另有同名个人技能，请先处理重名。"
        rows.sort(
            key=lambda r: (
                r["owner"],
                ["shared", "personal", "builtin"].index(r["origin"]),
                r["folder"].casefold(),
            )
        )
        stamp = hashlib.sha256(
            b"\x00".join(self.raw + [raw]) + json.dumps(rows, sort_keys=True).encode()
        ).hexdigest()
        return dict(stamp=stamp, items=rows, roots=[str(p) for p in self.roots])

    def save(self, req):
        lockdir = self.library.parent
        lockdir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (lockdir / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self.commit(req)

    def commit(self, req):
        snap = self.snapshot()
        if req["stamp"] != snap["stamp"]:
            raise ValueError("技能或配置已被修改，请刷新后再试。")
        byid = {r["id"]: r for r in snap["items"]}
        changes = req["changes"]
        actions = []
        edits = [{}, {}]
        claudeEdits = {}

        def checkdir(root):
            if root.is_symlink() or root.resolve() != root:
                raise ValueError(
                    "目录存在重定向，为防止影响其他软件，未做更改。请检查 " + str(root)
                )

        for key, bits in changes.items():
            row = byid[key]
            if row["issue"]:
                raise ValueError(row["issue"])
            if (
                not isinstance(bits, list)
                or len(bits) != len(self.roots)
                or any(type(b) != bool for b in bits)
            ):
                raise ValueError("无效的开关组合。")
            if bits[CLAUDE] != row["enabled"][CLAUDE] and row.get("claudeIssue"):
                raise ValueError(row["claudeIssue"])
            if row["origin"] != "shared":
                owner = row["owner"]
                if any(
                    bits[j] != row["enabled"][j]
                    for j in range(len(self.roots))
                    if j != owner
                ):
                    raise ValueError("专属技能只能由所属软件管理。")
                if bits[owner] == row["enabled"][owner]:
                    continue
                if owner == CLAUDE:
                    claudeEdits[row["name"]] = "on" if bits[owner] else "off"
                elif owner < 2:
                    for path in {row["entry"], row["path"]}:
                        edits[owner][path] = bits[owner]
                else:
                    if req.get("allowMove") is not True:
                        raise ValueError("请先确认技能位置变更。")
                    for root in (self.roots[owner], self.off[owner]):
                        checkdir(root)
                    if self.roots.count(self.roots[owner]) > 1 or self.roots[owner] in (
                        self.library,
                        self.shared,
                    ):
                        raise ValueError("软件的技能目录重叠，无法独立控制。")
                    rel = row["folder"]
                    live = self.roots[owner] / rel
                    off = self.off[owner] / rel
                    a, b = (off, live) if row["parked"] else (live, off)
                    actions.append(("move", a, b))
                continue
            rel = row["folder"]
            shared = self.shared / rel
            stored = self.library / rel
            split = not all(bits[2:CLAUDE])
            if split or row["split"]:
                for root in [self.shared, self.library, *self.roots[:CLAUDE]]:
                    checkdir(root)
                if (
                    len(set(self.roots + [self.shared, self.library]))
                    != len(self.roots) + 2
                ):
                    raise ValueError("软件的技能目录重叠，无法独立控制。")
            if split != row["split"]:
                if req.get("allowMove") != True:
                    raise ValueError("请先确认目录调整。")
                if split:
                    actions.append(("move", shared, stored))
            for i, root in enumerate(self.roots):
                link = root / rel
                if i == CLAUDE:
                    oldtarget = stored if row["split"] else shared
                    newtarget = stored if split else shared
                    linked = row.get("claudeLink", False)
                    changed = bits[i] != row["enabled"][i]
                    if (
                        linked
                        and oldtarget != newtarget
                        or (changed and bits[i] and not linked)
                    ):
                        checkdir(root)
                        if root in [self.shared, self.library, *self.roots[:CLAUDE]]:
                            raise ValueError("Claude 的技能目录与其他软件重叠。")
                        if linked:
                            actions.append(("unlink", link, oldtarget))
                        actions.append(("link", link, newtarget))
                    if changed and (not bits[i] or row["claudeMode"] == "off"):
                        claudeEdits[row["name"]] = "on" if bits[i] else "off"
                    continue
                have = (
                    row["split"]
                    and link.is_symlink()
                    and os.readlink(link) == str(stored)
                )
                want = split and bits[i]
                if have != want:
                    actions.append(("link" if want else "unlink", link, stored))
                if i < 2:
                    if not split:
                        path = shared / "SKILL.md"
                        if self.allowed(i, row, path) != bits[i]:
                            edits[i][str(path)] = bits[i]
                    elif want:
                        for path in (link / "SKILL.md", stored / "SKILL.md"):
                            if not self.allowed(i, row, path):
                                edits[i][str(path)] = True
            if not split and row["split"]:
                actions.append(("move", stored, shared))
        configs = []
        for i, options in enumerate(edits):
            if options:
                src = self.cfg[i].resolve()
                raw = self.raw[i]
                configs.append((src, raw, update(raw, options)))
        if claudeEdits:
            if self.settings is None:
                raise ValueError("无法解析 Claude 配置，未修改。")
            self.settings.setdefault("skillOverrides", {}).update(claudeEdits)
            encoded = (
                json.dumps(self.settings, ensure_ascii=False, indent=2, allow_nan=False)
                + chr(10)
            ).encode()
            configs.append((self.claude.resolve(), self.claudeRaw, encoded))
        with ExitStack() as rollback:
            for op, a, b in actions:
                if op == "move":
                    move(a, b)
                    rollback.callback(move, b, a)
                elif op == "link":
                    link_to(a, b)
                    rollback.callback(unlink, a, b)
                else:
                    unlink(a, b)
                    rollback.callback(link_to, a, b)
            for p, old, new in configs:
                existed = p.exists()
                if old:
                    write(p.with_name(p.name + ".skill-switch.bak"), old)
                replace(p, old, new)
                rollback.callback(replace, p, new, old if existed else None)
            result = self.snapshot()
            after = {(r["owner"], r["origin"], r["folder"]): r for r in result["items"]}
            for k, bits in changes.items():
                r = after[byid[k]["owner"], byid[k]["origin"], byid[k]["folder"]]
                if r["enabled"] != bits or r["issue"]:
                    raise ValueError("保存后核验失败，已请求回滚。")
            rollback.pop_all()
            return result


def move(a, b):
    if os.path.lexists(b) or not (
        (a / "SKILL.md").is_file() or (a.is_file() and a.suffix.lower() == ".md")
    ):
        raise ValueError("目录已变化，未覆盖 " + str(b))
    b.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # macOS RENAME_EXCL atomically refuses to replace an existing directory.
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renamex_np(os.fsencode(a), os.fsencode(b), 4) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(a))


def link_to(link, target):
    link.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    link.symlink_to(target, target_is_directory=True)


def unlink(link, target):
    if not link.is_symlink() or os.readlink(link) != str(target):
        raise ValueError("非本工具创建的链接，未删除 " + str(link))
    link.unlink()


def replace(p, old, new):
    if read_config(p) != old:
        raise ValueError("文件已被其他程序修改，未覆盖 " + str(p))
    if new is None:
        p.unlink()
    else:
        write(p, new, old)


def write(p, data, expected=None):
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            if expected is not None and read_config(p) != expected:
                raise ValueError("配置已更新，请刷新后再保存。")
            os.replace(tmp_path, p)
        finally:
            tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        tool = Switches(Path.home())
        req = json.load(sys.stdin)
        if req.get("exportID"):
            snap = tool.snapshot()
            row = next(
                (
                    x
                    for x in snap["items"]
                    if x["id"] == req["exportID"] and x["owner"] in (-1, CLAUDE)
                ),
                None,
            )
            if not row or req["stamp"] != snap["stamp"]:
                raise ValueError("技能列表已变化，请刷新后再导出。")
            data = archive(row, req["destination"])
        else:
            data = tool.save(req) if "changes" in req else tool.snapshot()
        print(json.dumps(data, ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
