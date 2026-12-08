import AppKit
import CoreGraphics
import Vision
import Foundation

let args = CommandLine.arguments
if args[1] == "ocr" {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    let handler = VNImageRequestHandler(url: URL(fileURLWithPath: args[2]))
    try handler.perform([request])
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