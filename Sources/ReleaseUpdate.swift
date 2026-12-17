import AppKit
import CryptoKit
import Foundation

struct UpdateError: LocalizedError {
  let errorDescription: String?
  init(_ message: String) { errorDescription = message }
}

// Accept only stable numeric releases. Never use a remote filename as a local path.
struct ReleaseVersion: Equatable, Comparable, CustomStringConvertible {
  private let parts: [Int]
  init?(_ value: String) {
    let fields = value.split(separator: ".", omittingEmptySubsequences: false)
    guard (2...3).contains(fields.count),
      fields.allSatisfy({ part in
        (1...8).contains(part.count) && part.utf8.allSatisfy { (48...57).contains($0) }
          && (part.count == 1 || part.first != "0")
      })
    else { return nil }
    parts = fields.compactMap { Int($0) } + (fields.count == 2 ? [0] : [])
  }
  static func < (a: Self, b: Self) -> Bool { a.parts.lexicographicallyPrecedes(b.parts) }
  var description: String { parts.map(String.init).joined(separator: ".") }
  var asset: String { "Light-Skills-Switch-\(self)-universal.dmg" }
  var page: URL { ReleaseClient.base.appendingPathComponent("tag/v\(self)") }
  var download: URL { ReleaseClient.base.appendingPathComponent("download/v\(self)/\(asset)") }
  static var installed: String {
    Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "未知"
  }
}

private final class ReleaseRedirects: NSObject, URLSessionTaskDelegate {
  static func allowed(_ url: URL) -> Bool {
    guard url.scheme == "https", url.port == nil, url.user == nil, url.password == nil else {
      return false
    }
    if url.host == "github.com" { return url.path.hasPrefix(ReleaseClient.base.path + "/") }
    return [
      "release-assets.githubusercontent.com", "objects.githubusercontent.com",
      "github-releases.githubusercontent.com",
    ].contains(url.host ?? "")
  }
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
    completionHandler: @escaping (URLRequest?) -> Void
  ) {
    completionHandler(request.url.map(Self.allowed) == true ? request : nil)
  }
}

enum ReleaseClient {
  static let base = URL(string: "https://github.com/Afzuik/light-skills-switch/releases")!
  static let latestPage = base.appendingPathComponent("latest")
  private static let session: URLSession = {
    let config = URLSessionConfiguration.ephemeral
    config.httpShouldSetCookies = false
    config.urlCredentialStorage = nil
    config.requestCachePolicy = .reloadIgnoringLocalCacheData
    config.timeoutIntervalForRequest = 30
    config.timeoutIntervalForResource = 240
    return URLSession(configuration: config, delegate: ReleaseRedirects(), delegateQueue: nil)
  }()
  static func tag(_ url: URL) throws -> ReleaseVersion {
    guard let version = ReleaseVersion(String(url.lastPathComponent.dropFirst())),
      url.absoluteString == version.page.absoluteString
    else {
      throw UpdateError("未能识别 GitHub 正式版标签。请前往版本页面查看。")
    }
    return version
  }
  private static func validate(_ response: URLResponse) throws -> URL {
    guard let http = response as? HTTPURLResponse, http.statusCode == 200, let url = response.url,
      ReleaseRedirects.allowed(url)
    else {
      let status = (response as? HTTPURLResponse)?.statusCode ?? 0
      if status == 404 { throw UpdateError("此版本的更新文件尚未发布完整，请稍后重试。") }
      throw UpdateError("GitHub 请求失败（HTTP \(status)），请稍后重试。")
    }
    return url
  }
  static func latest() async throws -> ReleaseVersion {
    var request = URLRequest(url: latestPage, timeoutInterval: 15)
    request.httpMethod = "HEAD"
    let (_, response) = try await session.data(for: request)
    return try tag(validate(response))
  }
  static func verifiedDigest(_ data: Data, for version: ReleaseVersion, key: Data) throws -> String
  {
    let lines = String(decoding: data, as: UTF8.self).split(separator: "\n")
    let hash = String(lines.first?.prefix(64) ?? "")
    let record = "\(hash)  \(version.asset)\n"
    let prefix = "# Ed25519 "
    guard lines.count == 2, hash.count == 64,
      hash.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }),
      lines[0] + "\n" == record, lines[1].hasPrefix(prefix),
      let signature = Data(base64Encoded: String(lines[1].dropFirst(prefix.count))),
      let trusted = try? Curve25519.Signing.PublicKey(rawRepresentation: key),
      trusted.isValidSignature(signature, for: Data(record.utf8))
    else {
      throw UpdateError("无法验证发布者签名，已停止更新。请核对 GitHub 上的版本说明。")
    }
    return hash
  }
  static func signedDigest(for version: ReleaseVersion) async throws -> String {
    guard let file = Bundle.main.url(forResource: "UpdateKey", withExtension: "txt"),
      let key = Data(
        base64Encoded: try String(contentsOf: file, encoding: .utf8).trimmingCharacters(
          in: .whitespacesAndNewlines))
    else {
      throw UpdateError("当前应用缺少更新公钥。")
    }
    let (bytes, response) = try await session.bytes(
      from: version.download.appendingPathExtension("sha256"))
    _ = try validate(response)
    var data = Data()
    for try await byte in bytes {
      guard data.count < 1024 else { throw UpdateError("更新校验文件格式异常。") }
      data.append(byte)
    }
    return try verifiedDigest(data, for: version, key: key)
  }
  static func download(_ version: ReleaseVersion) async throws -> URL {
    let (url, response) = try await session.download(from: version.download)
    do {
      _ = try validate(response)
      return url
    } catch {
      try? FileManager.default.removeItem(at: url)
      throw error
    }
  }
  static func verify(_ dmg: URL, digest: String) throws {
    let file = try FileHandle(forReadingFrom: dmg)
    defer { try? file.close() }
    var hasher = SHA256()
    while let chunk = try file.read(upToCount: 1024 * 1024), !chunk.isEmpty {
      try Task.checkCancellation()
      hasher.update(data: chunk)
    }
    let hex = hasher.finalize().map { String(format: "%02x", $0) }.joined()
    guard hex == digest else { throw UpdateError("安装包的 SHA-256 校验失败。请重新下载。") }
  }
}

