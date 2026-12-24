// "Install JARVIS": the app a person double-clicks in the Mac download, and the window it shows.
//
// It asks nothing. It runs install.sh, which does the installing, and shows how far it is: the hologram fills from the
// bottom. install.sh says where it is in lines that start with "@@" (its tell function). When JARVIS's own window is
// there, this one goes away. Until something that was there is changed, it can be cancelled and leaves nothing behind.
//
// Everything it installs is inside it (Contents/Resources/jarvis-app: the app's files, install.sh and JARVIS's own
// Python), so it works wherever macOS runs it from: a download opened where it lies is run from a hidden, read-only copy
// of the app alone ("app translocation"), and anything beside the app would not be found.
//
//   JARVIS_INSTALL_ARGS (environment)   more options for install.sh (another folder, for instance): how GitHub's Mac
//                                       test installs. The window then closes by itself at the end, whatever happened,
//                                       and the exit code says whether it worked.
//   JARVIS_INSTALL_STAY                 with it, the window stays at the end after all (for a picture of it).
//
// Built by build_helper.sh for both kinds of Mac.

import AppKit
import QuartzCore

func paint(_ hex: Int) -> NSColor {
    NSColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: 1)
}
let back = paint(0x060608), ink = paint(0xf3f3f2), soft = paint(0xb4b4b3), holo = paint(0x7fb2ff), holoHover = paint(0xa3c8ff), onHolo = paint(0x101011)
let lift = paint(0x262628), liftHover = paint(0x343437), track = paint(0x262628), warn = paint(0xff9d8a), hoverQuiet = paint(0x1b1b1d)

let testArguments = ProcessInfo.processInfo.environment["JARVIS_INSTALL_ARGS"] ?? ""
let closesItself = !testArguments.isEmpty && ProcessInfo.processInfo.environment["JARVIS_INSTALL_STAY"] == nil
let reportFile = NSTemporaryDirectory() + "jarvis-install.log"

enum Outcome { case installed, cancelled, noSpace(Int), failed(String) }

// ------------------------------------------------------------------------------------------------------- the work
final class Installer {
    // (all called on the main thread)
    var at: (Double) -> Void = { _ in }
    var now: (String) -> Void = { _ in }
    var updating: () -> Void = {}
    var changing: () -> Void = {}
    var ended: (Outcome) -> Void = { _ in }

    private let process = Process()
    private let pipe = Pipe()
    private var rest = Data()
    private var log: FileHandle?
    private var cancelled = false, isChanging = false, why = "", space: Int?, lastWords: [String] = []

    func start() {
        guard let script = Bundle.main.resourcePath.map({ $0 + "/jarvis-app/install.sh" }), FileManager.default.fileExists(atPath: script) else {
            ended(.failed("Some of JARVIS's files are missing. Download JARVIS again, then open Install JARVIS."))
            return
        }
        FileManager.default.createFile(atPath: reportFile, contents: nil)
        log = FileHandle(forWritingAtPath: reportFile)
        process.executableURL = URL(fileURLWithPath: "/bin/bash")
        process.arguments = ["-c", "exec /bin/bash \"$0\" --quiet --progress --no-obsidian --wake-word --open " + testArguments, script]
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = pipe
        process.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async { self?.took(data) }
        }
        process.terminationHandler = { [weak self] _ in
            // (a moment for its last lines, which come by the other way)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self?.finish() }
        }
        do { try process.run() } catch { ended(.failed("The installer could not be started. \(error.localizedDescription)")) }
    }

    /// False when it is too late to stop.
    func cancel() -> Bool {
        if isChanging { return false }
        cancelled = true
        guard process.isRunning else { return true }
        // install.sh tidies up itself when it is told to stop, as soon as what it is running has stopped too.
        process.terminate()
        let children = Process()
        children.executableURL = URL(fileURLWithPath: "/usr/bin/pkill")
        children.arguments = ["-TERM", "-P", String(process.processIdentifier)]
        try? children.run()
        return true
    }

    private func took(_ data: Data) {
        rest.append(data)
        while let end = rest.firstIndex(of: 10) {
            let line = String(decoding: rest[rest.startIndex..<end], as: UTF8.self)
            rest = Data(rest[rest.index(after: end)...])
            read(line)
        }
    }

    private func read(_ line: String) {
        guard line.hasPrefix("@@") else {
            log?.write((line + "\n").data(using: .utf8)!)
            let words = line.trimmingCharacters(in: .whitespaces)
            if !words.isEmpty { lastWords = Array((lastWords + [words]).suffix(2)) }
            return
        }
        let parts = line.dropFirst(2).split(separator: " ", maxSplits: 1).map(String.init)
        let what = parts.first ?? "", more = parts.count > 1 ? parts[1] : ""
        switch what {
        case "at": if let number = Double(more) { at(number) }
        case "now": now(more)
        case "updating": updating()
        case "changing": if !cancelled { isChanging = true; changing() }
        case "problem": why = more
        case "space": space = Int(more)
        default: break
        }
    }

    private func finish() {
        try? log?.close()
        if process.terminationStatus == 0 { ended(.installed) }
        else if cancelled { ended(.cancelled) }
        else if let space = space { ended(.noSpace(space)) }
        else { ended(.failed(why.isEmpty ? lastWords.joined(separator: " ") : why.prefix(1).uppercased() + why.dropFirst())) }
    }
}

