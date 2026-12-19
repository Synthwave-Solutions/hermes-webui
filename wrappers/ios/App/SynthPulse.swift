import SwiftUI
import WebKit
import UIKit

@main
struct SynthPulseApp: App {
    @StateObject private var connection = Connection()
    @Environment(\.scenePhase) private var lifecycle

    var body: some Scene {
        WindowGroup {
            Group {
                if connection.phase == .demo {
                    VStack(spacing: 0) {
                        HStack {
                            Text("Lokale demo").font(.headline)
                            Spacer()
                            Button("Sluit demo") { connection.settings() }
                                .frame(minHeight: 44)
                        }
                        .padding(.horizontal, 16)
                        .foregroundStyle(.white)
                        .background(Color.navy)
                        LocalDemo {
                            guard connection.phase == .demo else { return }
                            connection.settings("De lokale demo kon niet worden geopend.")
                        }
                    }
                } else if connection.phase == .online, let server = connection.server, let store = connection.store {
                    Workspace(server: server, store: store, onFailure: connection.offline)
                        .safeAreaInset(edge: .top, spacing: 0) {
                            HStack {
                                Image(systemName: "lock.fill").foregroundStyle(.cyan)
                                Text(server.host).lineLimit(1).truncationMode(.middle)
                                    .font(.footnote.weight(.medium))
                                Spacer()
                                Button { connection.settings() } label: {
                                    Image(systemName: "gearshape").frame(width: 44, height: 44)
                                }
                                .accessibilityLabel("Serverinstellingen")
                            }
                            .padding(.leading, 16)
                            .foregroundStyle(.white)
                            .background(Color.navy)
                        }
                } else {
                    Setup(connection: connection)
                }
            }
            .onChange(of: lifecycle) { _, phase in
                if phase == .active { connection.foreground(true) }
                if phase == .background { connection.foreground(false) }
            }
        }
    }
}

private extension Color {
    static let navy = Color(red: 15/255, green: 23/255, blue: 42/255)
    static let ocean = Color(red: 2/255, green: 119/255, blue: 189/255)
}

private struct Setup: View {
    @ObservedObject var connection: Connection
    @FocusState private var editing: Bool
    var body: some View {
        ZStack {
            Color.navy.ignoresSafeArea()
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    HStack {
                        Image("synthwave-symbol").resizable().frame(width: 40, height: 40)
                        Text("SynthPulse").font(.title.bold()).foregroundStyle(.white)
                    }
                    VStack(alignment: .leading, spacing: 18) {
                        switch connection.phase {
                        case .settings:
                            Text("Verbind je server").font(.title2.bold())
                            Text("Zet Tailscale aan op deze iPhone. Gebruik het adres van je Pi of VPS in hetzelfde privénetwerk.")
                                .foregroundStyle(.secondary)
                            VStack(alignment: .leading, spacing: 8) {
                                Text("Server-URL").font(.subheadline.bold())
                                TextField("https://mijn-pi.voorbeeld.ts.net:8788", text: $connection.text)
                                    .font(.callout).keyboardType(.URL).textContentType(.URL)
                                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                                    .textFieldStyle(.roundedBorder)
                                    .focused($editing)
                                    .submitLabel(.go)
                                    .accessibilityLabel("Server-URL")
                                    .onSubmit { connection.connect() }
                            }
                            ServerScannerButton(connection: connection)
                            if !connection.message.isEmpty {
                                Text(connection.message).foregroundStyle(.red)
                            }
                            Button { editing = false; connection.connect() } label: {
                                Label("Bewaar en verbind", systemImage: "lock.fill")
                                    .frame(maxWidth: .infinity, minHeight: 32)
                            }
                            .buttonStyle(.borderedProminent).disabled(connection.text.isEmpty)
                            if connection.hasSavedServer {
                                Button("Server vergeten", role: .destructive) { connection.forget() }
                            }
                        case .checking:
                            ProgressView("Verbinding controleren…").frame(maxWidth: .infinity)
                            Button("Annuleer") { connection.settings() }
                        case .offline:
                            Text("Server onbereikbaar").font(.title2.bold())
                            Text(connection.message)
                            Text(connection.text).font(.footnote.monospaced()).foregroundStyle(.secondary)
                            Text("We proberen het over enkele seconden opnieuw.").font(.footnote)
                            Button("Nu opnieuw verbinden") { connection.connect() }
                                .buttonStyle(.borderedProminent)
                            Button("Server wijzigen") { connection.settings() }
                        case .online, .demo: EmptyView()
                        }
                        if connection.phase == .settings || connection.phase == .offline {
                            Divider()
                            Button {
                                editing = false
                                connection.demo()
                            } label: {
                                Label("Lokale demo", systemImage: "play.circle")
                                    .frame(maxWidth: .infinity, minHeight: 32)
                            }
                            .buttonStyle(.bordered)
                            Text("Probeer SynthPulse met voorbeeldgegevens, zonder serververbinding.")
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                    }
                    .padding(22)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 20))
                    .tint(Color.ocean)
                }
                .frame(maxWidth: 480)
                .padding(20)
                .padding(.top, 40)
            }
            .scrollDismissesKeyboard(.interactively)
        }
    }
}

