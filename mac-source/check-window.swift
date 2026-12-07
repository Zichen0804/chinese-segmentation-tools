import CoreGraphics
import Foundation

let pid = Int(CommandLine.arguments[1])!
for _ in 0..<100 {
    let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                          kCGNullWindowID) as? [[String: Any]] ?? []
    if list.contains(where: {
        guard $0[kCGWindowOwnerPID as String] as? Int == pid,
              $0[kCGWindowLayer as String] as? Int == 0,
              let bounds = $0[kCGWindowBounds as String] as? [String: CGFloat] else { return false }
        return (bounds["Width"] ?? 0) >= 500 && (bounds["Height"] ?? 0) >= 350
    }) {
        print("Source launcher displayed the review window.")
        exit(0)
    }
    Thread.sleep(forTimeInterval: 0.2)
}
fatalError("No visible review window appeared.")
