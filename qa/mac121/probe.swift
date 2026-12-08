import AppKit
import CoreGraphics
import Vision
import Foundation

let args = CommandLine.arguments
if ["ocr","allow-download"].contains(args[1]) {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    let handler = VNImageRequestHandler(url: URL(fileURLWithPath: args[2]))
    try handler.perform([request])
    if args[1] == "allow-download" {
        let observations = request.results ?? []
        let labels = observations.compactMap { $0.topCandidates(1).first?.string }
        print("Safari sheet:", labels.joined(separator:" | "))
        guard labels.joined(separator:" ").contains("allow downloads on"),
              labels.joined(separator:" ").contains("githubusercontent.com"),
              let allow = observations.first(where: { $0.topCandidates(1).first?.string == "Allow" }) else {
            print("No matching Safari release download prompt")
            exit(0)
        }
        let bounds = CGDisplayBounds(CGMainDisplayID())
        let point = CGPoint(x: allow.boundingBox.midX*bounds.width, y:(1-allow.boundingBox.midY)*bounds.height)
        let src = CGEventSource(stateID:.hidSystemState)
        for t in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] {
            CGEvent(mouseEventSource:src, mouseType:t, mouseCursorPosition:point, mouseButton:.left)?.post(tap:.cghidEventTap)
            Thread.sleep(forTimeInterval:0.1)
        }
        print("Clicked Allow for the Safari release asset download.")
        exit(0)
    }
    for observation in request.results ?? [] {
        print(observation.topCandidates(1).first?.string ?? "")
    }
} else {
    let app = URL(fileURLWithPath: args[2]).standardizedFileURL
    let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements],
                                              kCGNullWindowID) as? [[String:Any]] ?? []
    for process in NSWorkspace.shared.runningApplications {
        let pid = process.processIdentifier
        let name = process.localizedName ?? "?"
        let exe = process.executableURL?.path ?? ""
        let bundle = process.bundleURL?.standardizedFileURL.path ?? ""
        let matching = bundle == app.path || exe.hasPrefix(app.path + "/")
        let visible = windows.contains { w in
            guard w[kCGWindowOwnerPID as String] as? Int32 == pid, w[kCGWindowLayer as String] as? Int == 0,
            let b = w[kCGWindowBounds as String] as? [String:CGFloat] else { return false }
            return (b["Width"] ?? 0) >= 500 && (b["Height"] ?? 0) >= 350
        }
        if matching || name.contains("CoreServicesUI") || name.contains("SecurityAgent") {
            print("process", name, "pid", pid, "window", visible, "match", matching)
        }
        if matching && visible { print("REVIEW_WINDOW_VISIBLE") }
    }
}