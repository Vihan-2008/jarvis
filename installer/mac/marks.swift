// jarvis-marks: what JARVIS shows on a Mac's screen while it works in other apps, and nothing else.
//
// The line that says what JARVIS is doing, the ring where it clicks, and the ring and note round a button it points at.
// It decides nothing: jcc/overlay.py, which starts it, says what to draw and where, one line of JSON at a time. Each
// thing is a small window of its own that floats above everything, lets every click through to whatever is underneath
// and never takes the keyboard. It reads nothing from the screen and needs no permission. It stops when whoever started
// it closes its input or goes away.
//
// It is told (places are the Mac's points, counted from the top left corner of the main screen):
//   {"op": "put", "id": 3, "x": 10, "y": 20, "a": 1.0, "w": 200, "h": 40, "shapes": [...]}   shown there, this strong;
//                                          "w", "h" and "shapes" come only when the picture is new
//   {"op": "hide", "id": 3}   {"op": "close", "id": 3}
//   {"op": "measure", "n": 7, "text": "Save", "size": 13.5, "bold": true}      answered with {"n": 7, "w": .., "h": ..}
//   {"op": "sync", "n": 8}                 answered with {"n": 8} once everything before it is on (or off) the screen
//   {"op": "where", "n": 9}                answered with {"n": 9, "windows": [[left, top, width, height], ...]}: where macOS
//                                          itself says this program's windows are (for checking on a real Mac)
// A shape is ["box", x, y, w, h, radius, fill, line, width], ["circle", x, y, radius, fill, line, width] or
// ["text", words, x, y, size, colour, bold]; a colour is a number, 0xAARRGGBB, and 0 is none.
// First, and whenever it changes, it prints {"still": true or false}: has its owner asked macOS for less motion?
//
// Build:  swiftc -O -o jarvis-marks marks.swift

import AppKit
import QuartzCore

func answer(_ value: [String: Any]) {
    guard let data = try? JSONSerialization.data(withJSONObject: value, options: [.sortedKeys]), let line = String(data: data, encoding: .utf8) else { return }
    print(line)
    fflush(stdout)
}

func number(_ value: Any?) -> CGFloat {
    CGFloat((value as? NSNumber)?.doubleValue ?? 0)
}

func colour(_ value: Any?) -> NSColor? {
    let bits = (value as? NSNumber)?.uint32Value ?? 0
    if bits == 0 { return nil }
    func part(_ shift: UInt32) -> CGFloat { CGFloat((bits >> shift) & 0xFF) / 255 }
    return NSColor(srgbRed: part(16), green: part(8), blue: part(0), alpha: part(24))
}

func written(_ words: String, _ size: CGFloat, _ bold: Bool, _ ink: NSColor) -> NSAttributedString {
    NSAttributedString(string: words, attributes: [.font: NSFont.systemFont(ofSize: size, weight: bold ? .semibold : .regular), .foregroundColor: ink])
}

final class Picture: NSView {
    var shapes: [[Any]] = [] { didSet { needsDisplay = true } }
    override var isFlipped: Bool { true }
    override var isOpaque: Bool { false }

    override func draw(_ dirty: NSRect) {
        for shape in shapes {
            switch shape.first as? String {
            case "box" where shape.count == 9:
                let place = NSRect(x: number(shape[1]), y: number(shape[2]), width: number(shape[3]), height: number(shape[4]))
                let radius = max(0, min(number(shape[5]), place.width / 2, place.height / 2))
                paint(NSBezierPath(roundedRect: place, xRadius: radius, yRadius: radius), shape[6], shape[7], number(shape[8]))
            case "circle" where shape.count == 7:
                let radius = number(shape[3])
                let place = NSRect(x: number(shape[1]) - radius, y: number(shape[2]) - radius, width: radius * 2, height: radius * 2)
                paint(NSBezierPath(ovalIn: place), shape[4], shape[5], number(shape[6]))
            case "text" where shape.count == 7:
                guard let words = shape[1] as? String, let ink = colour(shape[5]) else { continue }
                written(words, number(shape[4]), (shape[6] as? NSNumber)?.boolValue ?? false, ink).draw(at: NSPoint(x: number(shape[2]), y: number(shape[3])))
            default:
                continue
            }
        }
    }

