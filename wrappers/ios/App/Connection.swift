import Combine
import Foundation
import Network
import Security
import WebKit

private struct Profile: Codable {
    let origin: String
    let id: UUID

    private static let key: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "solutions.synthwave.synthpulse.server",
        kSecAttrAccount as String: "current"
    ]

    static func load() -> Profile? {
        var query = key
        query[kSecReturnData as String] = true
        var item: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &item) == errSecSuccess,
              let data = item as? Data else { return nil }
        return try? JSONDecoder().decode(Self.self, from: data)
    }

    func save() -> Bool {
        guard let data = try? JSONEncoder().encode(self) else { return false }
        let values: [String: Any] = [
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        ]
        let result = SecItemUpdate(Self.key as CFDictionary, values as CFDictionary)
        if result == errSecItemNotFound {
            let item = Self.key.merging(values) { _, value in value }
            return SecItemAdd(item as CFDictionary, nil) == errSecSuccess
        }
        return result == errSecSuccess
    }

    static func forget() -> Bool {
        let result = SecItemDelete(key as CFDictionary)
        return result == errSecSuccess || result == errSecItemNotFound
    }
}

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

@MainActor
final class Connection: ObservableObject {
    enum Phase { case settings, checking, online, offline, demo }
    @Published var text = ""
    @Published private(set) var phase: Phase = .settings
    @Published private(set) var message = ""
    @Published private(set) var server: Server?
    private(set) var store: WKWebsiteDataStore?
    private var profile = Profile.load()
    private var tunnel: Tunnel?
    private var task: Task<Void, Never>?
    private var attempt = UUID()
    private var active = true
    var hasSavedServer: Bool { profile != nil }

    init() {
        if let origin = profile?.origin {
            text = origin
            connect()
        }
    }

    func settings(_ error: String = "") {
        stop()
        phase = .settings
        message = error
    }

    func demo() {
        // Keep the address and Keychain profile. Invalidate retries and
        // callbacks before creating the isolated offline WebView.
        stop()
        phase = .demo
        message = ""
    }

    func forget() {
        settings()
        guard Profile.forget() else {
            message = "Ontgrendel je iPhone om de server te vergeten."
            return
        }
        if let id = profile?.id { WKWebsiteDataStore.remove(forIdentifier: id) { _ in } }
        profile = nil
        text = ""
    }

    private func stop() {
        attempt = UUID()
        task?.cancel()
        task = nil
        server = nil
        store = nil
        tunnel?.stop()
        tunnel = nil
    }

    func foreground(_ visible: Bool) {
        active = visible
        guard phase != .demo else { return }
        if !visible && phase != .settings {
            // Drop old TCP pipes and media before iOS suspends the app.
            stop()
            phase = .offline
        } else if visible && phase == .offline {
            connect()
        }
    }

    func offline() {
        guard phase == .online || phase == .checking else { return }
        stop()
        message = "Controleer of Tailscale aanstaat en je Pi of VPS bereikbaar is."
        phase = .offline
        if active {
            let id = attempt
            task = Task { [weak self] in
                do { try await Task.sleep(for: .seconds(10)) } catch { return }
                guard let self, self.attempt == id, self.phase == .offline else { return }
                self.connect()
            }
        }
    }

    func connect() {
        guard phase != .demo else { return }
        stop()
        guard let endpoint = Server(text) else {
            settings("Vul het volledige HTTPS-adres van Tailscale Serve in, zonder pad of inloggegevens.")
            return
        }
        text = endpoint.origin
        phase = .checking
        message = ""
        let id = attempt
        task = Task { [weak self] in
            guard !Task.isCancelled, self?.attempt == id else { return }
            let route = await Task.detached { Route(endpoint) }.value
            guard let self, self.attempt == id else { return }
            guard let route else { self.offline(); return }
            do {
                self.tunnel = try Tunnel(route: route) { [weak self] config in
                    guard let self, self.attempt == id else { return }
                    guard let config else { self.offline(); return }
                    self.monitor(route, config, id)
                }
            } catch { self.offline() }
        }
    }

    private func monitor(_ route: Route, _ proxy: ProxyConfiguration, _ id: UUID) {
        let config = URLSessionConfiguration.ephemeral
        config.proxyConfigurations = [proxy]
        config.timeoutIntervalForResource = 10
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        let session = URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
        let endpoint = route.server
        let health = URL(string: endpoint.origin + "/health")!
        task?.cancel()
        task = Task { [weak self] in
            defer { session.invalidateAndCancel() }
            do {
                while !Task.isCancelled {
                    let (data, response) = try await session.data(from: health)
                    guard let self, self.attempt == id else { return }
                    guard (response as? HTTPURLResponse)?.statusCode == 200,
                          let report = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                          report["status"] as? String == "ok" else { self.offline(); return }
                    if self.phase != .online {
                        self.open(endpoint, proxy)
                    }
                    try await Task.sleep(for: .seconds(15))
                    let current = await Task.detached { Route(endpoint) }.value
                    guard self.attempt == id else { return }
                    guard current == route else { self.offline(); return }
                }
            } catch {
                if self?.attempt == id && !Task.isCancelled { self?.offline() }
            }
        }
    }

    private func open(_ endpoint: Server, _ proxy: ProxyConfiguration) {
        let previous = profile
        if previous?.origin != endpoint.origin {
            let updated = Profile(origin: endpoint.origin, id: UUID())
            guard updated.save() else { settings("Kan de server niet veilig bewaren."); return }
            profile = updated
            if let old = previous?.id { WKWebsiteDataStore.remove(forIdentifier: old) { _ in } }
        }
        guard let profile else { return }
        let data = WKWebsiteDataStore(forIdentifier: profile.id)
        data.proxyConfigurations = [proxy]
        store = data
        server = endpoint
        phase = .online
    }
}