// Only a verified image is mounted. Stage a new directory on the same volume
// so the running binary is never overwritten in place.
struct StagedUpdate {
  let destination: URL
  let directory: URL
  var candidate: URL { directory.appendingPathComponent("技能开关.app") }
  private static let fm = FileManager.default
  private static let identifier = "io.github.afzuik.light-skills-switch"
  static func run(_ tool: String, _ args: [String], error: String) throws {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: tool)
    p.arguments = args
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    p.standardInput = FileHandle.nullDevice
    try p.run()
    p.waitUntilExit()
    if p.terminationStatus != 0 { throw UpdateError(error) }
  }
  static func info(_ app: URL) throws -> [String: Any] {
    let data = try Data(contentsOf: app.appendingPathComponent("Contents/Info.plist"))
    guard
      let plist = try PropertyListSerialization.propertyList(from: data, format: nil)
        as? [String: Any]
    else {
      throw UpdateError("无法读取应用版本信息。")
    }
    return plist
  }
  static func validateCurrent(_ destination: URL, version: ReleaseVersion) throws {
    let old = try info(destination)
    guard let id = old["CFBundleIdentifier"] as? String,
      [identifier, "local.edy.codexskillswitch"].contains(id),
      old["CFBundleExecutable"] as? String == "SkillSwitch",
      let text = old["CFBundleShortVersionString"] as? String,
      let current = ReleaseVersion(text), version > current
    else {
      throw UpdateError("当前应用已更改或版本更高，请重新检查更新。")
    }
    guard destination.pathExtension == "app",
      !(try destination.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink ?? true),
      fm.isWritableFile(atPath: destination.deletingLastPathComponent().path),
      !destination.path.contains("/AppTranslocation/")
    else {
      throw UpdateError("当前位置不可写。请先将应用移到可写的「应用程序」目录，再打开它更新。")
    }
  }
  static func prepare(dmg: URL, digest: String, version: ReleaseVersion, destination: URL) throws
    -> StagedUpdate
  {
    try validateCurrent(destination, version: version)
    try ReleaseClient.verify(dmg, digest: digest)
    let directory = try fm.url(
      for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: destination, create: true
    )
    let stage = StagedUpdate(destination: destination, directory: directory)
    do {
      let mount = directory.appendingPathComponent("image")
      try fm.createDirectory(at: mount, withIntermediateDirectories: false)
      try run(
        "/usr/bin/hdiutil",
        ["attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", mount.path, dmg.path],
        error: "无法打开更新磁盘映像。")
      var mounted = true
      defer {
        if mounted {
          try? run("/usr/bin/hdiutil", ["detach", mount.path, "-force"], error: "卸载失败。")
        }
      }
      let source = mount.appendingPathComponent("技能开关.app")
      guard try source.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink == false else {
        throw UpdateError("安装包中的应用路径异常。")
      }
      try fm.copyItem(at: source, to: stage.candidate)
      try run("/usr/bin/hdiutil", ["detach", mount.path], error: "无法推出更新磁盘映像。")
      mounted = false
      let app = stage.candidate
      let meta = try info(app)
      guard meta["CFBundleIdentifier"] as? String == identifier,
        meta["CFBundleExecutable"] as? String == "SkillSwitch",
        meta["CFBundleShortVersionString"] as? String == version.description,
        fm.isExecutableFile(atPath: app.appendingPathComponent("Contents/MacOS/SkillBackend").path)
      else {
        throw UpdateError("安装包中的应用或版本与发布信息不一致。")
      }
      if let minimum = meta["LSMinimumSystemVersion"] as? String {
        let os = ProcessInfo.processInfo.operatingSystemVersion
        guard let required = ReleaseVersion(minimum),
          let local = ReleaseVersion("\(os.majorVersion).\(os.minorVersion).\(os.patchVersion)"),
          local >= required
        else {
          throw UpdateError("此版本需要 macOS \(minimum) 或更高版本。")
        }
      }
      try run(
        "/usr/bin/codesign", ["--verify", "--deep", "--strict", app.path], error: "应用代码签名校验失败。")
      return stage
    } catch {
      stage.discard()
      throw error
    }
  }
  func swap() throws {
    guard renamex_np(destination.path, candidate.path, UInt32(RENAME_SWAP)) == 0 else {
      throw UpdateError("无法替换应用（\(String(cString:strerror(errno)))）。请检查安装目录的写入权限。")
    }
  }
  func discard() { try? Self.fm.removeItem(at: directory) }

  @MainActor func install(version: ReleaseVersion, launch: (URL) async throws -> Void) async throws
  {
    do {
      try Self.validateCurrent(destination, version: version)
      try swap()
    } catch {
      discard()
      throw error
    }
    do {
      try await launch(destination)
    } catch {
      do { try swap() } catch {
        // Preserve the only copy of the old app if rollback fails.
        throw UpdateError("新版本启动失败。旧版保留在 \(candidate.path)，请从该位置恢复。")
      }
      discard()
      throw UpdateError("新版本启动失败，已恢复旧版本。\n" + error.localizedDescription)
    }
    discard()
  }
}
