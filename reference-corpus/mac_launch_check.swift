// Check the newly extracted app through Launch Services and observe its actual window.
import AppKit
import CoreGraphics
import Foundation

let app = URL(fileURLWithPath: CommandLine.arguments[1]).standardizedFileURL
let configuration = NSWorkspace.OpenConfiguration()
configuration.createsNewApplicationInstance = true
let deadline = Date().addingTimeInterval(35)
var launched: NSRunningApplication?
var launchError: Error?
NSWorkspace.shared.openApplication(at: app, configuration: configuration) { application, error in
    launched = application
    launchError = error
}
while Date() < deadline {
    RunLoop.current.run(until: Date().addingTimeInterval(0.2))
    if let error = launchError { fatalError("Launch Services: " + error.localizedDescription) }
    guard let application = launched else { continue }
    if application.isTerminated { fatalError("The review app quit before displaying its window.") }
    let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                              kCGNullWindowID) as? [[String: Any]] ?? []
    let visible = windows.contains { window in
        guard window[kCGWindowOwnerPID as String] as? Int32 == application.processIdentifier,
              window[kCGWindowLayer as String] as? Int == 0,
              let bounds = window[kCGWindowBounds as String] as? [String: CGFloat] else { return false }
        return (bounds["Width"] ?? 0) >= 500 && (bounds["Height"] ?? 0) >= 350
    }
    if visible {
        print("Launch Services displayed the Chinese Review window (PID " + String(application.processIdentifier) + ").")
        application.terminate()
        exit(0)
    }
}
fatalError("No visible Chinese Review window appeared within 35 seconds.")
