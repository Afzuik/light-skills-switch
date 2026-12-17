import CryptoKit
import Foundation

@main
struct UpdateTests {
  static func rejected(_ action: () throws -> Void) {
    do {
      try action()
      fatalError("unexpected success")
    } catch {}
  }
  static func main() async throws {
    precondition(ReleaseVersion("3.10.0")! > ReleaseVersion("3.9.9")!)
    precondition(ReleaseVersion("3.4") == ReleaseVersion("3.4.0"))
    for bad in ["3.4.0-beta.1", "../3.4.0", "3.04.0", "4..1", "4.-1.0", "4.apple.0"] {
      precondition(ReleaseVersion(bad) == nil)
    }
    let version = ReleaseVersion("3.4.0")!
    let expected = try ReleaseClient.tag(version.page)
    precondition(expected == version)
    for path in [
      "https://example.org/tag/v3.4.0",
      "https://github.com/Afzuik/light-skills-switch/releases/tag/v3.4.0-preview",
    ] {
      rejected { _ = try ReleaseClient.tag(URL(string: path)!) }
    }
    let signer = Curve25519.Signing.PrivateKey()
    let hash = String(repeating: "7", count: 64)
    let line = hash + "  " + version.asset + "\n"
    let signature = try signer.signature(for: Data(line.utf8))
    let signed = Data((line + "# Ed25519 " + signature.base64EncodedString() + "\n").utf8)
    let key = signer.publicKey.rawRepresentation
    let checked = try ReleaseClient.verifiedDigest(signed, for: version, key: key)
    precondition(checked == hash)
    rejected { _ = try ReleaseClient.verifiedDigest(Data(line.utf8), for: version, key: key) }
    rejected {
      _ = try ReleaseClient.verifiedDigest(signed, for: ReleaseVersion("3.5.0")!, key: key)
    }
    rejected {
      _ = try ReleaseClient.verifiedDigest(
        signed, for: version, key: Curve25519.Signing.PrivateKey().publicKey.rawRepresentation)
    }
    var modified = signed
    modified[0] = 48
    rejected { _ = try ReleaseClient.verifiedDigest(modified, for: version, key: key) }
    print("Version comparison, trusted URLs, tamper and signature tests passed.")
    let args = CommandLine.arguments
    if args.contains("--live") {
      let latest = try await ReleaseClient.latest()
      print("Latest GitHub Release", latest)
      let url = try await ReleaseClient.download(latest)
      defer { try? FileManager.default.removeItem(at: url) }
      if let digest = args.dropFirst(2).first { try ReleaseClient.verify(url, digest: digest) }
      print("Download OK", try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? -1)
    } else if args.count == 3 {
      let dmg = URL(fileURLWithPath: args[1])
      let trust = try String(contentsOfFile: "Resources/UpdateKey.txt", encoding: .utf8)
      let version = ReleaseVersion(args[2])!
      let digest = try ReleaseClient.verifiedDigest(
        Data(contentsOf: dmg.appendingPathExtension("sha256")), for: version,
        key: Data(base64Encoded: trust.trimmingCharacters(in: .whitespacesAndNewlines))!)
      try await testInstall(dmg: dmg, digest: digest, version: version)
    }
  }
  @MainActor static func testInstall(dmg: URL, digest: String, version: ReleaseVersion) async throws
  {
    let fm = FileManager.default
    let scratch = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? fm.removeItem(at: scratch) }
    let app = scratch.appendingPathComponent("Fixture Test.app")
    let contents = app.appendingPathComponent("Contents")
    try fm.createDirectory(at: contents, withIntermediateDirectories: true)
    let info = [
      "CFBundleIdentifier": "local.edy.codexskillswitch", "CFBundleExecutable": "SkillSwitch",
      "CFBundleShortVersionString": "1.0.0",
    ]
    try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0).write(
      to: contents.appendingPathComponent("Info.plist"))
    func prepare() throws -> StagedUpdate {
      try StagedUpdate.prepare(dmg: dmg, digest: digest, version: version, destination: app)
    }
    rejected { try ReleaseClient.verify(dmg, digest: "bad") }
    rejected { try StagedUpdate.validateCurrent(app, version: ReleaseVersion("1.0.0")!) }
    let failed = try prepare()
    var attempted = false
    do {
      try await failed.install(version: version) { _ in
        attempted = true
        throw UpdateError("simulated launch failure")
      }
      fatalError("rollback not invoked")
    } catch {}
    let restored = try StagedUpdate.info(app)
    precondition(attempted && restored["CFBundleShortVersionString"] as? String == "1.0.0")
    let update = try prepare()
    try await update.install(version: version) { url in
      let after = try StagedUpdate.info(url)
      precondition(after["CFBundleShortVersionString"] as? String == version.description)
      precondition(
        fm.isExecutableFile(atPath: url.appendingPathComponent("Contents/MacOS/SkillSwitch").path))
    }
    rejected { try StagedUpdate.validateCurrent(app, version: version) }
    print("Signed DMG, staging, atomic replacement, rollback and downgrade prevention passed.")
  }
}
