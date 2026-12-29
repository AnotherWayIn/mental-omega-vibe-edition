// SPDX-License-Identifier: GPL-3.0-or-later
// Local file operations shared by the Mac installer and its offline tests.
import CryptoKit
import Foundation

struct InstallerError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

struct Release: Decodable {
    struct Part: Decodable {
        let name: String
        let bytes: Int64
        let sha256: String
    }

    static let appName = "Mental Omega Vibe Edition.app"
    static let baseURL = URL(string: "https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/")!
    let version: String
    let tag: String
    let archiveBytes: Int64
    let archiveSHA256: String
    let appBytes: Int64
    let appFiles: Int
    let parts: [Part]
    let executableSHA256: String
    let sdlSHA256: String
    let resourcesSHA256: String
    let infoSHA256: String

    static func read(_ file: URL) throws -> Release {
        let release = try JSONDecoder().decode(Release.self, from: Data(contentsOf: file))
        let parts = release.parts
        let hashes = [release.archiveSHA256, release.executableSHA256, release.sdlSHA256,
                      release.resourcesSHA256, release.infoSHA256] + parts.map(\.sha256)
        guard !parts.isEmpty, parts.count <= 99,
              release.version.range(of: #"\A[0-9]+(?:\.[0-9]+)*\z"#, options: .regularExpression) != nil,
              release.tag.range(of: #"\Av[0-9]+(?:\.[0-9]+)*-[0-9]+(?:\.[0-9]+)*\z"#, options: .regularExpression) != nil,
              release.tag.hasSuffix("-" + release.version),
              parts.enumerated().allSatisfy({ index, part in
                  let suffix = String(format: "-%02d-of-%02d.vibe", index + 1, parts.count)
                  return part.name == "Vibe-" + release.version + suffix && part.bytes > 0 && part.bytes < 2_147_483_648
              }),
              hashes.allSatisfy({ $0.utf8.count == 64 && $0.allSatisfy { "0123456789abcdef".contains($0) } }),
              parts.reduce(0, { $0 + $1.bytes }) == release.archiveBytes,
              release.appBytes > 0, release.appBytes < 1_000_000_000_000, release.appFiles > 0 else {
            throw InstallerError("The installer’s release list is invalid. Download a fresh installer from GitHub.")
        }
        return release
    }

    var releaseURL: URL { Self.baseURL.appendingPathComponent("tag").appendingPathComponent(tag) }
    func url(for part: Part) -> URL {
        Self.baseURL.appendingPathComponent("download").appendingPathComponent(tag).appendingPathComponent(part.name)
    }

    // A browser may append “ (1)” or “ 2” when a download is retried.
    func downloads(in folder: URL) throws -> [Download] {
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
        return parts.map { part in
            let stem = String(part.name.dropLast(5))
            let renamed = "^" + NSRegularExpression.escapedPattern(for: stem) + #" (?:\([0-9]+\)|[0-9]+)\.vibe$"#
            var finished: [(URL, Date)] = []
            var bytes: Int64 = 0
            var pending = false
            for url in files where url.lastPathComponent.hasPrefix(stem) {
                var name = url.lastPathComponent
                let partial = [".download", ".crdownload", ".part"].first { name.hasSuffix($0) }
                if let suffix = partial { name.removeLast(suffix.count) }
                guard name == part.name || name.range(of: renamed, options: .regularExpression) != nil,
                      let attrs = try? FileManager.default.attributesOfItem(atPath: url.path),
                      let type = attrs[.type] as? FileAttributeType, type != .typeSymbolicLink else { continue }
                if partial != nil { pending = true }
                // Safari writes into a .download package. Read only the expected
                // regular file for progress. Never use the package as a complete part.
                if type == .typeDirectory, partial == ".download",
                   let child = try? FileManager.default.attributesOfItem(atPath: url.appendingPathComponent(name).path),
                   child[.type] as? FileAttributeType == .typeRegular, let count = child[.size] as? NSNumber {
                    bytes = max(bytes, min(part.bytes, count.int64Value))
                }
                guard type == .typeRegular, let count = attrs[.size] as? NSNumber else { continue }
                let length = count.int64Value
                if partial == nil && length == part.bytes {
                    finished.append((url, (attrs[.modificationDate] as? Date) ?? .distantPast))
                } else if length < part.bytes {
                    bytes = max(bytes, length)
                }
            }
            let chosen = finished.max(by: { $0.1 < $1.1 })?.0
            return Download(part: part, file: chosen, received: chosen == nil ? bytes : part.bytes,
                            downloading: pending && chosen == nil)
        }
    }

    // Never touch a pre-existing app or merge an install into an old directory.
    func install(_ inputs: [URL], in parent: URL,
                 progress: (Step, Double) -> Void = { _, _ in }) throws -> URL {
        let fm = FileManager.default
        let final = parent.appendingPathComponent(Self.appName, isDirectory: true)
        guard !Self.exists(final) else { throw InstallerError("An app already exists here. Choose another install folder.") }
        try fm.createDirectory(at: parent, withIntermediateDirectories: true)
        try ensureSpace(in: parent)
        let scratch = parent.appendingPathComponent(".vibe-\(UUID().uuidString)", isDirectory: true)
        try fm.createDirectory(at: scratch, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        defer { try? fm.removeItem(at: scratch) }
        let zip = scratch.appendingPathComponent("game.zip")
        try join(inputs, to: zip) { progress(.checking, $0) }
        try Task.checkCancellation()
        let extracted = scratch.appendingPathComponent("verified", isDirectory: true)
        progress(.unpacking, 0)
        try Self.run("/usr/bin/ditto", ["-x", "-k", "--qtn", zip.path, extracted.path],
                     error: "Couldn’t unpack the game. Check available disk space and try again.")
        let candidate = extracted.appendingPathComponent(Self.appName, isDirectory: true)
        try Task.checkCancellation()
        progress(.verifying, 0)
        try verify(candidate)
        try Task.checkCancellation()
        try fm.moveItem(at: candidate, to: final)
        return final
    }

    func ensureSpace(in directory: URL, remaining: Int64 = 0) throws {
        try Self.checkSpace(in: directory, minimum: archiveBytes + appBytes + remaining + 512_000_000)
    }

    static func checkSpace(in directory: URL, minimum: Int64) throws {
        // The purgeable-space estimate can be zero in restricted sessions.
        // Use the filesystem's actual free space, including on removable volumes.
        let attributes = try FileManager.default.attributesOfFileSystem(forPath: directory.path)
        guard let free = attributes[.systemFreeSize] as? NSNumber, free.int64Value < minimum else { return }
        let gb = (minimum + 999_999_999) / 1_000_000_000
        throw InstallerError("Allow at least \(gb) GB free for the game and temporary files, or choose a different drive.")
    }

    func join(_ inputs: [URL], to zip: URL, progress: (Double) -> Void) throws {
        guard inputs.count == parts.count else { throw InstallerError("Select the folder containing all the download parts.") }
        try Data().write(to: zip, options: .withoutOverwriting)
        let output = try FileHandle(forWritingTo: zip)
        defer { try? output.close() }
        var archive = SHA256()
        var count: Int64 = 0
        for (file, part) in Swift.zip(inputs, parts) {
            var length: Int64 = 0
            var hash = SHA256()
            let attrs = try FileManager.default.attributesOfItem(atPath: file.path)
            guard attrs[.type] as? FileAttributeType == .typeRegular else {
                throw InstallerError("Choose the original download for \(part.name).")
            }
            let input = try FileHandle(forReadingFrom: file)
            defer { try? input.close() }
            while let data = try input.read(upToCount: 4 * 1024 * 1024), !data.isEmpty {
                try Task.checkCancellation()
                length += Int64(data.count)
                guard length <= part.bytes else { throw InstallerError("Unexpected size for \(part.name). Download it again.") }
                hash.update(data: data)
                archive.update(data: data)
                try output.write(contentsOf: data)
                count += Int64(data.count)
                progress(Double(count) / Double(archiveBytes))
            }
            guard length == part.bytes, Self.hex(hash.finalize()) == part.sha256 else {
                throw InstallerError("\(file.lastPathComponent) failed verification. Download that part again from the release page.")
            }
        }
        guard count == archiveBytes, Self.hex(archive.finalize()) == archiveSHA256 else {
            throw InstallerError("The assembled archive differs from the release. Download a new installer.")
        }
        try output.synchronize()
    }

    func verify(_ app: URL) throws {
        let files = [
            "Info.plist": infoSHA256, "MacOS/MentalOmega": executableSHA256,
            "Frameworks/libSDL3.0.dylib": sdlSHA256, "_CodeSignature/CodeResources": resourcesSHA256
        ]
        let base = app.appendingPathComponent("Contents")
        let message = "The app doesn’t match build \(version). Keep your existing files and choose a new install folder."
        guard let attrs = try? FileManager.default.attributesOfItem(atPath: app.path),
              attrs[.type] as? FileAttributeType == .typeDirectory else { throw InstallerError(message) }
        let keys: [URLResourceKey] = [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey]
        guard let listing = FileManager.default.enumerator(at: app, includingPropertiesForKeys: keys) else {
            throw InstallerError(message)
        }
        var count = 0
        var size: Int64 = 0
        for case let url as URL in listing {
            try Task.checkCancellation()
            let values = try url.resourceValues(forKeys: Set(keys))
            guard values.isSymbolicLink != true else { throw InstallerError(message) }
            if values.isRegularFile == true && url.lastPathComponent != ".DS_Store" {
                count += 1
                size += Int64(values.fileSize ?? 0)
                guard count <= appFiles, size <= appBytes else { throw InstallerError(message) }
            }
        }
        guard count == appFiles, size == appBytes else { throw InstallerError(message) }
        for (name, expected) in files {
            let file = base.appendingPathComponent(name)
            guard file.resolvingSymlinksInPath().path == file.standardizedFileURL.path,
                  let data = try? Data(contentsOf: file, options: .mappedIfSafe),
                  Self.hex(SHA256.hash(data: data)) == expected else { throw InstallerError(message) }
        }
        guard FileManager.default.isExecutableFile(atPath: base.appendingPathComponent("MacOS/MentalOmega").path) else {
            throw InstallerError("This drive doesn’t preserve Mac app permissions. Choose a Mac-formatted drive.")
        }
        try Self.run("/usr/bin/codesign", ["--verify", "--deep", "--strict", app.path], error: message)
    }

    static func exists(_ file: URL) -> Bool {
        (try? FileManager.default.attributesOfItem(atPath: file.path)) != nil
    }

    static func hex(_ sha: SHA256.Digest) -> String {
        sha.map { String(format: "%02x", $0) }.joined()
    }

    private static func run(_ tool: String, _ arguments: [String], error: String) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = arguments
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        try process.run()
        while process.isRunning {
            if Task.isCancelled {
                process.terminate()
                process.waitUntilExit()
                throw CancellationError()
            }
            Thread.sleep(forTimeInterval: 0.15)
        }
        guard process.terminationStatus == 0 else { throw InstallerError(error) }
    }
}

struct Download {
    let part: Release.Part
    let file: URL?
    let received: Int64
    let downloading: Bool
}

enum Step { case checking, unpacking, verifying }
