// SPDX-License-Identifier: GPL-3.0-or-later
import AppKit
import SwiftUI

@MainActor final class Setup: ObservableObject {
    enum Phase { case start, finding, receiving, checking, unpacking, verifying, launching, stopped, installed }
    @Published var phase: Phase = .start
    @Published var progress = 0.0
    @Published var message = ""
    @Published var downloads: URL
    @Published var destination: URL
    @Published var completed = 0
    @Published var cancelling = false
    let release: Release?
    @Published private var job: Task<Void, Never>?
    private var finishQuit = false

    init() {
        let home = FileManager.default.homeDirectoryForCurrentUser
        downloads = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
            ?? home.appendingPathComponent("Downloads")
        destination = home.appendingPathComponent("Applications", isDirectory: true)
        release = Bundle.main.url(forResource: "Release", withExtension: "json").flatMap { try? Release.read($0) }
        if release == nil {
            phase = .stopped
            message = "The release list is missing or unreadable. Download the installer again from GitHub."
        }
    }

    var busy: Bool { job != nil }
    var product: URL { destination.appendingPathComponent(Release.appName, isDirectory: true) }
    var title: String {
        if cancelling { return "Stopping installation…" }
        switch phase {
        case .start: return Release.exists(product) ? "Ready to play?" : "Install on this Mac"
        case .finding: return "Finding existing downloads"
        case .receiving: return "Downloading game files"
        case .checking: return "Checking downloads"
        case .unpacking: return "Unpacking the game"
        case .verifying: return "Verifying the app"
        case .launching: return "Opening the game"
        case .stopped: return "Installation paused"
        case .installed: return "The game is installed"
        }
    }

    var detail: String {
        if cancelling { return "Removing temporary files. Completed downloads will be kept for next time." }
        switch phase {
        case .start:
            if Release.exists(product) {
                return "We’ll check the existing app before opening it. To install a separate copy, choose another destination."
            }
            return "We’ll download three game files, check them and open the game. No GitHub account is needed."
        case .finding:
            return "Checking for game files you’ve already downloaded. Only missing or damaged files will be downloaded."
        case .receiving:
            return "Leave this window open. Each file is checked before it’s saved. The game will open when installation finishes."
        case .checking: return "Each part and the full archive must match the release checksums."
        case .unpacking: return "Keep the Mac awake while the game files are copied. This can take a few minutes."
        case .verifying: return "Checking the app, its resources and its local signature before opening."
        case .launching: return "macOS may ask for permission the first time you open the game."
        case .stopped, .installed: return message
        }
    }

    func choose(_ isSource: Bool) {
        guard !busy else { return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        panel.directoryURL = isSource ? downloads : destination
        panel.prompt = isSource ? "Use Downloads" : "Install Here"
        panel.message = isSource ? "Choose where to save or find your .vibe files." : "Choose a folder for the game."
        guard panel.runModal() == .OK, let selected = panel.url, !busy else { return }
        if isSource {
            downloads = selected.resolvingSymlinksInPath()
        } else {
            destination = selected.resolvingSymlinksInPath()
        }
        phase = .start
    }

    func showRelease() {
        NSWorkspace.shared.open(release?.releaseURL ?? Release.baseURL)
    }

    func cancel() {
        guard let job else { return }
        cancelling = true
        job.cancel()
    }

    func quit() -> NSApplication.TerminateReply {
        guard busy else { return .terminateNow }
        finishQuit = true
        cancel()
        return .terminateLater
    }

    func start() {
        guard job == nil, let release else { return }
        progress = 0
        completed = 0
        message = ""
        job = Task {
            defer {
                job = nil
                cancelling = false
                if finishQuit { NSApp.reply(toApplicationShouldTerminate: true) }
            }
            do {
                let directory = destination
                let source = downloads
                let existing = product
                let alreadyInstalled = Release.exists(existing)
                let folders = alreadyInstalled ? [directory] : [directory, source]
                guard !folders.flatMap(\.pathComponents).contains(where: { $0.lowercased().hasSuffix(".app") }) else {
                    throw InstallerError("Choose folders outside any existing app.")
                }
                try Task.checkCancellation()
                phase = alreadyInstalled ? .verifying : .finding
                progress = 0
                let task = Task.detached(priority: .userInitiated) {
                    if alreadyInstalled {
                        try release.verify(existing)
                        return existing
                    }
                    let inputs = try release.collect(in: source, installingIn: directory, progress: { ready, fraction in
                        DispatchQueue.main.async {
                            self.phase = .receiving
                            self.completed = ready
                            self.progress = fraction
                        }
                    })
                    try Task.checkCancellation()
                    var last = -1
                    return try release.install(inputs, in: directory) { step, amount in
                        let percent = Int(amount * 100)
                        if step == .checking && last == percent { return }
                        last = percent
                        DispatchQueue.main.async {
                            switch step {
                            case .checking: self.phase = .checking
                            case .unpacking: self.phase = .unpacking
                            case .verifying: self.phase = .verifying
                            }
                            self.progress = amount
                        }
                    }
                }
                let verified = try await withTaskCancellationHandler {
                    try await task.value
                } onCancel: { task.cancel() }
                try Task.checkCancellation()
                phase = .launching
                do {
                    let settings = NSWorkspace.OpenConfiguration()
                    settings.activates = true
                    _ = try await NSWorkspace.shared.openApplication(at: verified, configuration: settings)
                    message = "Open the game from the selected folder next time. You can now discard the .vibe downloads."
                    phase = .installed
                    if !finishQuit { DispatchQueue.main.async { NSApp.terminate(nil) } }
                } catch {
                    message = "Open the app in Finder. If macOS requests approval, review it in System Settings → Privacy & Security."
                    phase = .installed
                }
            } catch is CancellationError {
                phase = .start
            } catch {
                message = error.localizedDescription
                phase = .stopped
            }
        }
    }
}

@MainActor final class CloseDelegate: NSObject, NSApplicationDelegate {
    weak var model: Setup?
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        model?.quit() ?? .terminateNow
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

private struct PlayButton: ButtonStyle {
    let accent: Color
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 14, weight: .bold))
            .foregroundColor(Color(red: 0.04, green: 0.11, blue: 0.14))
            .padding(.horizontal, 18).frame(height: 36)
            .background(accent, in: RoundedRectangle(cornerRadius: 10))
            .opacity(!enabled ? 0.45 : (configuration.isPressed ? 0.75 : 1))
    }
}

