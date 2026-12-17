import AppKit
import NaturalLanguage
import SwiftUI
import Translation
import UniformTypeIdentifiers

struct Entry: Codable, Identifiable {
  let path, name, folder, id, issue, title, brief, original, detail: String
  let split: Bool
  let problems: [String]
  let origin: String
  let group, source: String?
  let claudeIssue, claudeMode: String?
  let owner: Int
  let parked: Bool
  var noteKey: String { origin == "shared" ? folder : (owner == 0 ? "codex/" + id : id) }
  var enabled: [Bool]
}
struct Snapshot: Decodable {
  let items: [Entry]?
  let roots: [String]?
  let exported: Bool?
  let stamp, error: String?
}
struct Message: Encodable {
  let stamp: String
  let changes: [String: [Bool]]?
  let allowMove: Bool
  var presets = true
  var allowPlugins = false
  var exportID: String? = nil
  var destination: String? = nil
}
func backend(_ request: Message) throws -> Snapshot {
  let task = Process()
  let input = Pipe()
  let output = Pipe()
  #if BUNDLED_PYTHON
    task.executableURL = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/SkillBackend")
  #else
    let configured = Bundle.main.object(forInfoDictionaryKey: "SkillSwitchPython") as? String
    let candidates = [configured, "/opt/homebrew/bin/python3", "/usr/local/bin/python3"].compactMap
    {
      $0
    }
    guard let python = candidates.first(where: { FileManager.default.isExecutableFile(atPath: $0) })
    else {
      throw CocoaError(.fileNoSuchFile)
    }
    task.executableURL = URL(fileURLWithPath: python)
    task.arguments = [
      "-I", "-B", Bundle.main.url(forResource: "settings", withExtension: "py")!.path,
    ]
  #endif
  task.standardInput = input
  task.standardOutput = output
  let payload = try JSONEncoder().encode(request)
  try task.run()
  try input.fileHandleForWriting.write(contentsOf: payload)
  try input.fileHandleForWriting.close()
  let raw = output.fileHandleForReading.readDataToEndOfFile()
  task.waitUntilExit()
  return try JSONDecoder().decode(Snapshot.self, from: raw)
}
struct Panel: View {
  @State var rows = [Entry]()
  @State var initial = [String: [Bool]]()
  @State var stamp = ""
  @State var search = ""
  @State var failure: String?
  @State var saved = false
  @State var discard = false
  @State var busy = false
  @State private var showingUpdate = false
  @State var restoreIDs: Set<String> = []
  var changes: [String: [Bool]] {
    Dictionary(
      uniqueKeysWithValues: rows.filter {
        initial[$0.id] != $0.enabled || restoreIDs.contains($0.id)
      }.map { ($0.id, $0.enabled) }
    )
  }
  @State var confirming = false
  @State var target = -1
  let names = ["Codex", "Kimi Code", "Antigravity", "DeepSeek", "ZCode", "Claude"]
  let full = ["Codex", "Kimi Code", "Antigravity", "DeepSeek Harness", "ZCode", "Claude Code"]
  func locked(_ row: Entry, _ j: Int) -> Bool {
    !reason(row, j).isEmpty
  }
  func reason(_ row: Entry, _ j: Int) -> String {
    if !row.issue.isEmpty { return row.issue }
    if row.split { return row.problems.first(where: { !$0.isEmpty }) ?? row.claudeIssue ?? "" }
    if j == 5 { return row.claudeIssue ?? "" }
    return row.problems[j]
  }
  func exportZip(_ row: Entry) {
    let picker = NSSavePanel()
    picker.nameFieldStringValue = (row.folder as NSString).lastPathComponent + ".zip"
    picker.allowedContentTypes = [.zip]
    picker.title = "导出 Claude 技能"
    picker.message = "仅在本机生成 ZIP。将包含技能说明及配套文件，上传前请检查内容。隐藏文件和符号链接会被跳过。"
    guard picker.runModal() == .OK, let url = picker.url else { return }
    let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    let temp = dir.appendingPathComponent("export.zip")
    let request = Message(
      stamp: stamp, changes: nil, allowMove: false, exportID: row.id, destination: temp.path)
    busy = true
    Task {
      defer {
        busy = false
        try? FileManager.default.removeItem(at: dir)
      }
      do {
        try FileManager.default.createDirectory(
          at: dir, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        let result = try await Task.detached { try backend(request) }.value
        guard result.exported == true else {
          failure = result.error ?? "导出失败。"
          return
        }
        try Data(contentsOf: temp).write(to: url, options: .atomic)
        NSWorkspace.shared.activateFileViewerSelecting([url])
      } catch { failure = "导出失败。" + error.localizedDescription }
    }
  }
  var sharedMoves: [Entry] {
    rows.filter {
      $0.split && (restoreIDs.contains($0.id) || initial[$0.id] != $0.enabled)
    }
  }
  var localMoves: [Entry] {
    rows.filter {
      (($0.owner == 3 && $0.origin == "personal") || $0.parked) && $0.issue.isEmpty
        && initial[$0.id] != $0.enabled
    }
  }
  var moving: [Entry] { sharedMoves + localMoves }
  var pluginChanges: [String] {
    Set(
      rows.filter { $0.group != nil && initial[$0.id] != $0.enabled }.compactMap { row in
        row.group.map { (row.enabled[4] ? "启用 " : "关闭 ") + $0 }
      }
    ).sorted()
  }
  var moveText: String {
    let back = sharedMoves.filter { $0.split }.map(\.folder)
    var lines = [String]()
    if !pluginChanges.isEmpty {
      lines.append("ZCode 会一并切换这些插件的全部技能和其他功能。启用插件还可能加载其工具和自动化脚本。")
      lines.append(pluginChanges.joined(separator: "\n"))
    }
    if !localMoves.isEmpty {
      lines.append("个人技能停用后保存在 ~/.agents/skill-switch/disabled/ 下各软件的独立目录，重新启用时原位恢复。")
      for row in localMoves.prefix(8) {
        lines.append(full[row.owner] + " · " + (row.parked ? "恢复 " : "停用 ") + row.folder)
      }
      if localMoves.count > 8 { lines.append("另有 " + String(localMoves.count - 8) + " 项。") }
    }
    if !back.isEmpty {
      lines.append(
        "恢复到 ~/.agents/skills/ 的技能共 " + String(back.count) + " 个，包含 "
          + back.prefix(5).joined(separator: "、") + "。恢复后，其他读取共享目录的工具也能看到它们。")
    }
    return lines.joined(separator: "\n\n")
  }
  @State var editing: Entry?
  @State var notes =
    UserDefaults.standard.dictionary(forKey: "skillNotes.zh") as? [String: String] ?? [:]
  @State var translated: [String: String] = [:]
  func brief(_ row: Entry) -> String {
    if let note = notes[row.noteKey] { return note }
    if !row.brief.isEmpty { return row.brief }
    if let text = translated[row.original] { return text }
    return "暂无中文说明，点击添加"
  }
  func translateLocal() async {
    if #available(macOS 26.0, *) {
      let queue = rows.filter {
        $0.brief.isEmpty && !$0.original.isEmpty && notes[$0.noteKey] == nil
      }
      guard !queue.isEmpty else { return }
      let source = Locale.Language(identifier: "en")
      let target = Locale.Language(identifier: "zh-Hans")
      guard await LanguageAvailability().status(from: source, to: target) == .installed else {
        return
      }
      let session = TranslationSession(installedSource: source, target: target)
      for row in queue where translated[row.original] == nil {
        if Task.isCancelled { return }
        if NLLanguageRecognizer.dominantLanguage(for: row.original) == .english,
          let result = try? await session.translate(row.original)
        {
          translated[row.original] = result.targetText
        }
      }
    }
  }
  func intro(_ row: Entry) -> some View {
    let desc = brief(row)
    return VStack(alignment: .leading, spacing: 6) {
      HStack(spacing: 7) {
        Text(row.title.isEmpty ? row.name : row.title).font(.headline).lineLimit(1).truncationMode(
          .middle)
        if !row.title.isEmpty {
          Text(row.name).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary)
            .lineLimit(1).truncationMode(.middle)
        }
      }
      Button {
        editing = row
      } label: {
        HStack(alignment: .firstTextBaseline, spacing: 5) {
          Text(desc).font(.callout).multilineTextAlignment(.leading).lineLimit(3).lineSpacing(2)
            .fixedSize(horizontal: false, vertical: true)
          Image(systemName: "square.and.pencil").foregroundStyle(.teal).font(.caption)
        }
      }.buttonStyle(.plain).help(desc + "\n点击查看原文或编辑中文说明")
      HStack(spacing: 8) {
        Text(row.split ? "旧版独立分配" : "共享目录").foregroundStyle(.secondary)
        if row.split && !locked(row, 0) {
          Button(restoreIDs.contains(row.id) ? "取消恢复" : "恢复到共享目录") {
            if !restoreIDs.insert(row.id).inserted { restoreIDs.remove(row.id) }
          }.buttonStyle(.link).disabled(initial[row.id] != row.enabled)
        }
        if notes[row.noteKey] != nil {
          Text("自定义").foregroundStyle(.teal)
        } else if row.brief.isEmpty && translated[row.original] != nil {
          Text("本机翻译").foregroundStyle(.secondary)
        }
        if initial[row.id] != row.enabled { Text("待保存").foregroundStyle(.orange) }
        Button {
          NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: row.path)])
        } label: {
          Image(systemName: "folder")
        }.buttonStyle(.borderless).help(row.path)
      }.font(.caption)
    }.padding(.trailing, 12).frame(maxWidth: .infinity, alignment: .leading)
  }
  func matches(_ row: Entry) -> Bool {
    if individual {
      if !belongs(row) { return false }
      if scope == "all" ? row.origin == "preset" : row.origin != scope { return false }
    } else if row.origin != "shared" {
      return false
    }
    return search.isEmpty
      || [row.name, row.folder, row.title, row.detail, row.original, row.source ?? "", brief(row)]
        .contains {
          $0.localizedCaseInsensitiveContains(search)
        }
  }
  func change(_ row: Entry, to value: Bool) {
    for i in rows.indices
    where rows[i].id == row.id || (row.group != nil && row.group == rows[i].group) {
      if !locked(rows[i], selected) { rows[i].enabled[selected] = value }
    }
  }
  func batchable(_ row: Entry) -> Bool {
    matches(row) && !locked(row, selected)
      && (row.group == nil || (scope == "plugin" && search.isEmpty))
  }
  func setVisible(_ value: Bool) {
    for i in rows.indices where matches(rows[i]) && rows[i].issue.isEmpty {
      if individual {
        if batchable(rows[i]) { rows[i].enabled[selected] = value }
        continue
      }
      for j in columns where (target == -1 || target == j) && !locked(rows[i], j) {
        rows[i].enabled[j] = value
      }
    }
  }
  func reload(save: Bool = false) {
    let request = Message(
      stamp: stamp, changes: save ? changes : nil, allowMove: save && !moving.isEmpty,
      allowPlugins: save && !pluginChanges.isEmpty)
    busy = true
    Task {
      defer { busy = false }
      do {
        let data = try await Task.detached { try backend(request) }.value
        guard let items = data.items, let version = data.stamp else {
          failure = data.error ?? "未能读取技能配置。"
          return
        }
        roots = data.roots ?? []
        rows = items
        if !sources.contains(scope) { scope = "all" }
        restoreIDs.removeAll()
        stamp = version
        initial = Dictionary(uniqueKeysWithValues: items.map { ($0.id, $0.enabled) })
        saved = save
      } catch {
        failure = "无法运行配置工具。请确认应用及其运行环境完整。\n" + error.localizedDescription
      }
    }
  }
  let symbols = [
    "session-handoff": "arrow.triangle.2.circlepath", "imagegen": "photo",
    "create-statusline": "terminal", "match-settings-to-the-task": "slider.horizontal.3",
    "openai-docs": "book", "review-agent": "text.magnifyingglass", "skill-creator": "hammer",
    "skill-installer": "arrow.down.to.line",
  ]
  @State var individual = true
  @AppStorage("managerHarness") var selectedID = 0
  @AppStorage("sharedVisibleMask") var visibility = 63
  @AppStorage("hasClaudeColumn") var upgraded = false
  @State var showChoices = false
  @State var roots = [String]()
  @State var scope = "all"
  var selected: Int { names.indices.contains(selectedID) ? selectedID : 0 }
  var columns: [Int] { names.indices.filter { visibility & (1 << $0) != 0 } }
  var sources: [String] {
    var values = ["all", "shared", "personal"]
    for source in ["builtin", "plugin", "sync", "preset"] {
      if rows.contains(where: { $0.owner == selected && $0.origin == source }) {
        values.append(source)
      }
    }
    return values
  }
  let labels = [
    "all": "本机", "shared": "共享", "personal": "个人", "builtin": "内置", "plugin": "插件", "sync": "同步",
    "preset": "内置预设",
  ]
  var localPathForScope: String {
    if scope == "all" || scope == "personal" { return localPath }
    if scope == "shared" { return "~/.agents/skills" }
    if scope == "preset" { return selected == 1 ? "按名称写入 config.toml" : "按名称写入 settings.json" }
    let local = rows.filter { $0.owner == selected && $0.origin == scope }
    if scope == "plugin" {
      return "插件来源 · " + Set(local.compactMap(\.source)).sorted().joined(separator: "、")
    }
    if let item = local.first {
      let path =
        item.path.hasSuffix(".asar")
        ? item.path
        : URL(fileURLWithPath: item.path).deletingLastPathComponent().deletingLastPathComponent()
          .path
      return (path as NSString).abbreviatingWithTildeInPath
    }
    return localPath
  }
  var localPath: String {
    let defaults = [
      "~/.codex/skills", "~/.kimi-code/skills", "~/.gemini/config/skills", "~/.dsh/skills",
      "~/.zcode/skills", "~/.claude/skills",
    ]
    return roots.indices.contains(selected)
      ? (roots[selected] as NSString).abbreviatingWithTildeInPath : defaults[selected]
  }
  var paths: [String: String] {
    [
      "shared": "~/.agents/skills", "personal": localPath, "builtin": "随应用提供的本地技能",
      "plugin": "插件提供的技能", "sync": "账号同步副本", "preset": "文档列出的内置技能，未验证本机可用性",
    ]
  }
  func belongs(_ row: Entry) -> Bool { row.owner == -1 || row.owner == selected }
  var localRows: [Entry] { rows.filter { belongs($0) && $0.origin != "preset" } }
  var controlRows: [Entry] { localRows.filter { !locked($0, selected) } }
  var countOn: Int { controlRows.filter { $0.enabled[selected] }.count }
  var chooser: some View {
    VStack(alignment: .leading, spacing: 12) {
      Text("选择共享页显示的软件").font(.headline)
      ForEach(names.indices, id: \.self) { j in
        Toggle(
          full[j],
          isOn: Binding(
            get: { columns.contains(j) },
            set: { flag in
              if flag { visibility |= 1 << j } else { visibility &= ~(1 << j) }
              if !columns.contains(target) { target = -1 }
            })
        ).toggleStyle(.checkbox)
      }
      Divider()
      Text("隐藏列不会停用技能。批量操作仅作用于显示的软件。").font(.caption).foregroundStyle(.secondary).fixedSize(
        horizontal: false, vertical: true)
      HStack {
        Button("全选") { visibility = 63 }
        Button("清空") {
          visibility = 0
          target = -1
        }
        Spacer()
        Button("完成") { showChoices = false }.buttonStyle(.borderedProminent)
      }
    }.padding(18).frame(width: 265)
  }
  var top: some View {
    HStack(spacing: 12) {
      Image(systemName: "switch.2").font(.system(size: 21, weight: .medium)).foregroundStyle(.white)
        .frame(width: 42, height: 42).background(
          Color.teal.gradient, in: RoundedRectangle(cornerRadius: 12))
      VStack(alignment: .leading, spacing: 3) {
        Text("技能开关").font(.title2.bold())
        if individual {
          Text(
            "已启用 \(countOn) / \(controlRows.count)"
              + (controlRows.count < localRows.count
                ? " · 只读 \(localRows.count-controlRows.count)" : "")
          ).font(.callout.monospacedDigit())
            .foregroundStyle(.secondary)
        } else {
          Text("共享技能 · \(rows.filter{$0.origin == "shared"}.count)").font(.callout).foregroundStyle(
            .secondary)
        }
      }
      Spacer()
      if individual {
        Picker("选择 Harness", selection: $selectedID) {
          ForEach(names.indices, id: \.self) { j in Text(full[j]).tag(j) }
        }.labelsHidden().frame(width: 176).help("选择要管理的 Harness 软件")
          .onChange(of: selectedID) { _, _ in
            scope = "all"
            search = ""
          }
      } else {
        Button {
          showChoices.toggle()
        } label: {
          Label("选择软件  \(columns.count) / \(names.count)", systemImage: "checklist")
        }.popover(isPresented: $showChoices, arrowEdge: .bottom) { chooser }
      }
      Picker("管理视图", selection: $individual) {
        Text("技能管理").tag(true)
        Text("软件共享").tag(false)
      }.labelsHidden().pickerStyle(.segmented).frame(width: 204).onChange(of: individual) { _, _ in
        search = ""
        scope = "all"
      }
      Button {
        if changes.isEmpty { reload() } else { discard = true }
      } label: {
        Image(systemName: "arrow.clockwise")
      }.help("重新扫描技能目录和配置")
    }
  }
  var information: some View {
    VStack(alignment: .leading, spacing: 5) {
      if individual {
        HStack(spacing: 8) {
          Image(systemName: "folder").foregroundStyle(.secondary)
          Text(localPathForScope).font(.system(.callout, design: .monospaced)).textSelection(
            .enabled
          )
          .lineLimit(1).truncationMode(.middle)
          Spacer()
          Text("保存后请重启 " + full[selected]).foregroundStyle(.secondary)
        }
        if scope == "preset" {
          Text("预设来自官方文档，不计入本机数量。按名称设置，实际可用性取决于客户端版本和功能开关。").foregroundStyle(.secondary)
        } else if selected == 4 {
          Text("同一 ZCode 插件的技能和工具会一起启停，保存前会列出插件。批量切换插件请打开「插件」并清空搜索。").foregroundStyle(.secondary)
        } else if selected == 5 {
          HStack {
            Text("开关仅管理本机 Claude Code。聊天和 Cowork 请导出 ZIP 后在账号中上传。").foregroundStyle(.secondary)
            Spacer()
            Link(
              "管理 Claude 账号技能 ↗",
              destination: URL(string: "https://claude.ai/customize/skills/yours")!)
          }
        } else {
          Text(
            selected == 3
              ? "共享和内置技能通过个人目录的同名禁用文件控制。内置技能是否加载取决于当前运行配置。"
              : selected == 2
                ? "按文件夹名排除技能，Antigravity 在其他位置的同名技能也可能受影响。"
                : "通过软件配置管理开关，保留技能原文件。实际可用技能以当前客户端为准。"
          )
          .foregroundStyle(.secondary)
        }
      } else {
        Text("共享技能保留在 ~/.agents/skills/。隐藏软件列会保留原有开关状态。")
        if columns.contains(2) { Text("Antigravity 按文件夹名排除技能，其他位置的同名技能也可能受影响。") }
        if columns.contains(3) { Text("关闭 DeepSeek 时，仅在其个人目录添加同名禁用文件。重新启用时移除。") }
        if columns.contains(5) { Text("Claude 列仅管理本机 Claude Code。首次启用时会在 Claude 的个人技能目录创建链接。") }
        if rows.contains(where: { $0.split }) { Text("旧版独立分配的技能可恢复到共享目录。修改其开关时也会提示恢复。") }
      }
    }.font(.callout).fixedSize(horizontal: false, vertical: true)
  }
  var filters: some View {
    HStack(spacing: 8) {
      Picker("技能来源", selection: $scope) {
        ForEach(sources, id: \.self) { source in
          let n =
            source == "all"
            ? localRows.count : rows.filter { belongs($0) && $0.origin == source }.count
          Text("\(labels[source]!)  \(n)").tag(source).help(paths[source] ?? "显示所有来源")
        }
      }.labelsHidden().pickerStyle(.segmented).frame(width: max(330, CGFloat(sources.count) * 80))
      Spacer()
      TextField("搜索名称或中文说明", text: $search).textFieldStyle(.roundedBorder).frame(maxWidth: 275)
      Menu {
        Button("启用筛选结果") { setVisible(true) }
        Button("关闭筛选结果") { setVisible(false) }
      } label: {
        Text("批量设置")
      }.fixedSize().disabled(!rows.contains(where: batchable))
    }
  }
  var nativeHeader: some View {
    HStack(spacing: 16) {
      Text("技能与用途").frame(maxWidth: .infinity, alignment: .leading)
      if selected == 5 { Text("导出").frame(width: 56) }
      Text("来源").frame(width: 68)
      Text("目录").frame(width: 44)
      Text(scope == "preset" ? "允许" : "启用").frame(width: 60)
    }.font(.callout.weight(.semibold)).foregroundStyle(.secondary)
      .padding(.horizontal, 17).padding(.vertical, 9).background(.primary.opacity(0.045))
  }
  func nativeLine(_ i: Int) -> some View {
    let row = rows[i]
    let color: Color =
      row.origin == "shared" ? .teal : (row.origin == "personal" ? .indigo : .secondary)
    let name = labels[row.origin] ?? row.origin
    return VStack(alignment: .leading, spacing: 4) {
      HStack(spacing: 16) {
        HStack(spacing: 12) {
          Image(systemName: symbols[row.name] ?? "puzzlepiece.extension")
            .font(.system(size: 16, weight: .medium)).foregroundStyle(
              row.enabled[selected] ? Color.teal : .secondary
            )
            .frame(width: 35, height: 35).background(
              Color.teal.opacity(0.09), in: RoundedRectangle(cornerRadius: 10))
          VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 9) {
              Text(row.title.isEmpty ? row.name : row.title).font(.headline).lineLimit(1)
              if !row.title.isEmpty {
                Text(row.name).font(.system(.caption, design: .monospaced)).lineLimit(1)
                  .foregroundStyle(.secondary)
              }
              if let source = row.source, row.origin != "preset" {
                Text(source).font(.caption).lineLimit(1).foregroundStyle(.secondary).help(
                  row.group ?? source)
              }
              if initial[row.id] != row.enabled {
                Text("待保存").font(.caption).foregroundStyle(.orange)
              }
            }
            Button {
              editing = row
            } label: {
              HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(brief(row)).font(.callout).multilineTextAlignment(.leading).lineLimit(2)
                  .fixedSize(horizontal: false, vertical: true)
                Image(systemName: "square.and.pencil").font(.caption).foregroundStyle(.teal)
              }
            }.buttonStyle(.plain).foregroundStyle(.secondary).help(brief(row) + "\n点击编辑中文说明")
          }
        }.frame(maxWidth: .infinity, alignment: .leading)
        if selected == 5 && row.source != nil {
          Color.clear.frame(width: 56, height: 1)
        } else if selected == 5 {
          Button {
            exportZip(row)
          } label: {
            Label("ZIP", systemImage: "square.and.arrow.up")
          }
          .buttonStyle(.borderless).frame(width: 56).help("导出到本机，供 Claude 聊天和 Cowork 上传")
        }
        Text(row.parked ? "已停用" : (row.split ? "已分配" : name)).font(.caption.weight(.medium))
          .foregroundStyle(color)
          .padding(.horizontal, 9).padding(.vertical, 4).background(
            color.opacity(0.11), in: Capsule()
          )
          .frame(width: 68).help(row.path)
        if row.path.isEmpty {
          Image(systemName: "slider.horizontal.3").foregroundStyle(.secondary).frame(width: 44)
            .help("按名称配置，没有本地技能文件")
        } else {
          Button {
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: row.path)])
          } label: {
            Image(systemName: "folder").foregroundStyle(.secondary)
          }.buttonStyle(.plain).frame(width: 44).help(row.path).accessibilityLabel(
            "显示 " + row.name + " 的位置")
        }
        if locked(row, selected) {
          Text("只读").font(.caption).foregroundStyle(.secondary).frame(width: 60).help(
            reason(row, selected))
        } else {
          Toggle(
            full[selected] + " · " + row.name,
            isOn: Binding(get: { row.enabled[selected] }, set: { change(row, to: $0) })
          )
          .labelsHidden().toggleStyle(.switch).tint(.teal).frame(width: 60)
          .help(row.group.map { "同时切换整个插件 " + $0 } ?? row.name)
        }
      }
      if !row.issue.isEmpty { Text(row.issue).font(.caption).foregroundStyle(.orange) }
      if row.issue.isEmpty && locked(row, selected) {
        Text(reason(row, selected)).font(.caption).foregroundStyle(.orange)
      }
      if selected == 5 && row.enabled[5] && row.claudeMode == "user-invocable-only" {
        Text("Claude 仅允许手动调用").font(.caption).foregroundStyle(.secondary)
      }
    }.padding(.horizontal, 17).padding(.vertical, 12)
  }
  var tools: some View {
    HStack {
      TextField("搜索技能名称、说明或文件夹", text: $search).textFieldStyle(.roundedBorder)
      Picker("批量设置", selection: $target) {
        Text("已显示的软件").tag(-1)
        ForEach(columns, id: \.self) { j in Text(full[j]).tag(j) }
      }.frame(width: 216)
      Button(search.isEmpty ? "全部启用" : "启用匹配项") { setVisible(true) }
      Button(search.isEmpty ? "全部关闭" : "关闭匹配项") { setVisible(false) }

    }.disabled(columns.isEmpty)
  }
  var tableHeader: some View {
    HStack(spacing: 0) {
      Text("技能 · \(rows.filter(matches).count)").font(.headline).frame(
        maxWidth: .infinity, alignment: .leading)
      ForEach(columns, id: \.self) { j in
        let n = rows.filter { $0.origin == "shared" && !locked($0, j) && $0.enabled[j] }.count
        VStack(spacing: 3) {
          Text(names[j]).fontWeight(.semibold)
          Text("已启用 \(n)").font(.caption.monospacedDigit()).foregroundStyle(.secondary)
        }.frame(width: 88).help(full[j])
      }
    }.padding(.horizontal, 15).padding(.vertical, 10).background(.primary.opacity(0.045))
  }
  func line(_ i: Int) -> some View {
    let row = rows[i]
    return VStack(alignment: .leading, spacing: 5) {
      HStack(spacing: 0) {
        intro(row)
        ForEach(columns, id: \.self) { j in
          if !locked(row, j) {
            Toggle(
              full[j] + " · " + row.name,
              isOn: Binding(
                get: { row.enabled[j] },
                set: { v in
                  if let index = rows.firstIndex(where: { $0.id == row.id }) {
                    rows[index].enabled[j] = v
                  }
                })
            ).labelsHidden().toggleStyle(.switch).tint(.teal).frame(width: 88)
              .help(full[j] + " · " + (row.enabled[j] ? "启用" : "关闭"))
          } else {
            Text("—").foregroundStyle(.secondary).frame(width: 88).help(
              reason(row, j))
          }
        }
      }
      if row.issue.isEmpty {
        ForEach(columns.filter { locked(row, $0) }, id: \.self) { j in
          Text(full[j] + " · " + reason(row, j)).font(.caption).foregroundStyle(.orange)
        }
      } else {
        Text(row.issue).font(.caption).foregroundStyle(.orange).textSelection(.enabled)
      }
    }.padding(.horizontal, 15).padding(.vertical, 13)
  }
  var table: some View {
    VStack(spacing: 0) {
      if individual { nativeHeader } else { tableHeader }
      Divider()
      ScrollView {
        LazyVStack(spacing: 0) {
          ForEach(rows.indices, id: \.self) { i in
            if matches(rows[i]) {
              if individual { nativeLine(i) } else { line(i) }
              Divider()
            }
          }
        }
      }.overlay {
        if !rows.contains(where: matches) && !busy {
          Text(
            individual && scope != "all" && search.isEmpty
              ? "此来源暂无技能   " + (paths[scope] ?? "") : "没有匹配的技能"
          ).foregroundStyle(.secondary)
        }
      }
    }.id("\(individual)-\(selected)-\(scope)").background(Color(nsColor: .controlBackgroundColor))
      .clipShape(RoundedRectangle(cornerRadius: 12))
      .overlay(RoundedRectangle(cornerRadius: 12).stroke(.primary.opacity(0.1)))
  }
  var footer: some View {
    HStack {
      if busy {
        ProgressView().controlSize(.small)
      } else if !changes.isEmpty {
        Text(
          moving.isEmpty
            ? "已更改 \(changes.count) 个技能，原文件保留" : "已更改 \(changes.count) 个技能，需移动 \(moving.count) 项"
        ).foregroundStyle(.secondary)
      } else if saved {
        Label("已保存，请重启相关软件", systemImage: "checkmark.circle.fill").foregroundStyle(.teal)
      } else {
        Text("已读取本机配置和目录").foregroundStyle(.secondary)
      }
      Spacer()
      Text("v" + ReleaseVersion.installed).font(.callout.monospacedDigit()).foregroundStyle(
        .secondary)
      Button {
        showingUpdate = true
      } label: {
        Label("检查更新", systemImage: "arrow.down.circle")
      }.buttonStyle(.borderless).help("从 GitHub Releases 检查正式版本")
      Divider().frame(height: 16).padding(.horizontal, 4)
      Button("撤销更改") {
        restoreIDs.removeAll()
        for i in rows.indices { if let value = initial[rows[i].id] { rows[i].enabled = value } }
      }.disabled(changes.isEmpty)
      Button("保存") {
        if moving.isEmpty && pluginChanges.isEmpty { reload(save: true) } else { confirming = true }
      }
      .buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction).disabled(changes.isEmpty)
    }
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 16) {
      top
      if individual { filters } else { tools }
      if !individual && columns.isEmpty {
        VStack(spacing: 14) {
          Image(systemName: "rectangle.split.3x1").font(.largeTitle).foregroundStyle(.teal)
          Text("未选择要显示的软件").font(.headline)
          Button("选择软件") { showChoices = true }
        }.frame(maxWidth: .infinity, maxHeight: .infinity)
      } else {
        table
      }
      information
      Divider()
      footer
    }
    .padding(22).frame(minWidth: 840, minHeight: 440).disabled(busy)
    .onAppear {
      if !upgraded {
        if visibility == 31 { visibility = 63 }
        upgraded = true
      }
      if stamp.isEmpty && !busy { reload() }
    }
    .task(id: stamp) { await translateLocal() }
    .onReceive(NotificationCenter.default.publisher(for: .checkReleases)) { _ in
      if !busy && editing == nil && !confirming && !discard && failure == nil {
        showingUpdate = true
      }
    }
    .sheet(isPresented: $showingUpdate) { UpdateSheet(unsaved: !changes.isEmpty) }
    .sheet(item: $editing) { row in
      NoteEditor(
        row: row, automatic: row.brief.isEmpty ? (translated[row.original] ?? "") : row.brief,
        custom: notes[row.noteKey]
      ) { value in
        notes[row.noteKey] = value.isEmpty ? nil : value
        UserDefaults.standard.set(notes, forKey: "skillNotes.zh")
      }
    }
    .alert(pluginChanges.isEmpty ? "确认调整技能目录？" : "确认更改 ZCode 插件？", isPresented: $confirming) {
      Button("取消", role: .cancel) {}
      Button("确认并保存") { reload(save: true) }
    } message: {
      Text(moveText)
    }
    .alert(
      "配置工具提示", isPresented: Binding(get: { failure != nil }, set: { if !$0 { failure = nil } })
    ) {
      Button("知道了") { failure = nil }
    } message: {
      Text(failure ?? "")
    }
    .alert("放弃未保存的更改并重新载入？", isPresented: $discard) {
      Button("取消", role: .cancel) {}
      Button("重新载入", role: .destructive) { reload() }
    }
  }
}
@MainActor final class Delegate: NSObject, NSApplicationDelegate {
  weak var manager: NSWindow?
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool
  {
    guard let manager else { return true }
    showManager(manager)
    return false
  }
  func showManager(_ window: NSWindow) {
    if window.isMiniaturized { window.deminiaturize(nil) }
    window.makeKeyAndOrderFront(nil)
    NSApp.activate(ignoringOtherApps: true)
  }
  @objc func hideManager(_ sender: Any?) {
    guard let manager, manager.attachedSheet == nil else { return }
    manager.orderOut(nil)
  }
}

