# Light Skills Switch · 轻量化技能开关

一个用 SwiftUI 构建的 macOS 桌面工具，集中查看和开关六款 AI 编程助手的本地技能。可以按软件查看个人技能，也可以在同一张表中决定哪些软件能使用某个共享技能。

## 下载安装

[从 GitHub Releases 下载 macOS 通用版 DMG 和 SHA-256 校验文件](https://github.com/Afzuik/light-skills-switch/releases/latest)

**共享技能原位开关从 3.2.0 开始支持。** 请核对安装包版本。3.1.0 在部分开关组合下会把技能移出共享目录。

支持 macOS 14 及以上版本，适用于 Apple 芯片和 Intel Mac。安装包已内置 Python 运行环境，无需另装 Python 或开发工具。

1. 打开下载的 DMG，将「技能开关」拖到右侧的「应用程序」文件夹。
2. 推出磁盘映像，从「应用程序」打开「技能开关」。
3. 在「技能管理」中选择软件，或到「软件共享」选择要显示的列。

本版采用本地签名，未使用 Apple Developer ID 签名，也未经过 Apple 公证。首次打开时 macOS 可能提示无法验证开发者。请先核对下载来源和校验值，参考 [Apple 关于安全打开 App 的说明](https://support.apple.com/zh-cn/102445)。

## 检查更新和后台运行

从 3.4.0 开始，主窗口底部会显示当前版本。点击「检查更新」或使用菜单「技能开关 → 检查更新…」。应用只在你请求时访问本仓库的 [最新正式版](https://github.com/Afzuik/light-skills-switch/releases/latest)，无需登录 GitHub，不发送技能列表或个人配置。3.3.0 及更早版本需要先手动安装带更新功能的版本。

- 如有新版，先保存或撤销未提交的技能更改，再点击「更新并重启」。应用会下载对应版本的校验文件与通用 DMG，验证发布者签名、SHA-256、应用标识、版本和本地代码签名。
- 当前应用所在目录需要可写。安装程序先在同一卷准备完整副本，再交换新旧应用。系统报告无法启动新版本时，应用将尝试换回旧版。不会自动降级，也不会移动技能目录。
- 点击主窗口左上角的红色关闭按钮，应用会保留当前窗口状态并在后台运行。点击 Dock 图标或选择「窗口 → 显示技能开关」可恢复窗口。按 ⌘Q 完全退出。

## 从源码构建

需要 macOS 14 或更高版本、带 macOS 26 SDK 的 Xcode Command Line Tools，以及 Python 3.11 或更高版本和 pip。已在 Apple Silicon 上构建验证。

```bash
git clone https://github.com/Afzuik/light-skills-switch.git
cd light-skills-switch
./build.sh
open "build/技能开关.app"
```

构建脚本会将固定版本的 PyYAML 安装到临时目录，打包所需的 Python 模块，生成应用图标，编译并做本地签名，最后运行测试。通过这一步生成的开发版运行时仍需本机 Python。可用 `PYTHON=/path/to/python3 ./build.sh` 指定解释器。

### 构建通用安装包

在 macOS 上执行以下脚本。第一步下载并校验 Python 3.14.11 的官方 macOS 安装包，只提取所需的运行文件，不会在系统中安装 Python。第二步生成可拖放安装的磁盘映像与校验文件。

```bash
./Scripts/package.sh
python3 Tests/test_packaged.py "build/universal/技能开关.app"
./Scripts/dmg.sh
```

通用版在 `build/universal/` 下生成，DMG 和 SHA-256 文件位于 `build/`。应用包含 CPython 许可声明和 PyYAML 许可声明。构建脚本使用本地签名，不执行公证或发布。

### 维护者发布更新

正式发布时运行 `./Scripts/dmg.sh --sign`。安装包版本取自应用的 Info.plist。脚本调用 `Scripts/SignRelease.swift`，用当前 macOS 登录钥匙串中的 Ed25519 私钥签署包含 SHA-256 和 DMG 文件名的校验行。签名附在校验文件的注释行中，可照常使用 `shasum -a 256 -c`。应用只内置 `Resources/UpdateKey.txt` 中的公钥。该签名用于应用内更新，不能替代 Apple 开发者签名或公证。

1. 递增应用版本和构建号，构建、签署并测试通用 DMG。缺少匹配的私钥时，`--sign` 会报错。未签署更新的本地测试包只能手动安装。
2. 在 GitHub 创建形如 `v3.4.0` 的正式版本草稿，将 `Light-Skills-Switch-3.4.0-universal.dmg` 与对应的 `.dmg.sha256` 一起上传。确保版本号一致，确认附件完整后发布为 Latest。
3. 发布密钥的钥匙串服务名是 `io.github.afzuik.light-skills-switch.updates`，账号是 `Ed25519-v1`。私钥仅保存在签名机本地。请妥善保管，已有用户不会自动信任替换后的公钥。仅为独立分支初始化新密钥时，可编译该签名工具并使用 `--init` 取得公钥，同时调整仓库地址和钥匙串服务名。

## 使用

1. 在**技能管理**里选择软件，按共享、个人、内置、插件或同步来源筛选。搜索支持中文用途和技能原名。点击文件夹图标可在 Finder 中定位文件。
2. 在**软件共享**里点击**选择软件**，勾选需要展示的列。隐藏列不会停用技能，批量操作只作用于已显示、符合搜索条件的条目。
3. 调整开关后点击**保存**。需要移动技能时先核对确认框。未保存的开关更改可撤销，保存后请重启相应软件。
4. 点击中文说明可编辑本机备注。英文说明可借助 macOS 26 已安装的本地语言包翻译。备注和列偏好单独保存，不修改原始 `SKILL.md`。

## 扫描目录和开关行为

共享目录为 `~/.agents/skills/`。建议每个技能使用独立的顶层目录，例如 `~/.agents/skills/example/SKILL.md`。

| 软件 | 默认个人目录 | 个人技能的开关方式 |
| --- | --- | --- |
| Codex | `~/.codex/skills/` | 按路径写入 `config.toml`，同时识别 `.system/` |
| Kimi Code | `~/.kimi-code/skills/` | 按路径写入 `config.toml` |
| Antigravity | `~/.gemini/config/skills/` | 在 `~/.gemini/config/skills.json` 中按文件夹名排除 |
| DeepSeek Harness | `~/.dsh/skills/` | 停用时移出扫描目录，启用时恢复 |
| ZCode | `~/.zcode/skills/` | 在 `~/.zcode/cli/config.json` 中按入口文件绝对路径控制 |
| Claude Code | `~/.claude/skills/` | 使用 `settings.json` 中按名称匹配的 `skillOverrides` |

启动应用时可读取 `CODEX_HOME`、`KIMI_CODE_HOME`、`DSH_HOME` 和 `CLAUDE_CONFIG_DIR`。列表反映本地文件与受支持的配置。项目级规则、插件、组织策略和客户端版本仍可能影响实际加载结果。

### 技能管理中的其他来源（3.3.0 起）

「本机」只汇总实际扫描到的文件和程序包条目。只读项单独计数。「内置预设」是根据官方文档整理的常用名称，适合提前设置允许或禁用规则，不代表客户端已安装该技能。按名称的规则可能影响其他项目的同名技能。

- [Kimi Code](https://www.kimi.com/code/docs/kimi-code-cli/customization/skills.html) 支持 `extra_skill_dirs` 的绝对路径和以 `~/` 开头的路径，以及 `plugins/managed` 中插件清单声明的技能。相对项目路径不属于全局扫描范围。[内置预设](https://www.kimi.com/code/docs/kimi-code-cli/reference/slash-commands.html) 按名称写入 TOML。
- [Antigravity](https://antigravity.google/docs/customization-discovery/) 扫描 `~/.gemini/antigravity/builtin/` 的技能和 `~/.gemini/config/plugins/` 中的插件技能。旧版 CLI 的两个高优先级技能目录只读展示。排除规则可能匹配不同来源的同名文件夹。
- DeepSeek Harness 读取本机桌面应用包中的预设技能、Office 和性能检查技能，以及 `DSH_BUNDLED_SKILL_DIR`。显示程序包内的文件不代表当前配置一定加载了它们。运行时优先级更高的性能检查技能只读展示。
- [ZCode](https://zcode.z.ai/cn/docs/skill) 读取官方插件清单、已安装插件记录和本地插件目录。默认状态参考 4.2.1，用户设置优先。插件技能随整个插件一起启停，可能连带启用其工具和脚本。保存前会列出受影响的插件。「本机」批量操作跳过插件。要批量调整插件，请切到「插件」并清空搜索。
- [Claude Code](https://code.claude.com/docs/en/skills) 支持用户级插件、个人命令和常用内置技能预设。账号同步目录中的副本只读展示，请在账号端管理。插件技能按带插件前缀的名称写入 `skillOverrides`。

### 共享技能如何停用

开关不会移走 `~/.agents/skills/` 中的技能，也不会写入共享的 `SKILL.md`。其他只扫描此目录的软件仍能发现原文件。项目、插件和远程主机中的副本可能有自己的优先级。

- **[ZCode](https://zcode.z.ai/cn/docs/skill)** 按本机 4.2.1 版本的读写方式，在 `skills` 下以 `SKILL.md` 的绝对路径为键，关闭时写入 `"enable": false`。重新启用时移除该字段，保留其他配置。该文件格式可能随客户端版本变化。
- **[Antigravity](https://antigravity.google/docs/customization-discovery/)** 使用个人发现清单的顶层 `exclude`。匹配的是文件夹名，Antigravity 在其他位置的同名技能也可能被排除。工具保留其他排除项、`entries` 和 `inherits`。
- **[DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/skill/skill-filesystem/README.md)** 的原生标记写在技能文件内。工具利用个人目录优先级，在 `~/.dsh/skills/<文件夹>/SKILL.md` 中创建同名占位文件，设置 `disable-model-invocation: true` 和 `user-invocable: false`，分别关闭模型和用户调用。占位文件不含原技能指令。启用时只移除内容完全匹配且目录中无其他文件的占位文件。已有个人技能同名时暂停该开关。
- 某款软件的配置格式无法安全识别时，相应开关会提示原因。工具不会因为该配置异常而改为移动共享技能。

### 文件变更与恢复

- 旧版已移入 `~/.agents/skill-switch/library/` 的技能，在「软件共享」中点击「恢复到共享目录」，再保存并确认。修改这类技能的开关也会提示恢复。恢复时按当前选项配置各软件，并将原目录放回 `~/.agents/skills/`。其他扫描共享目录的软件将重新发现该技能。
- DeepSeek **个人技能**停用时仍需确认移至 `~/.agents/skill-switch/disabled/deepseek/`。旧版停用的个人技能也能在确认后恢复。同名冲突时不会覆盖文件。
- Claude Code 首次启用共享技能时会建立本地链接。Claude 聊天和 Cowork 使用账号中的技能。可以从 Claude Code 管理页导出 ZIP，检查文件内容后手动上传。工具不会自动上传技能。
- 写入非空配置前会在同目录保留最近一次 `.skill-switch.bak` 备份。保存前会复查扫描结果，防止应用覆盖外部更改。关闭技能不会撤销文件访问权或清除已有会话内容。

## 开发与测试

`Sources/SkillSwitch.swift` 实现管理界面，`Resources/catalog.py` 负责各软件的附加技能来源，`Resources/settings.py` 负责扫描、配置写入、链接和导出，`Scripts/Icon.swift` 生成应用图标。

构建完成后可单独运行测试。

```bash
python3 -IB Tests/test_switch.py
xcrun swiftc -parse-as-library Sources/ReleaseUpdate.swift Tests/CheckUpdates.swift -o build/CheckUpdates
build/CheckUpdates
# 可选，在临时目录验证已签署的发布包和回滚
build/CheckUpdates build/Light-Skills-Switch-3.4.0-universal.dmg 3.4.0
```

测试使用临时目录，覆盖六款软件的 64 种开关组合、共享路径和内容保持不变、旧版目录恢复、同名个人技能隔离、异常配置保护、ZIP 导出、保存失败回滚和过期配置保护。测试不需要登录任何 AI 服务，也不验证各客户端的实际加载行为。

PyYAML 的许可声明见 [Resources/PyYAML-LICENSE](Resources/PyYAML-LICENSE)。
