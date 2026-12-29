// SPDX-License-Identifier: GPL-3.0-or-later
// Compile alongside InstallerCore.swift, separately from the shipped app.
import CryptoKit
import Foundation

@main
struct InstallerTests {
    static func check(_ condition: Bool, _ message: String) throws {
        if !condition { throw InstallerError(message) }
    }

    static func rejects(_ label: String, _ operation: () throws -> Void) throws {
        do { try operation() } catch { return }
        throw InstallerError("Unexpected success in \(label).")
    }

    static func main() {
        do { try run() } catch {
            FileHandle.standardError.write(Data("Test failed. \(error.localizedDescription)\n".utf8))
            exit(1)
        }
    }

    static func run() throws {
        let fm = FileManager.default
        let args = CommandLine.arguments
        let spec = URL(fileURLWithPath: args.count > 1 ? args[1] : "Release.json")
        let published = try Release.read(spec)
        let base = "https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/"
        try check(published.releaseURL.absoluteString == base + "tag/" + published.tag, "Wrong release URL")
        for part in published.parts {
            let expected = base + "download/" + published.tag + "/" + part.name
            try check(published.url(for: part).absoluteString == expected, "Wrong part URL")
        }
        let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at: root, withIntermediateDirectories: false)
        defer { try? fm.removeItem(at: root) }
        let sample = root.appendingPathComponent("sample.json")
        let blocks = [Data("start".utf8), Data("part2".utf8), Data("final".utf8)]
        let files = published.parts.prefix(3).map { root.appendingPathComponent($0.name) }
        try check(files.count == 3, "This fixture requires three parts")
        var config = try JSONSerialization.jsonObject(with: Data(contentsOf: spec)) as! [String: Any]
        var records = Array((config["parts"] as! [[String: Any]]).prefix(3))
        let whole = blocks.reduce(Data(), +)
        func hash(_ data: Data) -> String { Release.hex(SHA256.hash(data: data)) }
        config["archiveBytes"] = whole.count
        config["archiveSHA256"] = hash(whole)
        config["appBytes"] = 100
        for i in blocks.indices {
            records[i]["bytes"] = blocks[i].count
            records[i]["sha256"] = hash(blocks[i])
        }
        config["parts"] = records
        try JSONSerialization.data(withJSONObject: config).write(to: sample)
        let release = try Release.read(sample)
        try rejects("insufficient free space") { try release.ensureSpace(in: root, remaining: 1_000_000_000_000_000) }
        let partial = files[0].appendingPathExtension("crdownload")
        try Data("st".utf8).write(to: partial)
        try fm.createSymbolicLink(at: files[2], withDestinationURL: partial)
        let initial = try release.downloads(in: root)
        try check(initial[0].downloading && initial[0].received == 2 && initial[0].file == nil, "Partial download")
        try check(initial[2].file == nil && initial[2].received == 0, "Linked input")
        try fm.removeItem(at: files[2])
        try fm.removeItem(at: partial)
        let package = files[0].appendingPathExtension("download")
        try fm.createDirectory(at: package, withIntermediateDirectories: false)
        try Data("sta".utf8).write(to: package.appendingPathComponent(files[0].lastPathComponent))
        let safari = try release.downloads(in: root)
        try check(safari[0].file == nil && safari[0].downloading && safari[0].received == 3, "Safari download")
        try fm.removeItem(at: package)
        let firefox = files[1].appendingPathExtension("part")
        try blocks[1].write(to: firefox)
        try check(try release.downloads(in: root)[1].file == nil, "Browser still finalizing a file")
        try fm.removeItem(at: firefox)
        for (file, block) in zip(files, blocks) { try block.write(to: file) }
        let inputs = try release.downloads(in: root).compactMap(\.file)
        try check(inputs.map(\.lastPathComponent) == files.map(\.lastPathComponent), "Download order")
        let joined = root.appendingPathComponent("joined")
        try release.join(inputs, to: joined) { _ in }
        try check(try Data(contentsOf: joined) == whole, "Join contents")
        try rejects("existing output") { try release.join(inputs, to: joined) { _ in } }
        try rejects("missing part") { try release.join([], to: root.appendingPathComponent("empty")) { _ in } }
        try rejects("wrong order") { try release.join(inputs.reversed(), to: root.appendingPathComponent("order")) { _ in } }
        try check(try Data(contentsOf: joined) == whole, "Previous output changed")
        let dest = root.appendingPathComponent("test apps")
        try rejects("invalid ZIP") { _ = try release.install(inputs, in: dest) }
        try check(try fm.contentsOfDirectory(atPath: dest.path).isEmpty, "Failed unpack left staging data")
        try Data("wrong".utf8).write(to: files[1])
        try rejects("corruption") { _ = try release.install(inputs, in: dest) }
        try check(try fm.contentsOfDirectory(atPath: dest.path).isEmpty, "Failed verification left staging data")
        for suffix in [" (1)", " 2"] {
            let name = String(files[1].lastPathComponent.dropLast(5)) + suffix + ".vibe"
            let retry = root.appendingPathComponent(name)
            try blocks[1].write(to: retry)
            try fm.setAttributes([.modificationDate: Date(timeIntervalSinceNow: 5)], ofItemAtPath: retry.path)
            try check(try release.downloads(in: root)[1].file?.lastPathComponent == name, "Retry not selected")
            try fm.removeItem(at: retry)
        }
        let installed = dest.appendingPathComponent(Release.appName)
        try blocks[0].write(to: installed)
        try rejects("overwriting installed app") { _ = try release.install(inputs, in: dest) }
        try check(try Data(contentsOf: installed) == blocks[0], "Existing app changed")
        for (key, value) in [("archiveSHA256", "wrong"), ("tag", "v0.10.0/../../1"), ("version", "39.3")] {
            var malformed = config
            malformed[key] = value
            try JSONSerialization.data(withJSONObject: malformed).write(to: sample)
            try rejects("invalid \(key)") { _ = try Release.read(sample) }
        }
        config["parts"] = Array(records.reversed())
        try JSONSerialization.data(withJSONObject: config).write(to: sample)
        try rejects("reordered manifest") { _ = try Release.read(sample) }
        records[0]["name"] = "../../other.vibe"
        config["parts"] = records
        try JSONSerialization.data(withJSONObject: config).write(to: sample)
        try rejects("invalid filename") { _ = try Release.read(sample) }
        print("PASS partial downloads, symlinks, ordering, corruption, retries, staging and existing files")

        if args.count == 4 {
            let source = URL(fileURLWithPath: args[2]).standardizedFileURL
            let target = URL(fileURLWithPath: args[3]).standardizedFileURL
            let downloads = try published.downloads(in: source).compactMap(\.file)
            try check(downloads.count == published.parts.count, "The release parts are incomplete")
            let product = try published.install(downloads, in: target) { step, _ in
                if step != .checking { print(step) }
            }
            try check(try fm.contentsOfDirectory(atPath: target.path) == [Release.appName], "Unexpected staging files")
            try rejects("second installation") { _ = try published.install(downloads, in: target) }
            print("PASS full release restored, signature and pinned contents verified in \(product.lastPathComponent)")
        }
    }
}