// Retain the SwiftUI scene and its drafts. Do not replace SwiftUI's window delegate.
private struct ManagerWindow: NSViewRepresentable {
  let delegate: Delegate
  final class View: NSView {
    weak var owner: Delegate?
    override func viewDidMoveToWindow() {
      super.viewDidMoveToWindow()
      guard let window, let owner else { return }
      owner.manager = window
      let close = window.standardWindowButton(.closeButton)
      close?.target = owner
      close?.action = #selector(Delegate.hideManager(_:))
    }
  }
  func makeNSView(context: Context) -> View {
    let view = View()
    view.owner = delegate
    return view
  }
  func updateNSView(_ nsView: View, context: Context) {}
}
@main struct SkillSwitchApp: App {
  @NSApplicationDelegateAdaptor(Delegate.self) var delegate
  init() {
    // Earlier locally installed builds used a different preferences domain.
    let prefs = UserDefaults.standard
    guard Bundle.main.bundleIdentifier == "io.github.afzuik.light-skills-switch",
      !prefs.bool(forKey: "importedLegacySettings"),
      let old = prefs.persistentDomain(forName: "local.edy.codexskillswitch")
    else { return }
    for key in ["managerHarness", "sharedVisibleMask", "hasClaudeColumn", "skillNotes.zh"]
    where prefs.object(forKey: key) == nil {
      if let value = old[key] { prefs.set(value, forKey: key) }
    }
    prefs.set(true, forKey: "importedLegacySettings")
  }
  var body: some Scene {
    Window("技能开关", id: "harnessManager") { Panel().background(ManagerWindow(delegate: delegate)) }
      .defaultSize(width: 963, height: 820)
      .commands {
        CommandGroup(after: .windowArrangement) {
          Button("显示技能开关") {
            if let window = delegate.manager { delegate.showManager(window) }
          }
        }
        CommandGroup(after: .appInfo) {
          Button("检查更新…") {
            if let window = delegate.manager { delegate.showManager(window) }
            NotificationCenter.default.post(name: .checkReleases, object: nil)
          }
        }
      }
  }
}
struct NoteEditor: View {
  let row: Entry
  let automatic: String
  let save: (String) -> Void
  @State var text: String
  @Environment(\.dismiss) var dismiss
  init(row: Entry, automatic: String, custom: String?, save: @escaping (String) -> Void) {
    self.row = row
    self.automatic = automatic
    self.save = save
    _text = State(initialValue: custom ?? automatic)
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 14) {
      Text("中文说明").font(.title2.bold())
      Text(row.name).font(.system(.body, design: .monospaced)).foregroundStyle(.secondary)
      let raw = row.detail.isEmpty ? row.original : row.detail
      if !raw.isEmpty {
        Text("技能原文").font(.headline)
        ScrollView {
          Text(raw).frame(maxWidth: .infinity, alignment: .leading).textSelection(.enabled)
            .lineSpacing(3)
        }.frame(maxHeight: 125)
      }
      Text("列表中显示的说明").font(.headline)
      TextEditor(text: $text).font(.body).padding(6).frame(height: 94).overlay(
        RoundedRectangle(cornerRadius: 6).stroke(.secondary.opacity(0.3)))
      Text("仅保存在本机技能开关中，不会修改技能文件或 Agent 的提示词。").font(.callout).foregroundStyle(.secondary)
      HStack {
        Button("恢复默认") { text = automatic }
        Spacer()
        Button("取消") { dismiss() }.keyboardShortcut(.cancelAction)
        Button("保存说明") {
          let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
          save(clean == automatic ? "" : clean)
          dismiss()
        }.keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent)
      }
    }.padding(24).frame(width: 510)
  }
}