struct Workspace: UIViewRepresentable {
    let server: Server
    let store: WKWebsiteDataStore
    let onFailure: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = store
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.allowsBackForwardNavigationGestures = true
        web.allowsLinkPreview = false
        web.load(URLRequest(url: URL(string: server.origin + "/?source=pwa")!))
        return web
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}

    static func dismantleUIView(_ web: WKWebView, coordinator: Coordinator) {
        web.navigationDelegate = nil
        web.uiDelegate = nil
        web.stopLoading()
        web.pauseAllMediaPlayback(completionHandler: nil)
        web.setCameraCaptureState(.none, completionHandler: nil)
        web.setMicrophoneCaptureState(.none, completionHandler: nil)
    }

    @MainActor final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        private let page: Workspace
        init(_ page: Workspace) { self.page = page }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard page.server.allows(action.request.url) else {
                decisionHandler(.cancel)
                return
            }
            if action.targetFrame == nil {
                decisionHandler(.cancel)
                if action.navigationType == .linkActivated { webView.load(action.request) }
                return
            }
            decisionHandler(.allow)
        }

        func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                     decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
            decisionHandler(page.server.allows(response.response.url) ? .allow : .cancel)
        }

        func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                     initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                     decisionHandler: @escaping (WKPermissionDecision) -> Void) {
            let trusted = frame.isMainFrame && origin.protocol == "https"
                && origin.host.lowercased() == page.server.host
                && (origin.port == 0 ? 443 : origin.port) == Int(page.server.port)
            decisionHandler(trusted ? .prompt : .deny)
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                     withError error: Error) { failed(error) }
        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!,
                     withError error: Error) { failed(error) }
        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { page.onFailure() }

        // Preserve the PWA's alert(), confirm() and prompt() behavior. Only
        // the trusted main frame may present a dialog.
        private func present(_ dialog: UIAlertController, on web: WKWebView, from frame: WKFrameInfo,
                             cancelled: @escaping () -> Void) {
            guard frame.isMainFrame, page.server.allows(web.url),
                  let presenter = web.window?.rootViewController,
                  presenter.presentedViewController == nil else { cancelled(); return }
            presenter.present(dialog, animated: true)
        }

        func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
            let alert = UIAlertController(title: page.server.host, message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
            present(alert, on: webView, from: frame, cancelled: completionHandler)
        }

        func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
            let alert = UIAlertController(title: page.server.host, message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "Annuleer", style: .cancel) { _ in completionHandler(false) })
            alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(true) })
            present(alert, on: webView, from: frame) { completionHandler(false) }
        }

        func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                     defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                     completionHandler: @escaping (String?) -> Void) {
            let alert = UIAlertController(title: page.server.host, message: prompt, preferredStyle: .alert)
            alert.addTextField { $0.text = defaultText }
            alert.addAction(UIAlertAction(title: "Annuleer", style: .cancel) { _ in completionHandler(nil) })
            alert.addAction(UIAlertAction(title: "OK", style: .default) { [weak alert] _ in
                completionHandler(alert?.textFields?.first?.text)
            })
            present(alert, on: webView, from: frame) { completionHandler(nil) }
        }

        private func failed(_ error: Error) {
            let ns = error as NSError
            if ns.domain == NSURLErrorDomain && ns.code == NSURLErrorCancelled { return }
            if ns.domain == "WebKitErrorDomain" && ns.code == 102 { return } // blocked navigation
            page.onFailure()
        }
    }
}