    private func paint(_ path: NSBezierPath, _ fill: Any, _ line: Any, _ width: CGFloat) {
        if let ink = colour(fill) {
            ink.setFill()
            path.fill()
        }
        if let ink = colour(line) {
            ink.setStroke()
            path.lineWidth = width
            path.stroke()
        }
    }
}

final class Marks: NSObject, NSApplicationDelegate {
    private var panels: [Int: NSPanel] = [:]

    func applicationDidFinishLaunching(_ notification: Notification) {
        sayMotion()
        NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(sayMotion),
                                                          name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil)
        Thread.detachNewThread { [weak self] in
            while let line = readLine() {
                guard let data = line.data(using: .utf8), let told = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }
                DispatchQueue.main.async { self?.take(told) }
            }
            DispatchQueue.main.async { exit(0) }
        }
    }

    @objc private func sayMotion() {
        answer(["still": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion])
    }

    private func panel(_ id: Int) -> NSPanel {
        if let known = panels[id] { return known }
        let made = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 4, height: 4), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        made.isOpaque = false
        made.backgroundColor = .clear
        made.hasShadow = false
        made.ignoresMouseEvents = true
        made.hidesOnDeactivate = false
        made.isReleasedWhenClosed = false
        made.animationBehavior = .none
        made.level = .screenSaver
        made.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        made.setAccessibilityElement(false)            // (never taken for the control that is being pointed at)
        let view = Picture()
        view.setAccessibilityElement(false)
        made.contentView = view
        panels[id] = made
        return made
    }

    private func take(_ told: [String: Any]) {
        let id = (told["id"] as? NSNumber)?.intValue ?? 0
        switch told["op"] as? String {
        case "put":
            let shown = panel(id)
            var size = shown.frame.size
            if told["w"] != nil { size = NSSize(width: number(told["w"]), height: number(told["h"])) }
            // (macOS counts a window's place up from the bottom of the main screen, which is always the first in the list)
            let whole = NSScreen.screens.first?.frame.height ?? 0
            shown.setFrame(NSRect(x: number(told["x"]), y: whole - number(told["y"]) - size.height, width: size.width, height: size.height), display: false)
            if let shapes = told["shapes"] as? [[Any]] { (shown.contentView as? Picture)?.shapes = shapes }
            shown.alphaValue = max(0, min(1, number(told["a"])))
            if !shown.isVisible { shown.orderFrontRegardless() }
        case "hide":
            panels[id]?.orderOut(nil)
        case "close":
            panels.removeValue(forKey: id)?.close()
        case "measure":
            let size = written(told["text"] as? String ?? "", number(told["size"]), (told["bold"] as? NSNumber)?.boolValue ?? false, .white).size()
            answer(["n": told["n"] ?? 0, "w": Double(size.width), "h": Double(size.height)])
        case "sync":
            CATransaction.flush()
            let n = told["n"] ?? 0
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { answer(["n": n]) }      // (three pictures of the screen later)
        case "where":
            let mine = ProcessInfo.processInfo.processIdentifier
            let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
            let places: [[Double]] = rows.compactMap { row in
                guard (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == mine, let box = row[kCGWindowBounds as String] as? NSDictionary,
                      let place = CGRect(dictionaryRepresentation: box as CFDictionary) else { return nil }
                return [Double(place.minX), Double(place.minY), Double(place.width), Double(place.height)]
            }
            answer(["n": told["n"] ?? 0, "windows": places])
        default:
            break
        }
    }
}

let app = NSApplication.shared
let marks = Marks()
app.setActivationPolicy(.accessory)                    // (no icon in the Dock, no menu of its own, never the app in front)
app.delegate = marks
app.run()
