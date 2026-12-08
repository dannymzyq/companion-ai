import UIKit
import VisionKit

/// «Escanear código» del Modo En Casa: abre la cámara con VisionKit y devuelve el texto del primer QR (o nil si se
/// cancela). Solo lee el código: la página valida la dirección y decide qué hacer con ella.
@MainActor
final class EscanerQR: NSObject, DataScannerViewControllerDelegate {
    private var seguir: CheckedContinuation<String?, Never>?
    private weak var hoja: DataScannerViewController?

    static var disponible: Bool { DataScannerViewController.isSupported && DataScannerViewController.isAvailable }

    func escanear(desde web: UIView) async throws -> String? {
        guard Self.disponible else { throw BridgeError("Este iPhone no puede leer códigos con la cámara.") }
        guard seguir == nil else { return nil }
        let vc = DataScannerViewController(recognizedDataTypes: [.barcode(symbologies: [.qr])],
                                           qualityLevel: .balanced, isHighlightingEnabled: true)
        vc.delegate = self
        let nav = UINavigationController(rootViewController: vc)
        vc.navigationItem.title = "Escanea el código de tu PC"
        vc.navigationItem.leftBarButtonItem = UIBarButtonItem(systemItem: .cancel, primaryAction: UIAction { [weak self] _ in
            self?.terminar(nil)
        })
        nav.modalPresentationStyle = .fullScreen
        guard var top = (web.window ?? UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first)?.rootViewController else { throw BridgeError("Sin ventana") }
        while let p = top.presentedViewController { top = p }
        hoja = vc
        return await withCheckedContinuation { c in
            seguir = c
            top.present(nav, animated: true) { try? vc.startScanning() }
        }
    }

    nonisolated func dataScanner(_ dataScanner: DataScannerViewController, didAdd addedItems: [RecognizedItem],
                                 allItems: [RecognizedItem]) {
        for item in addedItems {
            if case .barcode(let b) = item, let texto = b.payloadStringValue {
                Task { @MainActor in self.terminar(texto) }
                return
            }
        }
    }

    private func terminar(_ texto: String?) {
        guard let c = seguir else { return }
        seguir = nil
        hoja?.stopScanning()
        // La respuesta va cuando la cámara ya se cerró: si no, la pantalla de En Casa no se puede presentar encima.
        if let nav = hoja?.navigationController { nav.dismiss(animated: true) { c.resume(returning: texto) } }
        else { c.resume(returning: texto) }
    }
}