// --------------------------------------------------------------------------------------------------- what is seen
final class Hologram: NSView {
    private let dim = CALayer(), lit = CALayer(), mask = CAGradientLayer()

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        let picture = Bundle.main.image(forResource: "hologram")
        for (one, opacity) in [(dim, Float(0.18)), (lit, Float(1))] {
            one.contents = picture
            one.contentsGravity = .resizeAspect
            one.opacity = opacity
            one.frame = bounds
            layer?.addSublayer(one)
        }
        mask.frame = bounds
        mask.colors = [NSColor.white.cgColor, NSColor.clear.cgColor]
        mask.startPoint = CGPoint(x: 0.5, y: 0)                    // (a Mac's layers start at the bottom)
        mask.endPoint = CGPoint(x: 0.5, y: 1)
        lit.mask = mask
        fill(0)
        setAccessibilityElement(false)
    }
    required init?(coder: NSCoder) { nil }

    func fill(_ percent: Double) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let edge = percent / 100 * 1.06
        mask.locations = [NSNumber(value: edge - 0.06), NSNumber(value: max(0.0001, edge))]
        CATransaction.commit()
    }
}

final class Bar: NSView {
    private let front = CALayer()
    private(set) var percent = 0.0

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.backgroundColor = track.cgColor
        layer?.cornerRadius = 2
        front.backgroundColor = holo.cgColor
        front.cornerRadius = 2
        layer?.addSublayer(front)
        setAccessibilityElement(true)
        setAccessibilityRole(.progressIndicator)
        setAccessibilityLabel("Installing")
        setAccessibilityMinValue(0)
        setAccessibilityMaxValue(100)
    }
    required init?(coder: NSCoder) { nil }

    func fill(_ value: Double) {
        percent = value
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        front.frame = CGRect(x: 0, y: 0, width: bounds.width * CGFloat(value / 100), height: bounds.height)
        CATransaction.commit()
        setAccessibilityValue(Int(value))
    }
}

final class Choice: NSButton {
    enum Kind { case main, other, quiet }
    private let kind: Kind, pressed: () -> Void
    private var over = false { didSet { needsDisplay = true } }

    init(_ words: String, _ kind: Kind, _ pressed: @escaping () -> Void) {
        self.kind = kind
        self.pressed = pressed
        super.init(frame: .zero)
        title = words
        isBordered = false
        bezelStyle = .regularSquare
        target = self
        action = #selector(press)
        if kind == .main { keyEquivalent = "\r" }
        translatesAutoresizingMaskIntoConstraints = false
        heightAnchor.constraint(equalToConstant: 44).isActive = true
        widthAnchor.constraint(equalToConstant: ceil(text.size().width) + (kind == .quiet ? 28 : 44)).isActive = true
        focusRingType = .exterior
    }
    required init?(coder: NSCoder) { nil }

    @objc private func press() { pressed() }

    private var text: NSAttributedString {
        NSAttributedString(string: title, attributes: [.font: NSFont.systemFont(ofSize: 14, weight: kind == .main ? .semibold : .medium),
                                                       .foregroundColor: kind == .main ? onHolo : kind == .other ? ink : soft])
    }

    override var acceptsFirstResponder: Bool { true }              // (the Tab key reaches it whatever the Mac's own setting)
    override var canBecomeKeyView: Bool { true }
    override var focusRingMaskBounds: NSRect { bounds }
    override func drawFocusRingMask() { NSBezierPath(roundedRect: bounds, xRadius: 11, yRadius: 11).fill() }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        trackingAreas.forEach(removeTrackingArea)
        addTrackingArea(NSTrackingArea(rect: bounds, options: [.mouseEnteredAndExited, .activeInKeyWindow, .inVisibleRect], owner: self))
    }
    override func mouseEntered(with event: NSEvent) { over = true }
    override func mouseExited(with event: NSEvent) { over = false }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .pointingHand) }

    override func draw(_ dirtyRect: NSRect) {
        let color: NSColor? = kind == .main ? (over ? holoHover : holo) : kind == .other ? (over ? liftHover : lift) : (over ? hoverQuiet : nil)
        if let color = color {
            color.withAlphaComponent(isHighlighted ? 0.8 : 1).setFill()
            NSBezierPath(roundedRect: bounds, xRadius: 11, yRadius: 11).fill()
        }
        let size = text.size()
        text.draw(at: NSPoint(x: (bounds.width - size.width) / 2, y: (bounds.height - size.height) / 2))
    }
}

