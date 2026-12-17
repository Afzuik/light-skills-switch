import AppKit
import SwiftUI

extension Notification.Name {
  static let checkReleases = Notification.Name("LightSkillsSwitch.checkReleases")
}

struct UpdateSheet: View {
  let unsaved: Bool
  @Environment(\.dismiss) private var dismiss
  @State private var release: ReleaseVersion?
  @State private var failure: String?
  @State private var progress = "正在检查更新…"
  @State private var installing = false
  @State private var operation: Task<Void, Never>?
  private let version = ReleaseVersion.installed
  private var newer: Bool {
    guard let current = ReleaseVersion(version), let release else { return false }
    return release > current
  }
  private var title: String {
    if failure != nil { return release == nil ? "检查更新失败" : "更新未完成" }
    if !progress.isEmpty { return progress }
    if newer { return "发现新版本" }
    return release == ReleaseVersion(version) ? "已是最新版本" : "当前版本高于公开版本"
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 18) {
      HStack(spacing: 14) {
        Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 58, height: 58)
        VStack(alignment: .leading, spacing: 6) {
          Text(title).font(.title2.bold())
          Text("技能开关  v" + version).font(.callout).foregroundStyle(.secondary).monospacedDigit()
        }
        Spacer()
        if !progress.isEmpty { ProgressView().controlSize(.small) }
      }
      if let release {
        HStack {
          Label("GitHub 最新正式版", systemImage: "shippingbox")
          Spacer()
          Text("v" + release.description).monospacedDigit().bold()
        }.padding(12).background(.primary.opacity(0.045), in: RoundedRectangle(cornerRadius: 10))
      }
      if let failure {
        Text(failure).foregroundStyle(.red).textSelection(.enabled)
      } else if newer && progress.isEmpty {
        if unsaved {
          Text("请先保存或撤销尚未保存的技能更改，再安装更新。").foregroundStyle(.orange)
        } else {
          Text("将下载并验证安装包，然后替换当前应用并重新启动。技能文件和个人设置会保留。")
        }
      } else if !progress.isEmpty {
        Text("更新来源  ·  Afzuik/light-skills-switch").foregroundStyle(.secondary)
      }
      Divider()
      HStack {
        Link("查看发布说明 ↗", destination: release?.page ?? ReleaseClient.latestPage)
        Spacer()
        Button(progress.isEmpty ? "关闭" : "取消") {
          operation?.cancel()
          dismiss()
        }
        .keyboardShortcut(.cancelAction).disabled(installing)
        if progress.isEmpty {
          if failure != nil {
            Button("重新检查") { check() }.buttonStyle(.borderedProminent)
          } else if newer, let release {
            Button("更新并重启") { update(release) }
              .buttonStyle(.borderedProminent).disabled(unsaved)
          }
        }
      }
    }.padding(24).frame(width: 445).fixedSize(horizontal: false, vertical: true)
      .interactiveDismissDisabled(installing)
      .onAppear { check() }
      .onDisappear { if !installing { operation?.cancel() } }
  }
  private func check() {
    release = nil
    failure = nil
    progress = "正在检查更新…"
    operation = Task { @MainActor in
      defer { progress = "" }
      do {
        guard ReleaseVersion(version) != nil else { throw UpdateError("无法识别本机版本。") }
        release = try await ReleaseClient.latest()
      } catch { if !Task.isCancelled { failure = error.localizedDescription } }
    }
  }
  private func update(_ version: ReleaseVersion) {
    guard !unsaved, newer else { return }
    progress = "正在验证发布签名…"
    operation = Task { @MainActor in
      let destination = Bundle.main.bundleURL
      defer {
        installing = false
        progress = ""
      }
      do {
        try StagedUpdate.validateCurrent(destination, version: version)
        let hash = try await ReleaseClient.signedDigest(for: version)
        try Task.checkCancellation()
        progress = "正在下载 v\(version)…"
        let file = try await ReleaseClient.download(version)
        defer { try? FileManager.default.removeItem(at: file) }
        try Task.checkCancellation()
        progress = "正在校验安装包…"
        let stage = try await Task.detached {
          try StagedUpdate.prepare(
            dmg: file, digest: hash, version: version, destination: destination)
        }.value
        if Task.isCancelled {
          stage.discard()
          return
        }
        installing = true
        progress = "正在安装并重启…"
        try await stage.install(version: version) { app in
          let config = NSWorkspace.OpenConfiguration()
          config.createsNewApplicationInstance = true
          config.activates = true
          let next = try await NSWorkspace.shared.openApplication(at: app, configuration: config)
          guard next.processIdentifier != ProcessInfo.processInfo.processIdentifier,
            !next.isTerminated
          else { throw UpdateError("未能启动新实例。") }
        }
        try? FileManager.default.removeItem(at: file)
        NSApp.terminate(nil)
      } catch {
        if !Task.isCancelled { failure = error.localizedDescription }
      }
    }
  }
}
