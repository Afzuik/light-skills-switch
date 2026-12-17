"""Discover harness-specific sources without executing plugins or application code."""

import json
import os
import re
from pathlib import Path

KIMI, AG, DSH, ZCODE, CLAUDE = range(1, 6)
# Name-based configuration targets from the product manuals. These are never
# counted as files discovered on this computer.
PRESETS = {
    KIMI: {
        "mcp-config": "配置 MCP 服务和登录方式。",
        "custom-theme": "调整终端界面的配色主题。",
        "update-config": "查看或修改 Kimi Code 的模型、权限和界面配置。",
        "check-kimi-code-docs": "查询 Kimi Code 用法和常见故障。",
        "import-from-cc-codex": "从 Claude Code 或 Codex 导入配置和技能。",
        "sub-skill": "检查并整理子技能。需要客户端支持相应实验功能。",
    },
    CLAUDE: {
        "doctor": "检查本地 Claude Code 的安装和配置。",
        "code-review": "检查代码变更并指出潜在问题。",
        "batch": "将大规模代码变更拆成可并行处理的任务。",
        "debug": "检查会话日志并排查运行故障。",
        "loop": "按指定间隔重复执行任务。",
        "claude-api": "使用 Claude API 或 Anthropic SDK 开发应用。",
        "run": "启动并操作正在开发的应用。",
        "verify": "在运行中的应用里核实修改效果。",
    },
}

# Short local summaries for commonly bundled skills that have English-only metadata.
SUMMARIES = {
    AG: {
        "agy-customizations": "配置 Antigravity 的技能、规则和扩展。",
        "antigravity_guide": "查询 Antigravity 使用方法和设置。",
        "automation": "创建和检查定时自动化任务。",
        "conversations": "查找并处理已有会话。",
        "document_deliverables": "制作文档、演示文稿和电子表格等交付文件。",
        "generative_ui": "在对话中生成交互式界面。",
        "mcp-app-development": "开发可在对话中使用的 MCP 应用。",
        "migrate-agent-settings": "迁移其他助手的技能和工具配置。",
        "migrate-workflows": "将旧版工作流迁移到技能。",
        "native_swarm": "安排多个 Agent 协作完成任务。",
        "native_swarm_coordination": "协调多个 Agent 之间的分工。",
        "native_swarm_sizing": "根据任务确定协作规模。",
        "permissioned-github": "在授权范围内使用 GitHub。",
        "plugin": "创建和管理插件。",
        "run-workflow": "查找并运行工作流。",
        "swarm_monitor": "查看多 Agent 任务的运行状态。",
        "swarm_narrator": "汇总多 Agent 协作进度。",
        "swarm_pane": "在专用面板中展示协作任务。",
        "theme": "调整应用主题。",
        "ui-plugin-navigation": "查找与当前任务有关的插件面板。",
    },
    DSH: {
        "dsh-doc": "查询 DeepSeek Harness 的功能和配置。",
        "dsh-upgrade-plugin": "排查升级后插件无法加载的问题。",
        "inspector-trace": "分析本机的性能跟踪记录。",
        "office": "处理 Word、Excel、PowerPoint 和 PDF 文件。",
    },
    ZCODE: {
        "android-dev": "在 Android 设备或模拟器上构建和测试应用。",
        "ios-dev": "在 iOS 模拟器上构建和测试应用。",
        "computer-use": "操作本机应用和桌面界面。",
        "web-gui-tester": "通过浏览器测试网页界面与交互。",
        "control-browser": "在浏览器中打开和操作网页。",
        "visualize": "为数据或概念制作交互式图形。",
        "site-deploy": "发布网站并生成预览链接。",
        "plugin-creator": "创建或修改 ZCode 插件。",
        "skill-creator": "创建、编辑或检查技能。",
        "zcode-configuration-guide": "查询 ZCode 配置和扩展目录。",
        "diagnosing-hooks": "排查自动化钩子未执行的问题。",
        "diagnosing-mcp": "排查 MCP 服务连接异常。",
        "diagnosing-plugins": "排查插件安装与加载异常。",
        "diagnosing-commands": "排查自定义命令无法使用的问题。",
        "diagnosing-skills": "排查技能无法发现或调用的问题。",
        **{
            ext: "创建和编辑" + title + "。"
            for ext, title in [
                ("docx", "Word 文档"),
                ("xlsx", "Excel 表格"),
                ("pptx", "演示文稿"),
                ("pdf", "PDF 文件"),
            ]
        },
        **{
            ext + "-viewer": "查看并分析 " + ext.upper() + " 文件。"
            for ext in ("docx", "xlsx", "pdf", "pptx")
        },
    },
}


