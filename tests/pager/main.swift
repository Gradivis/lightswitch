// Page navigation tests, compiled with App/Pager.swift by scripts/test.sh (swiftc only, no Xcode project).
import Foundation

var failures = 0
func check(_ ok: Bool, _ what: String, line: Int = #line) {
    if !ok { failures += 1; print("FAIL line \(line): \(what)") }
}

var pager = Pager(ids: ["razer"])
check(pager.current == "razer" && !pager.isPaged, "one device: no paging")
pager.turn(1)
check(pager.current == "razer", "one device: turning stays put")

pager.update(["razer", "ha"])
check(pager.current == "razer" && pager.isPaged && pager.label == "1/2", "Home Assistant page appears after the Razer")
pager.turn(1)
check(pager.current == "ha" && pager.label == "2/2", "right goes to the next device")
pager.turn(1)
check(pager.current == "razer", "right from the last wraps to the first")
pager.turn(-1)
check(pager.current == "ha", "left from the first wraps to the last")

pager.update(["razer", "ha:light.bulb", "ha:light.string"])
check(pager.current == "ha:light.bulb" && pager.label == "2/3", "placeholder replaced: stays on the same page number")
pager.turn(1)
pager.update(["razer", "ha:light.desk", "ha:light.string"])
check(pager.current == "ha:light.string", "a light added before this one: stays on the same light")
pager.update(["razer"])
check(pager.current == "razer" && !pager.isPaged, "lights gone: back on the Razer")
pager.turn(-3)
check(pager.current == "razer", "turning several steps at once wraps safely")

pager.update([])
check(pager.current == nil, "empty list has no current page")
pager.turn(1)

if failures > 0 { print("\(failures) pager check(s) failed"); exit(1) }
print("pager: all checks passed")
