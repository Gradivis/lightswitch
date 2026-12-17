/// Which device page the panel shows. Turning wraps round; when the device list changes (Home Assistant answers,
/// a light goes away) it stays on the same device if it is still there, else on the nearest page.
struct Pager: Equatable {
    private(set) var ids: [String]
    private(set) var index = 0

    init(ids: [String]) { self.ids = ids }

    var current: String? { ids.indices.contains(index) ? ids[index] : nil }
    var isPaged: Bool { ids.count > 1 }
    var label: String { "\(index + 1)/\(ids.count)" }

    mutating func turn(_ by: Int) {
        guard !ids.isEmpty else { return }
        index = ((index + by) % ids.count + ids.count) % ids.count
    }

    mutating func update(_ newIDs: [String]) {
        let kept = current.flatMap { newIDs.firstIndex(of: $0) }
        ids = newIDs
        index = kept ?? min(index, max(0, newIDs.count - 1))
    }
}
