import Cocoa

// Prints the macOS virtual keycode of every key-down to stdout, one per line.
// Nothing else is read, stored or logged.
setvbuf(stdout, nil, _IOLBF, 0)

// Modifier keys send flagsChanged, not keyDown, on both press and release. These are the IOKit
// per-side device bits (NX_DEVICE*KEYMASK) for each modifier keycode; a set bit means pressed.
let modifierBits: [Int64: UInt64] = [
    59: 0x0001, 62: 0x2000,   // left, right Control
    56: 0x0002, 60: 0x0004,   // left, right Shift
    55: 0x0008, 54: 0x0010,   // left, right Command
    58: 0x0020, 61: 0x0040,   // left, right Option
]
let capsLock: Int64 = 57      // one flagsChanged per press, whichever way it toggles

// With "standard function keys" off (and Karabiner's virtual Apple keyboard), F-keys, media and
// brightness keys arrive as system-defined aux-control events (subtype 8), not keyDown. Printed as
// SYSDEFINED + NX_KEYTYPE_* so they cannot collide with a virtual keycode.
let systemDefined = CGEventType(rawValue: 14)!
let SYSDEFINED = 1000

let mask = CGEventMask(1 << CGEventType.keyDown.rawValue) | CGEventMask(1 << CGEventType.flagsChanged.rawValue)
    | CGEventMask(1 << systemDefined.rawValue)
guard let tap = CGEvent.tapCreate(
    tap: .cgSessionEventTap,
    place: .headInsertEventTap,
    options: .listenOnly,
    eventsOfInterest: mask,
    callback: { _, type, event, _ in
        if type == systemDefined {
            if let ns = NSEvent(cgEvent: event), ns.subtype.rawValue == 8 {
                let keyType = (ns.data1 & 0xFFFF0000) >> 16
                let isDown = (ns.data1 & 0xFF00) >> 8 == 0x0A
                let isRepeat = ns.data1 & 0x1 != 0
                if isDown && !isRepeat {
                    print(SYSDEFINED + keyType)
                }
            }
            return Unmanaged.passUnretained(event)
        }
        let code = event.getIntegerValueField(.keyboardEventKeycode)
        if type == .keyDown {
            print(code)
        } else if type == .flagsChanged {
            if code == capsLock {
                print(code)
            } else if let bit = modifierBits[code], event.flags.rawValue & bit != 0 {
                print(code)
            }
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