# ZCode 4.2.1 desktop defaults, used only for installed official plugins
# without an explicit user override. The key includes the marketplace.
Z_DEFAULTS = set(
    "browser-use image-search documents pdf presentations spreadsheets node-repl-host skill-creator plugin-creator zcode-guide zcode-site".split()
)
OFFICIAL = "zcode-plugins-official"


def manifest(path):
    try:
        if path.is_file() and path.stat().st_size < 8_000_000:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(value, dict):
                return value
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def children(path):
    try:
        return sorted(
            p for p in path.iterdir() if not p.name.startswith(".") and p.is_dir()
        )
    except OSError:
        return []


def declared_dirs(root, info):
    value = info.get("skills", "skills")
    for text in value if isinstance(value, list) else [value]:
        if not isinstance(text, str) or not text:
            continue
        folder = root / text
        if folder.is_dir() and folder.resolve().is_relative_to(root.resolve()):
            yield folder


def zcode_plugins(home, config):
    cli = home / ".zcode/cli"
    plugins = config.get("plugins", {})
    if not isinstance(plugins, dict):
        return
    store = config.get("storage", {})
    if isinstance(store, dict) and isinstance(store.get("dir"), str) and store["dir"]:
        candidate = Path(store["dir"].replace("~/", str(home) + "/", 1))
        if candidate.is_absolute():
            cli = candidate if candidate.name == "cli" else candidate / "cli"
    base = cli / "plugins"
    sources = []
    dirs = plugins.get("dirs", [])
    for d in dirs if isinstance(dirs, list) else []:
        if isinstance(d, str) and (d.startswith("/") or d.startswith("~/")):
            sources.append(("inline", Path(d.replace("~/", str(home) + "/", 1))))
    market = base / "marketplaces" / OFFICIAL
    index = manifest(market / "marketplace.json") or manifest(
        market / "bundled-marketplace.json"
    ).get("manifest", {})
    if isinstance(index, dict) and isinstance(index.get("plugins"), list):
        for item in index["plugins"]:
            if not isinstance(item, dict):
                continue
            name, version = item.get("name"), item.get("version")
            if all(
                isinstance(v, str) and re.fullmatch(r"[\w-][\w.+-]*", v)
                for v in (name, version)
            ):
                sources.append((OFFICIAL, base / "cache" / OFFICIAL / name / version))
    installs = manifest(base / "installed_plugins.json").get("plugins", [])
    for item in installs if isinstance(installs, list) else []:
        if (
            isinstance(item, dict)
            and isinstance(item.get("installPath"), str)
            and Path(item["installPath"]).is_absolute()
        ):
            sources.append(
                (
                    str(
                        item.get("marketplace")
                        or str(item.get("id", "")).partition("@")[2]
                    ),
                    Path(item["installPath"]),
                )
            )
    seen = set()
    for market, root in sources:
        info = manifest(root / ".zcode-plugin/plugin.json") or manifest(
            root / ".claude-plugin/plugin.json"
        )
        name = info.get("name")
        if not market or not isinstance(name, str) or not name:
            continue
        key = name + "@" + market
        if key in seen or key == "restore-legacy-sessions@" + OFFICIAL:
            continue
        seen.add(key)
        flags = plugins.get("enabledPlugins", {})
        suppressed = plugins.get("suppressedBuiltins", [])
        if (
            not isinstance(flags, dict)
            or not isinstance(suppressed, list)
            or not isinstance(flags.get(key, False), bool)
        ):
            reason = "ZCode 插件配置格式异常，已暂停此开关。"
            enabled = False
        else:
            reason = ""
            enabled = flags.get(
                key, market == "inline" or (market == OFFICIAL and name in Z_DEFAULTS)
            )
            if plugins.get("enabled", True) is not True or key in suppressed:
                reason = "请先在 ZCode 中启用插件系统或恢复此插件。"
                enabled = False
        for folder in declared_dirs(root, info):
            yield key, folder, enabled, reason