struct InstallPanel: View {
    @ObservedObject var model: Setup
    private let accent = Color(red: 0.56, green: 0.94, blue: 0.86)
    private let secondary = Color(red: 0.75, green: 0.79, blue: 0.87)
    private var bar: some View {
        VStack(spacing: 8) {
            if model.phase == .receiving || model.phase == .checking {
                HStack {
                    if model.phase == .receiving {
                        Text("\(model.completed) of \(model.release?.parts.count ?? 0) files ready")
                    } else { Text("SHA-256") }
                    Spacer()
                    Text("\(Int(model.progress * 100))%")
                }.font(.system(size: 12, weight: .semibold, design: .monospaced)).foregroundColor(accent)
                ProgressView(value: model.progress).tint(accent)
            } else if model.busy {
                ProgressView().controlSize(.small)
            } else {
                HStack {
                    Image(systemName: model.phase == .stopped ? "exclamationmark.triangle" : "internaldrive")
                    Text(Release.exists(model.product) ? "Existing app found. No download needed." :
                         "6.42 GB download   ·   Allow 23 GB free").fontWeight(.medium)
                    Spacer()
                }.foregroundColor(secondary)
            }
        }.frame(height: 42)
    }

    private func folder(_ source: Bool) -> some View {
        let location = source ? model.downloads : model.destination
        return HStack(spacing: 8) {
            Text(source ? "Downloads" : "Install in").foregroundColor(secondary).frame(width: 78, alignment: .leading)
            Image(systemName: "folder").foregroundColor(accent)
            Text((location.path as NSString).abbreviatingWithTildeInPath)
                .lineLimit(1).truncationMode(.middle).help(location.path)
            Spacer()
            Button("Choose…") { model.choose(source) }
                .accessibilityLabel(source ? "Choose downloads folder" : "Choose install folder")
                .disabled(model.busy)
        }.frame(height: 26)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 16) {
                Image(nsImage: NSApplication.shared.applicationIconImage)
                    .resizable().interpolation(.high).frame(width: 84, height: 84)
                VStack(alignment: .leading, spacing: 5) {
                    Text("MENTAL OMEGA").font(.system(size: 25, weight: .heavy, design: .rounded)).tracking(0.9)
                    Text("VIBE EDITION").font(.system(size: 13, weight: .bold)).tracking(4).foregroundColor(accent)
                }
                Spacer()
                Text(model.release?.version ?? "Mac")
                    .font(.system(size: 14, weight: .medium, design: .monospaced))
                    .padding(.horizontal, 10).padding(.vertical, 6)
                    .background(.white.opacity(0.08), in: Capsule())
            }
            Divider().padding(.vertical, 18)
            Text(model.title).font(.system(size: 21, weight: .bold))
            Text(model.detail).foregroundColor(secondary).font(.system(size: 14))
                .lineSpacing(3).frame(maxWidth: .infinity, minHeight: 70, alignment: .leading)
                .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
            bar
            VStack(spacing: 5) { folder(true); folder(false) }
                .padding(14).background(.black.opacity(0.22), in: RoundedRectangle(cornerRadius: 12))
                .padding(.vertical, 14)
            HStack(spacing: 12) {
                Button("GitHub Release") { model.showRelease() }.buttonStyle(.link)
                Spacer()
                if model.phase == .installed {
                    Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([model.product]) }
                } else if model.busy {
                    Button("Cancel") { model.cancel() }.disabled(model.cancelling || model.phase == .launching)
                } else {
                    Button(action: model.start) {
                        Label(Release.exists(model.product) ? "Open Game" : "Install & Play", systemImage: "play.fill")
                    }
                    .buttonStyle(PlayButton(accent: accent))
                    .keyboardShortcut(.defaultAction).disabled(model.release == nil)
                }
            }.frame(height: 40)
        }
        .padding(.horizontal, 29).padding(.top, 35).padding(.bottom, 22).frame(width: 536)
        .foregroundColor(.white)
        .background(LinearGradient(colors: [Color(red: 0.13, green: 0.14, blue: 0.23),
                                            Color(red: 0.06, green: 0.08, blue: 0.14)],
                                   startPoint: .topLeading, endPoint: .bottomTrailing).ignoresSafeArea())
        .preferredColorScheme(.dark)
    }
}

@main
struct InstallerApp: App {
    @StateObject private var model = Setup()
    @NSApplicationDelegateAdaptor(CloseDelegate.self) private var delegate
    var body: some Scene {
        Window("Install Vibe Edition", id: "setup") {
            InstallPanel(model: model).onAppear {
                delegate.model = model
                NSApp.activate(ignoringOtherApps: true)
            }
        }
        .windowStyle(.hiddenTitleBar).windowResizability(.contentSize)
    }
}
