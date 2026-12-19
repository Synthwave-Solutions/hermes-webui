import Foundation
import Network

struct Server: Equatable {
    let host: String
    let port: UInt16

    init?(_ raw: String) {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        var buffer = [CChar](repeating: 0, count: 256)
        guard !text.utf8.contains(0) else { return nil }
        let number = sp_parse(text, &buffer, 256)
        guard number != 0 else { return nil }
        host = String(cString: buffer)
        port = number
    }

    var origin: String { "https://" + host + (port == 443 ? "" : ":\(port)") }

    func allows(_ url: URL?) -> Bool {
        guard let url else { return false }
        return url.scheme?.lowercased() == "https" && url.host?.lowercased() == host
            && (url.port ?? 443) == Int(port) && url.user == nil && url.password == nil
    }
}

struct Route: Equatable {
    let server: Server
    let source: String
    let destination: String

    init?(_ server: Server) {
        var local = [CChar](repeating: 0, count: 64)
        var remote = [CChar](repeating: 0, count: 64)
        guard sp_route(server.host, &local, &remote, 64) else { return nil }
        self.server = server
        source = String(cString: local)
        destination = String(cString: remote)
    }
}

// One loopback listener per selected server. WebKit and the /health request
// use the same fail-closed CONNECT proxy. TLS stays end to end. Nothing here
// handles credentials, HTTP content or certificates. All callbacks run on main.
final class Tunnel {
    private let listener: NWListener
    private var connections = [UUID: Pipe]()
    private var stopped = false

    init(route: Route, ready: @escaping (ProxyConfiguration?) -> Void) throws {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: .any)
        listener = try NWListener(using: params)
        listener.stateUpdateHandler = { [weak self] state in
            guard let self, !self.stopped else { return }
            switch state {
            case .ready:
                guard let port = self.listener.port else { ready(nil); return }
                var proxy = ProxyConfiguration(httpCONNECTProxy: .hostPort(host: "127.0.0.1", port: port))
                proxy.allowFailover = false
                ready(proxy)
            case .waiting, .failed:
                ready(nil)
            default: break
            }
        }
        listener.newConnectionHandler = { [weak self] incoming in
            guard let self, !self.stopped, self.connections.count < 64,
                  case let .hostPort(.ipv4(peer), _) = incoming.endpoint,
                  peer.rawValue == IPv4Address.loopback.rawValue else {
                incoming.cancel()
                return
            }
            let id = UUID()
            let pipe = Pipe(incoming, route) { [weak self] in self?.connections[id] = nil }
            self.connections[id] = pipe
            pipe.start()
        }
        listener.start(queue: .main)
    }

    func stop() {
        stopped = true
        listener.cancel()
        for pipe in Array(connections.values) { pipe.stop() }
    }
}

private final class Pipe {
    private let client: NWConnection
    private let route: Route
    private let closed: () -> Void
    private var upstream: NWConnection?
    private var active = true
    private var connected = false

    init(_ connection: NWConnection, _ route: Route, closed: @escaping () -> Void) {
        self.client = connection
        self.route = route
        self.closed = closed
    }

    func start() {
        client.start(queue: .main)
        readHeader(Data())
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            if self?.connected == false { self?.stop() }
        }
    }

    func stop() {
        guard active else { return }
        active = false
        client.cancel()
        upstream?.cancel()
        closed()
    }

    private func readHeader(_ previous: Data) {
        client.receive(minimumIncompleteLength: 1, maximumLength: 8192) { [weak self] bytes, _, end, error in
            guard let self, self.active else { return }
            guard error == nil, !end, let bytes else { self.stop(); return }
            let header = previous + bytes
            guard header.count <= 16384 else { self.stop(); return }
            guard let marker = header.range(of: Data("\r\n\r\n".utf8)) else {
                self.readHeader(header)
                return
            }
            guard marker.upperBound == header.endIndex, !header.contains(0),
                  let request = String(data: header, encoding: .ascii),
                  let line = request.components(separatedBy: "\r\n").first,
                  sp_connect_line(line, self.route.server.host, self.route.server.port)
            else { self.stop(); return }
            self.open()
        }
    }

    private func open() {
        let params = NWParameters.tcp
        // Both literals come from inet_ntop. Avoid a second DNS lookup and
        // bind the socket to the address of the active tunnel.
        params.requiredLocalEndpoint = .hostPort(host: NWEndpoint.Host(route.source), port: .any)
        let remote = NWConnection(host: NWEndpoint.Host(route.destination),
                                  port: NWEndpoint.Port(rawValue: route.server.port)!, using: params)
        upstream = remote
        remote.stateUpdateHandler = { [weak self] state in
            guard let self, self.active else { return }
            switch state {
            case .ready where !self.connected:
                self.connected = true
                let response = Data("HTTP/1.1 200 Connection Established\r\n\r\n".utf8)
                self.client.send(content: response, completion: .contentProcessed { [weak self] error in
                    guard let self, self.active, let remote = self.upstream else { return }
                    guard error == nil else { self.stop(); return }
                    self.copy(self.client, to: remote)
                    self.copy(remote, to: self.client)
                })
            case .waiting, .failed, .cancelled: self.stop()
            default: break
            }
        }
        remote.start(queue: .main)
    }

    private func copy(_ source: NWConnection, to target: NWConnection) {
        source.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] bytes, _, end, error in
            guard let self, self.active else { return }
            guard error == nil, let bytes else { self.stop(); return }
            target.send(content: bytes, completion: .contentProcessed { [weak self] error in
                guard let self, self.active else { return }
                guard error == nil, !end else { self.stop(); return }
                self.copy(source, to: target)
            })
        }
    }
}