def packaged_skills(archive):
    """Read only the bounded ASAR header and specific bundled skill records."""
    try:
        with archive.open("rb") as f:
            header = f.read(16)
            offset = int.from_bytes(header[4:8], "little") + 8
            size = int.from_bytes(header[12:16], "little")
            if not 0 < size <= 32 * 1024 * 1024 or not 0 <= offset - size - 16 <= 3:
                return
            index = json.loads(f.read(size))["files"]["dsh"]["files"]["node_modules"][
                "files"
            ]["@deepseek-ai"]["files"]
            for package, sub in [
                ("dsh-agent-preset", "skills"),
                ("dsh-skill-office", "assets"),
                ("dsh-experimental-inspector", "skills"),
            ]:
                entries = (
                    index.get(package, {})
                    .get("files", {})
                    .get(sub, {})
                    .get("files", {})
                )
                for name, folder in entries.items():
                    entry = folder.get("files", {}).get("SKILL.md", {})
                    if "offset" not in entry or not re.fullmatch("[a-z0-9-]+", name):
                        continue
                    pos = int(entry["offset"])
                    if pos < 0 or not 0 < entry["size"] < 2_000_000:
                        continue
                    f.seek(offset + pos)
                    text = f.read(min(entry["size"], 16384)).decode(
                        "utf-8", errors="replace"
                    )
                    yield name, text, package
    except (
        OSError,
        KeyError,
        ValueError,
        AttributeError,
        TypeError,
        OverflowError,
        RecursionError,
    ):
        return


