// Maintainer-only signing tool. Private key material never enters the repository.
import CryptoKit
import Foundation
import Security

func fail(_ text: String) -> Never {
  FileHandle.standardError.write(Data((text + "\n").utf8))
  exit(1)
}
let service = "io.github.afzuik.light-skills-switch.updates"
let query: [String: Any] = [
  kSecClass as String: kSecClassGenericPassword,
  kSecAttrService as String: service, kSecAttrAccount as String: "Ed25519-v1",
]
var lookup = query
lookup[kSecReturnData as String] = true
var result: CFTypeRef?
let status = SecItemCopyMatching(lookup as CFDictionary, &result)
let key: Curve25519.Signing.PrivateKey
let args = Array(CommandLine.arguments.dropFirst())
if status == errSecItemNotFound && args == ["--init"] {
  key = Curve25519.Signing.PrivateKey()
  var entry = query
  entry[kSecAttrLabel as String] = "Light Skills Switch · Release Ed25519"
  entry[kSecValueData as String] = key.rawRepresentation
  entry[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
  let saved = SecItemAdd(entry as CFDictionary, nil)
  guard saved == errSecSuccess else { fail("无法将发布密钥保存到钥匙串（\(saved)）。") }
} else if status == errSecSuccess, let data = result as? Data {
  key = try Curve25519.Signing.PrivateKey(rawRepresentation: data)
} else {
  fail("无法使用本机钥匙串中的发布密钥（\(status)）。")
}
let publicKey = key.publicKey.rawRepresentation.base64EncodedString()
if args == ["--init"] {
  print(publicKey)
} else {
  guard args.count == 2, args[1] == publicKey else { fail("发布密钥与应用内的更新公钥不一致。") }
  let dmg = URL(fileURLWithPath: args[0])
  let digest = SHA256.hash(data: try Data(contentsOf: dmg, options: .mappedIfSafe))
    .map { String(format: "%02x", $0) }.joined()
  let record = "\(digest)  \(dmg.lastPathComponent)\n"
  let signature = try key.signature(for: Data(record.utf8))
  try (record + "# Ed25519 " + signature.base64EncodedString() + "\n")
    .write(to: dmg.appendingPathExtension("sha256"), atomically: true, encoding: .utf8)
}
