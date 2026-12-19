import SwiftUI
import WebKit

/// No session, server address, cookies, message handlers or Tailscale proxy.
struct LocalDemo: UIViewRepresentable {
    let unavailable: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator(unavailable) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        let web = WKWebView(frame: .zero, configuration: config)
        web.allowsLinkPreview = false
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        context.coordinator.open(web)
        return web
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}

    static func dismantleUIView(_ web: WKWebView, coordinator: Coordinator) {
        coordinator.closed = true
        web.navigationDelegate = nil
        web.uiDelegate = nil
        web.stopLoading()
        web.pauseAllMediaPlayback(completionHandler: nil)
    }

    @MainActor final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        private let entry = Bundle.main.url(forResource: "index", withExtension: "html", subdirectory: "site")
        private let unavailable: () -> Void
        var closed = false

        init(_ unavailable: @escaping () -> Void) { self.unavailable = unavailable }

        func open(_ web: WKWebView) {
            // Navigation delegates alone do not police subresource requests.
            // Apply the rule before loading any HTML, including bundled scripts.
            let rules = """
            [
              {"trigger":{"url-filter":".*"},"action":{"type":"block"}},
              {"trigger":{"url-filter":"^file://"},"action":{"type":"ignore-previous-rules"}}
            ]
            """
            WKContentRuleListStore.default().compileContentRuleList(
                forIdentifier: "SynthPulseOffline", encodedContentRuleList: rules
            ) { [weak self, weak web] list, _ in
                guard let self, !self.closed, let web else { return }
                guard let list, let entry = self.entry else { self.unavailable(); return }
                web.configuration.userContentController.add(list)
                // Builds verify the read-access folder has exactly four regular files.
                web.loadFileURL(entry, allowingReadAccessTo: entry.deletingLastPathComponent())
            }
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard !closed, action.targetFrame?.isMainFrame == true,
                  let entry, let url = action.request.url, url.isFileURL, (url.host ?? "").isEmpty,
                  url.resolvingSymlinksInPath().path == entry.resolvingSymlinksInPath().path
            else { decisionHandler(.cancel); return }
            decisionHandler(.allow)
        }

        func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                     initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                     decisionHandler: @escaping (WKPermissionDecision) -> Void) {
            decisionHandler(.deny)
        }

        func webView(_ webView: WKWebView, requestDeviceOrientationAndMotionPermissionFor origin: WKSecurityOrigin,
                     initiatedByFrame frame: WKFrameInfo,
                     decisionHandler: @escaping (WKPermissionDecision) -> Void) {
            decisionHandler(.deny)
        }

        #if compiler(>=6.1)
        @available(iOS 18.4, *)
        func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
            completionHandler(nil)
        }
        #endif

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { unavailable() }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                     withError error: Error) { unavailable() }
        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!,
                     withError error: Error) { unavailable() }
    }
}