def additional(tool, scan, descriptions, metadata, mask_data, is_mask):
    home = tool.home
    folders = [r.parent for r in tool.roots]
    records = []
    seen = set()

    def add(owner, origin, label, source, *, reason="", group=None, active=None):
        path = source["path"]
        if (owner, path, source["folder"]) in seen:
            return
        seen.add((owner, path, source["folder"]))
        enabled = [False] * 6
        row = dict(
            source,
            origin=origin,
            owner=owner,
            source=label,
            entry=path,
            enabled=enabled,
            parked=False,
            split=False,
            issue=reason,
            problems=[""] * 6,
            group=group,
        )
        row["id"] = f"{owner}/{origin}/{label}/{path}/{row['folder']}"
        if active is not None:
            enabled[owner] = active
        elif owner == KIMI:
            enabled[owner] = tool.allowed(owner, row, path)
        elif owner == AG:
            enabled[owner] = tool.native_enabled(owner, row, path)
        elif owner == CLAUDE:
            enabled[owner] = (tool.settings or {}).get("skillOverrides", {}).get(
                row["name"]
            ) != "off"
        elif owner == DSH:
            name = row["name"]
            if not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name):
                row["issue"] = "DeepSeek 不支持该技能名称。"
            else:
                target = tool.roots[DSH] / name
                masked = is_mask(target, mask_data(name))
                if os.path.lexists(target) and not masked:
                    row["issue"] = "已有同名个人技能，未改动任何文件。"
                enabled[owner] = not masked
        if not row["brief"] and (
            origin == "builtin" or (group and group.endswith("@" + OFFICIAL))
        ):
            row["brief"] = SUMMARIES.get(owner, {}).get(row["folder"], "")
        records.append(row)

    def folder_rows(root, flat=False):
        try:
            if (root / "SKILL.md").is_file():
                return scan(root, single=True)
            return scan(root, flat=flat)
        except (OSError, RuntimeError):
            return []

    extra_dirs = tool.conf[KIMI].get("extra_skill_dirs", [])
    for d in extra_dirs if isinstance(extra_dirs, list) else []:
        if not isinstance(d, str) or not d.startswith(("/", "~/")):
            continue
        folder = Path(d.replace("~/", str(home) + "/", 1))
        if folder.resolve() in (
            Path("/"),
            home.resolve(),
            tool.shared.resolve(),
            tool.roots[KIMI].resolve(),
        ):
            continue
        for row in folder_rows(folder, True):
            add(KIMI, "personal", "额外目录", row)

    for owner in (KIMI, AG):
        root = folders[owner] / "plugins"
        if owner == KIMI:
            root = root / "managed"
        for plugin in children(root):
            files = (
                ["kimi.plugin.json", ".kimi-plugin/plugin.json"]
                if owner == KIMI
                else [
                    "plugin.json",
                    ".antigravity-plugin/plugin.json",
                    ".gemini-plugin/plugin.json",
                ]
            )
            info = next(
                (manifest(plugin / f) for f in files if (plugin / f).is_file()), {}
            )
            if (
                owner == KIMI
                and "skills" not in info
                and (plugin / "SKILL.md").is_file()
            ):
                info["skills"] = "."
            for location in declared_dirs(plugin, info):
                for row in folder_rows(location):
                    if owner == KIMI:
                        identity = info.get("id") or plugin.name
                        row["qualifiedName"] = str(identity) + ":" + row["name"]
                    add(owner, "plugin", plugin.name, row)

    # CLI compatibility roots take precedence over Antigravity manifests.
    for path in ("antigravity-cli/skills", "skills"):
        for row in folder_rows(home / ".gemini" / path):
            add(
                AG,
                "personal",
                "CLI · " + path,
                row,
                reason="此 CLI 目录不受 exclude 控制，仅供查看。",
            )
    ag_seen = set()
    for sub in ("skills", "contrib/skills"):
        for row in folder_rows(home / ".gemini/antigravity/builtin" / sub):
            if row["folder"] not in ag_seen:
                add(AG, "builtin", "Antigravity", row)
                ag_seen.add(row["folder"])

    for key, root, enabled, reason in zcode_plugins(home, tool.native.get(ZCODE) or {}):
        for row in folder_rows(root):
            add(
                ZCODE,
                "plugin",
                key.split("@")[0],
                row,
                group=key,
                active=enabled,
                reason=reason
                or (
                    "无法安全读取 ZCode 配置。"
                    if tool.native.get(ZCODE) is None
                    else ""
                ),
            )

    claude = folders[CLAUDE]
    for row in folder_rows(claude / "skills/synced"):
        add(
            CLAUDE,
            "sync",
            "claude.ai",
            row,
            reason="账号同步技能请在 Claude 网页管理，下载副本仅供查看。",
        )
    commands = claude / "commands"
    if commands.is_dir():
        for file in sorted(commands.rglob("*.md")):
            if file.is_symlink() or not file.is_file() or file.name == "SKILL.md":
                continue
            try:
                with file.open("rb") as f:
                    text = f.read(16384).decode("utf-8-sig", errors="replace")
            except OSError:
                continue
            add(
                CLAUDE,
                "personal",
                "自定义命令",
                dict(
                    name=file.stem,
                    folder=str(file.relative_to(commands)),
                    path=str(file),
                    **descriptions(file.parent, text),
                ),
            )
    installed = manifest(claude / "plugins/installed_plugins.json").get("plugins", {})
    for key, entries in installed.items() if isinstance(installed, dict) else []:
        if not isinstance(entries, list):
            continue
        for plugin in entries:
            if not isinstance(plugin, dict) or plugin.get("scope") != "user":
                continue
            path = plugin.get("installPath")
            if not isinstance(path, str) or not Path(path).is_absolute():
                continue
            root = Path(path)
            label = key.split("@")[0]
            info = manifest(root / ".claude-plugin/plugin.json")
            for directory in set([root / "skills", *declared_dirs(root, info)]):
                for row in folder_rows(directory):
                    row["name"] = label + ":" + Path(row["folder"]).name
                    switches = (tool.settings or {}).get("enabledPlugins", {})
                    inactive = isinstance(switches, dict) and switches.get(key) is False
                    add(
                        CLAUDE,
                        "plugin",
                        label,
                        row,
                        reason="请先在 Claude Code 中启用该插件。" if inactive else "",
                    )

    bundles = []
    if os.environ.get("DSH_BUNDLED_SKILL_DIR"):
        bundles.append(Path(os.environ["DSH_BUNDLED_SKILL_DIR"]).expanduser())
    apps = [home / "Applications"]
    if home.parent == Path("/Users"):
        apps.append(Path("/Applications"))
    detected = set()
    for folder in bundles:
        for row in folder_rows(folder, True):
            add(DSH, "builtin", "DeepSeek", row)
            detected.add(row["name"])
    for apps_root in apps:
        resources = apps_root / "DeepSeek Harness.app/Contents/Resources"
        for row in folder_rows(resources / "skills", True):
            if row["name"] not in detected:
                add(DSH, "builtin", "DeepSeek", row)
                detected.add(row["name"])
        archive = resources / "app.asar"
        for name, text, package in packaged_skills(archive):
            if (
                name in detected
                or metadata(text[4:].split("\n---", 1)[0]).get("name") != name
            ):
                continue
            detected.add(name)
            reason = (
                "该技能由运行时注册，优先级高于个人目录，仅供查看。"
                if package == "dsh-experimental-inspector"
                else ""
            )
            add(
                DSH,
                "builtin",
                package,
                dict(
                    name=name,
                    folder=name,
                    path=str(archive),
                    **descriptions(resources, text),
                ),
                reason=reason,
            )
        if archive.is_file():
            break
    if tool.presets:
        for owner, items in PRESETS.items():
            for name, brief in items.items():
                reason = ""
                if (
                    owner == CLAUDE
                    and name != "doctor"
                    and (tool.settings or {}).get("disableBundledSkills") is True
                ):
                    reason = "全局设置 disableBundledSkills 已开启。"
                add(
                    owner,
                    "preset",
                    "内置预设",
                    dict(
                        name=name,
                        folder=name,
                        path="",
                        title="",
                        brief=brief,
                        original="",
                        detail=brief,
                    ),
                    reason=reason,
                )
    return records
