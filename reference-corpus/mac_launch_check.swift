// Measure an actual Launch Services process before a corpus is opened.
import AppKit
import CoreGraphics
import Foundation

let app = URL(fileURLWithPath: CommandLine.arguments[1]).standardizedFileURL
let baseline = CommandLine.arguments.dropFirst(2).first == "--baseline"
let started = ProcessInfo.processInfo.systemUptime
func tick() { RunLoop.current.run(until: Date().addingTimeInterval(0.1)) }
func waitFor(_ predicate: () -> Bool) -> Bool {
    let end = ProcessInfo.processInfo.systemUptime + 35
    while ProcessInfo.processInfo.systemUptime < end {
        tick()
        if predicate() { return true }
    }
    return false
}
func ps(_ pid: Int32, _ fields: String) -> String {
    let p = Process(), pipe = Pipe()
    p.executableURL = URL(fileURLWithPath: "/bin/ps")
    p.arguments = ["-p", String(pid), "-o", fields]
    p.standardOutput = pipe
    try! p.run()
    p.waitUntilExit()
    return String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        .trimmingCharacters(in: .whitespacesAndNewlines)
}
func cpuSeconds(_ pid: Int32) -> Double {
    let parts = ps(pid,"time=").split(separator: ":")
    guard parts.count >= 2 else { fatalError("Missing process CPU time") }
    return parts.reduce(0.0) { $0 * 60 + Double($1)! }
}
func windows(_ pid: Int32) -> [[String:Any]] {
    let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements],
                                         kCGNullWindowID) as? [[String:Any]] ?? []
    return list.filter {
        guard $0[kCGWindowOwnerPID as String] as? Int32 == pid,
              $0[kCGWindowLayer as String] as? Int == 0,
              let b = $0[kCGWindowBounds as String] as? [String:CGFloat] else { return false }
        return (b["Width"] ?? 0) >= 300 && (b["Height"] ?? 0) >= 140
    }
}
let config = NSWorkspace.OpenConfiguration()
config.createsNewApplicationInstance = true
var launched: NSRunningApplication?
NSWorkspace.shared.openApplication(at: app, configuration: config) { application, error in
    if let error = error { fatalError(error.localizedDescription) }
    launched = application
}
guard waitFor({
    guard let application = launched else { return false }
    if application.isTerminated { fatalError("Application exited during startup") }
    return !windows(application.processIdentifier).isEmpty
}), let application = launched else { fatalError("No visible opening window") }
let pid = application.processIdentifier
let toWindow = ProcessInfo.processInfo.systemUptime - started
let initialCPU = cpuSeconds(pid)
let idleStart = ProcessInfo.processInfo.systemUptime
Thread.sleep(forTimeInterval: 20)
let elapsed = ProcessInfo.processInfo.systemUptime - idleStart
let idle = 100 * (cpuSeconds(pid) - initialCPU) / elapsed
let rss = Double(ps(pid, "rss="))! / 1024
let cmd = ps(pid, "command=")
let build = baseline ? "1.2.1 baseline" : "candidate"
print(String(format: "%@ visible_ms=%.0f startup_cpu_s=%.2f idle_cpu_percent=%.2f idle_seconds=%.1f rss_MiB=%.1f", build, toWindow*1000, initialCPU, idle, elapsed, rss))
if !baseline {
    guard !cmd.contains("python3.10"), cmd.contains("Contents/MacOS/ChineseReview"), idle < 10 else {
        fatalError("Expected an idle native launcher before corpus selection: " + cmd)
    }
    let file = FileManager.default.temporaryDirectory.appendingPathComponent("语料 样例.txt")
    try "中文分词测试。".write(to:file, atomically:true, encoding:.utf8)
    defer { try? FileManager.default.removeItem(at:file) }
    // A Finder Open With event and the native file chooser share startReview:.
    NSWorkspace.shared.open([file], withApplicationAt:app, configuration:NSWorkspace.OpenConfiguration()) { _, error in
        if let error = error { fatalError(error.localizedDescription) }
    }
    guard waitFor({
        let command = ps(pid,"command=")
        return command.contains("--open-corpus") && command.contains(file.lastPathComponent) && windows(pid).count >= 2
    }) else { fatalError("The chosen file did not reach the reviewer and its import dialog") }
    print("Selected UTF-8 corpus reached the import dialog in the same process.")
}
application.terminate()
if !waitFor({ application.isTerminated }) { fatalError("Test process did not quit") }