// ------------------------------------------------------------------------------------------------------ the window
final class Main: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 560, height: 520),
                          styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView], backing: .buffered, defer: false)
    let figure = Hologram(frame: NSRect(x: 0, y: 0, width: 252, height: 252))
    let bar = Bar(frame: NSRect(x: 0, y: 0, width: 340, height: 4))
    let heading = NSTextField(wrappingLabelWithString: ""), say = NSTextField(wrappingLabelWithString: "")
    let buttons = NSStackView()
    let page = NSStackView()
    var work: Installer?
    var busy = false, isUpdating = false, stopping = false, closing = false
    var target = 0.0, shown = 0.0, step = "Getting ready"
    var last = CACurrentMediaTime()
    var clock: Timer?
    var worked = false
    var activity: NSObjectProtocol?

    func applicationDidFinishLaunching(_ note: Notification) {
        window.title = "Install JARVIS"
        window.titlebarAppearsTransparent = true
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = back
        window.isMovableByWindowBackground = true
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.standardWindowButton(.zoomButton)?.isEnabled = false

        heading.font = .systemFont(ofSize: 27, weight: .semibold)
        heading.textColor = ink
        say.font = .systemFont(ofSize: 14)
        say.textColor = soft
        for label in [heading, say] {
            label.alignment = .center
            label.isSelectable = false
            label.preferredMaxLayoutWidth = 450
            label.translatesAutoresizingMaskIntoConstraints = false
            label.widthAnchor.constraint(lessThanOrEqualToConstant: 460).isActive = true
        }
        for (view, size) in [(figure as NSView, NSSize(width: 252, height: 252)), (bar, NSSize(width: 340, height: 4))] {
            view.translatesAutoresizingMaskIntoConstraints = false
            view.widthAnchor.constraint(equalToConstant: size.width).isActive = true
            view.heightAnchor.constraint(equalToConstant: size.height).isActive = true
        }
        buttons.orientation = .horizontal
        buttons.spacing = 10
        page.orientation = .vertical
        page.alignment = .centerX
        page.spacing = 0
        page.translatesAutoresizingMaskIntoConstraints = false
        for view in [figure, heading, say, bar, buttons] { page.addArrangedSubview(view) }
        page.setCustomSpacing(8, after: figure)
        page.setCustomSpacing(8, after: heading)
        page.setCustomSpacing(22, after: say)
        page.setCustomSpacing(20, after: bar)
        page.detachesHiddenViews = true
        let content = window.contentView!
        content.addSubview(page)
        NSLayoutConstraint.activate([page.centerXAnchor.constraint(equalTo: content.centerXAnchor),
                                     page.topAnchor.constraint(equalTo: content.topAnchor, constant: 54)])
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        let clock = Timer(timeInterval: 1.0 / 60, repeats: true) { [weak self] _ in self?.frame() }
        RunLoop.main.add(clock, forMode: .common)
        self.clock = clock
        start()
    }

    func show(_ title: String, _ words: String, working: Bool, bad: Bool = false) {
        heading.stringValue = title
        say.stringValue = words
        say.textColor = bad ? warn : soft
        bar.isHidden = !working
        buttons.arrangedSubviews.forEach { $0.removeFromSuperview() }
        NSAccessibility.post(element: NSApp as Any, notification: .announcementRequested,
                             userInfo: [.announcement: title + ". " + words, .priority: NSAccessibilityPriorityLevel.high.rawValue])
    }

    func showWorking() {
        show(isUpdating ? "Updating JARVIS" : "Installing JARVIS", isUpdating ? "Your chats and settings stay as they are" : step, working: true)
        buttons.addArrangedSubview(Choice("Cancel", .quiet) { [weak self] in self?.stop() })
    }

    /// False when it is too late to stop.
    @discardableResult func stop() -> Bool {
        guard let work = work, work.cancel() else { return false }
        stopping = true
        show("Cancelling", "One moment", working: true)
        return true
    }

    func start() {
        busy = true
        stopping = false
        isUpdating = false
        target = 0
        shown = 0
        step = "Getting ready"
        showWorking()
        activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Installing JARVIS")
        let work = Installer()
        self.work = work
        work.at = { [weak self] in guard let me = self else { return }; me.target = max(me.target, $0) }
        work.now = { [weak self] in
            guard let me = self else { return }
            me.step = $0
            if !me.isUpdating && !me.stopping { me.say.stringValue = $0 }
        }
        work.updating = { [weak self] in
            guard let me = self else { return }
            me.isUpdating = true
            if !me.stopping { me.showWorking() }
        }
        work.changing = { [weak self] in self?.buttons.arrangedSubviews.forEach { $0.removeFromSuperview() } }
        work.ended = { [weak self] in self?.finished($0) }
        work.start()
    }

    func finished(_ outcome: Outcome) {
        work = nil
        if let activity = activity { ProcessInfo.processInfo.endActivity(activity) }
        activity = nil
        if case .installed = outcome {
            worked = true
            target = 100
            say.stringValue = "Opening JARVIS"
            leave()
            return
        }
        busy = false
        if closing || closesItself {
            if case .failed(let why) = outcome { FileHandle.standardError.write(("Not installed: " + why + "\n").data(using: .utf8)!) }
            quit()
            return
        }
        target = 0
        shown = 0
        let title = isUpdating ? "JARVIS was not updated" : "JARVIS was not installed"
        let kept = isUpdating ? "The JARVIS you had is still there." : "Everything copied so far was removed."
        let again = { [weak self] in self?.start() ?? () }
        switch outcome {
        case .noSpace(let missing):
            show("JARVIS needs a little more space", "Free up \((missing / 10 + 1) * 10) MB on this Mac, then try again.", working: false, bad: true)
            buttons.addArrangedSubview(Choice("Try again", .main, again))
        case .failed(let why):
            show(title, String(why.prefix(260)) + "\n" + kept, working: false, bad: true)
            buttons.addArrangedSubview(Choice("Try again", .main, again))
            buttons.addArrangedSubview(Choice("Open the report", .other) { NSWorkspace.shared.open(URL(fileURLWithPath: reportFile)) })
        default:
            show(title, kept, working: false)
            buttons.addArrangedSubview(Choice(isUpdating ? "Update JARVIS" : "Install JARVIS", .main, again))
        }
        buttons.addArrangedSubview(Choice("Close", .quiet) { [weak self] in self?.quit() })
        window.makeFirstResponder(buttons.arrangedSubviews.first)
        if !NSApp.isActive { NSApp.requestUserAttention(.informationalRequest) }
    }

    func leave() {
        // JARVIS is starting: this window stays until JARVIS's own is there, so there is never nothing on the screen.
        let since = Date()
        let look = Timer(timeInterval: 0.15, repeats: true) { [weak self] timer in
            guard let me = self else { return }
            if me.shown < 99.5 || (testArguments.isEmpty && Date().timeIntervalSince(since) < 25 && !me.jarvisIsThere()) { return }
            timer.invalidate()
            me.busy = false
            NSAnimationContext.runAnimationGroup({ context in
                context.duration = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? 0 : 0.18
                me.window.animator().alphaValue = 0
            }, completionHandler: { me.quit() })
        }
        RunLoop.main.add(look, forMode: .common)
    }

    func jarvisIsThere() -> Bool {
        let there = Set(NSRunningApplication.runningApplications(withBundleIdentifier: "local.jarvis.desktop").map { Int($0.processIdentifier) })
        guard !there.isEmpty, let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else { return false }
        return windows.contains { there.contains($0[kCGWindowOwnerPID as String] as? Int ?? -1) && ($0[kCGWindowLayer as String] as? Int ?? 1) == 0 }
    }

    func frame() {
        // What is shown follows what is done smoothly, and creeps on a little while a long step says nothing.
        let time = CACurrentMediaTime()
        let seconds = min(0.1, time - last)
        last = time
        if busy && target > 0 && target < 97 { target += min(0.5 * seconds, 97 - target) }
        let before = shown
        if NSWorkspace.shared.accessibilityDisplayShouldReduceMotion || abs(target - shown) < 0.05 { shown = target }
        else { shown += (target - shown) * (1 - exp(-seconds * (target >= 100 ? 9 : 5))) }
        if shown == before && bar.percent == shown { return }
        bar.fill(shown)
        figure.fill(shown)
    }

    func quit() {
        fflush(stdout)
        exit(worked ? 0 : 1)
    }

    // Closing the window, or Quit: cancelled first when it is at work, and finished first when it is too late for that.
    func close() {
        if !busy { quit() }
        if stopping || stop() { closing = true }
    }
    func windowShouldClose(_ sender: NSWindow) -> Bool { close(); return false }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply { close(); return .terminateCancel }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { window.makeKeyAndOrderFront(nil); return true }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let menu = NSMenu(), first = NSMenuItem(), items = NSMenu()
items.addItem(withTitle: "Hide Install JARVIS", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
items.addItem(withTitle: "Quit Install JARVIS", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
first.submenu = items
menu.addItem(first)
app.mainMenu = menu
let main = Main()
app.delegate = main
app.run()
