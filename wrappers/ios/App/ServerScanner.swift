import AVFoundation
import SwiftUI
import Vision
import VisionKit

/// Scan locally and let the user check the address before making any request.
struct ServerScannerButton: View {
    @ObservedObject var connection: Connection
    @State private var showing = false
    @State private var requesting = false

    var body: some View {
        if DataScannerViewController.isSupported {
            Button {
                requesting = true
                Task { @MainActor in
                    let allowed = await AVCaptureDevice.requestAccess(for: .video)
                    requesting = false
                    guard connection.phase == .settings else { return }
                    if allowed && DataScannerViewController.isAvailable {
                        showing = true
                    } else {
                        connection.settings("Geen cameratoegang. Vul het serveradres handmatig in.")
                    }
                }
            } label: {
                Label("Scan een QR-code", systemImage: "qrcode.viewfinder")
                    .frame(minHeight: 44)
            }
            .disabled(requesting)
            .sheet(isPresented: $showing) {
                NavigationStack {
                    Scanner { payload in
                        showing = false
                        guard let payload else {
                            connection.settings("De scanner is niet beschikbaar. Vul het serveradres handmatig in.")
                            return
                        }
                        guard let server = Server(payload) else {
                            connection.settings("Deze QR-code bevat geen geldig Tailscale-serveradres.")
                            return
                        }
                        connection.settings()
                        connection.text = server.origin
                    }
                    .navigationTitle("Tik op de QR-code")
                    .navigationBarTitleDisplayMode(.inline)
                    .toolbar {
                        ToolbarItem(placement: .cancellationAction) {
                            Button("Sluit") { showing = false }
                        }
                    }
                }
            }
        }
    }
}

private struct Scanner: UIViewControllerRepresentable {
    let finish: (String?) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(finish) }

    func makeUIViewController(context: Context) -> DataScannerViewController {
        let scanner = DataScannerViewController(
            recognizedDataTypes: [.barcode(symbologies: [.qr])],
            isHighFrameRateTrackingEnabled: false,
            isHighlightingEnabled: true
        )
        scanner.delegate = context.coordinator
        DispatchQueue.main.async { [weak scanner] in
            guard let scanner, let handler = scanner.delegate as? Coordinator else { return }
            do { try scanner.startScanning() }
            catch { handler.report(nil, from: scanner) }
        }
        return scanner
    }

    func updateUIViewController(_ controller: DataScannerViewController, context: Context) {}

    static func dismantleUIViewController(_ scanner: DataScannerViewController, coordinator: Coordinator) {
        scanner.delegate = nil
        scanner.stopScanning()
    }

    @MainActor final class Coordinator: NSObject, DataScannerViewControllerDelegate {
        private var finish: ((String?) -> Void)?
        init(_ finish: @escaping (String?) -> Void) { self.finish = finish }

        func report(_ value: String?, from scanner: DataScannerViewController) {
            let handler = finish
            finish = nil
            scanner.stopScanning()
            handler?(value)
        }

        func dataScanner(_ dataScanner: DataScannerViewController, didTapOn item: RecognizedItem) {
            guard case .barcode(let code) = item else { return }
            report(code.payloadStringValue ?? "", from: dataScanner)
        }

        func dataScanner(_ dataScanner: DataScannerViewController,
                         becameUnavailableWithError error: DataScannerViewController.ScanningUnavailable) {
            report(nil, from: dataScanner)
        }
    }
}
