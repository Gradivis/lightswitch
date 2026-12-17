import Cocoa

// Prints the macOS virtual keycode of every key-down to stdout, one per line.
// Nothing else is read, stored or logged.
setvbuf(stdout, nil, _IOLBF, 0)

let mask = CGEventMask(1 << CGEventType.keyDown.rawValue)
guard let tap = CGEvent.tapCreate(
    tap: .cgSessionEventTap,
    place: .headInsertEventTap,
    options: .listenOnly,
    eventsOfInterest: mask,
    callback: { _, type, event, _ in
        if type == .keyDown {
            print(event.getIntegerValueField(.keyboardEventKeycode))
        }
        return Unmanaged.passUnretained(event)
    },
    userInfo: nil
) else {
    FileHandle.standardError.write("Cannot create event tap: grant Input Monitoring.\n".data(using: .utf8)!)
    exit(1)
}
let src = CFMachPortCreateRunLoopSource(kCFAllocatorDefault, tap, 0)
CFRunLoopAddSource(CFRunLoopGetCurrent(), src, .commonModes)
CGEvent.tapEnable(tap: tap, enable: true)
CFRunLoopRun()
