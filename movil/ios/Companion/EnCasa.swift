import CryptoKit
import UIKit
import WebKit

/// Modo En Casa dentro de la app: abre la interfaz de tu PC en su propio WKWebView, sin puente nativo (la página de
/// la PC no puede llamar a nada del teléfono). El certificado propio de la PC solo se acepta si su SHA-256 (DER)
/// coincide con la huella `#fp=` del QR; si no, no carga. Solo navega dentro del mismo origen; lo demás va a Safari.
@MainActor
final class EnCasa: UIViewController, WKNavigationDelegate, WKUIDelegate {
    private let url: URL
    private let huella: String
    private let origen: (String, String, Int)
    private var web: WKWebView!
    private let estado = UILabel()

    /// Huella: 64 cifras hex (con o sin «:»), se compara en mayúsculas.
    static func normalizar(_ fp: String) -> String? {
        let h = fp.replacingOccurrences(of: ":", with: "").uppercased()
        return h.count == 64 && h.allSatisfy({ $0.isHexDigit }) ? h : nil
    }

    init?(url: URL, huella: String) {
        guard url.scheme?.lowercased() == "https", let host = url.host, let fp = Self.normalizar(huella) else { return nil }
        var c = URLComponents(url: url, resolvingAgainstBaseURL: false)
        c?.fragment = nil
        self.url = c?.url ?? url
        self.huella = fp
        self.origen = ("https", host.lowercased(), url.port ?? 443)
        super.init(nibName: nil, bundle: nil)
        modalPresentationStyle = .fullScreen
    }

    required init?(coder: NSCoder) { nil }

    static func abrir(_ url: URL, huella: String, desde vista: UIView) throws {
        guard let vc = EnCasa(url: url, huella: huella) else { throw BridgeError("Enlace o huella no válidos") }
        guard var top = (vista.window ?? UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first)?.rootViewController else { throw BridgeError("Sin ventana") }
        while let p = top.presentedViewController, !(p is EnCasa) { top = p }
        if top.presentedViewController is EnCasa {          // ya había una abierta: se cambia por la nueva
            top.dismiss(animated: false) { top.present(vc, animated: true) }
        } else {
            top.present(vc, animated: true)
        }
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        let conf = WKWebViewConfiguration()
        conf.websiteDataStore = .default()             // la sesión de emparejamiento (cookie) persiste
        conf.allowsInlineMediaPlayback = true
        conf.mediaTypesRequiringUserActionForPlayback = []
        web = WKWebView(frame: .zero, configuration: conf)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.isOpaque = false
        web.backgroundColor = .black
        web.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(web)

        let cerrar = UIButton(type: .system, primaryAction: UIAction { [weak self] _ in self?.dismiss(animated: true) })
        var cfg = UIButton.Configuration.filled()
        cfg.title = "Volver"
        cfg.image = UIImage(systemName: "chevron.left")
        cfg.imagePadding = 4
        cfg.cornerStyle = .capsule
        cfg.baseBackgroundColor = UIColor(white: 0.2, alpha: 1)
        cfg.buttonSize = .small
        cfg.baseForegroundColor = .white
        cerrar.configuration = cfg
        cerrar.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(cerrar)

        let barra = UIView()
        barra.backgroundColor = UIColor(red: 0.07, green: 0.07, blue: 0.09, alpha: 1)
        barra.translatesAutoresizingMaskIntoConstraints = false
        view.insertSubview(barra, belowSubview: cerrar)
        let titulo = UILabel()
        titulo.text = "Tu PC · En Casa"
        titulo.textColor = .white
        titulo.font = .preferredFont(forTextStyle: .headline)
        titulo.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(titulo)

        estado.textColor = .lightGray
        estado.numberOfLines = 0
        estado.textAlignment = .center
        estado.font = .preferredFont(forTextStyle: .body)
        estado.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(estado)

        NSLayoutConstraint.activate([
            // Barra propia arriba («Volver» y el nombre), y la página de la PC debajo: el botón no tapa su interfaz.
            barra.topAnchor.constraint(equalTo: view.topAnchor),
            barra.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            barra.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            barra.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 48),
            cerrar.centerYAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 24),
            cerrar.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 10),
            titulo.centerYAnchor.constraint(equalTo: cerrar.centerYAnchor),
            titulo.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            web.topAnchor.constraint(equalTo: barra.bottomAnchor),
            web.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            web.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            web.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            estado.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            estado.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 32),
            estado.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -32),
        ])
        estado.text = "Conectando con tu PC…"
        web.load(URLRequest(url: url))
    }

    private func mismoOrigen(_ u: URL?) -> Bool {
        guard let u, let host = u.host else { return false }
        return u.scheme?.lowercased() == origen.0 && host.lowercased() == origen.1 && (u.port ?? 443) == origen.2
    }

    // MARK: certificado

    nonisolated func webView(_ webView: WKWebView, respondTo challenge: URLAuthenticationChallenge) async
        -> (URLSession.AuthChallengeDisposition, URLCredential?) {
        let ps = challenge.protectionSpace
        guard ps.authenticationMethod == NSURLAuthenticationMethodServerTrust, let trust = ps.serverTrust else {
            return (.performDefaultHandling, nil)
        }
        let (_, host, port) = await MainActor.run { self.origen }
        let fp = await MainActor.run { self.huella }
        guard ps.host.lowercased() == host, ps.port == port,
              let cadena = SecTrustCopyCertificateChain(trust) as? [SecCertificate], let hoja = cadena.first else {
            return (.cancelAuthenticationChallenge, nil)
        }
        let der = SecCertificateCopyData(hoja) as Data
        let calc = SHA256.hash(data: der).map { String(format: "%02X", $0) }.joined()
        if calc == fp { return (.useCredential, URLCredential(trust: trust)) }
        #if DEBUG || PRUEBAS
        NSLog("En Casa: huella distinta, conexión rechazada")
        #endif
        await MainActor.run { self.estado.text = "La huella del certificado no coincide con la del código QR.\nNo se ha abierto por seguridad." }
        return (.cancelAuthenticationChallenge, nil)
    }

    // MARK: navegación

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction) async -> WKNavigationActionPolicy {
        let u = navigationAction.request.url
        if mismoOrigen(u) || u?.scheme == "about" || u?.scheme == "blob" || u?.scheme == "data" { return .allow }
        if let u, ["https", "http"].contains(u.scheme?.lowercased() ?? "") { await UIApplication.shared.open(u) }
        return .cancel
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { estado.isHidden = true }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if estado.text == "Conectando con tu PC…" {
            estado.text = "No se pudo conectar con tu PC. Comprueba que el Modo En Casa sigue encendido y que estáis en la misma red."
        }
        estado.isHidden = false
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let u = navigationAction.request.url {
            if mismoOrigen(u) { webView.load(URLRequest(url: u)) }
            else if ["https", "http"].contains(u.scheme?.lowercased() ?? "") { UIApplication.shared.open(u) }
        }
        return nil
    }

    // Micrófono y cámara: solo para la página de la PC (iOS ya pidió el permiso del sistema a la app).
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping @MainActor @Sendable (WKPermissionDecision) -> Void) {
        let ok = origin.protocol == "https" && origin.host.lowercased() == origen.1 && (origin.port == 0 ? 443 : origin.port) == origen.2
        decisionHandler(ok ? .grant : .deny)
    }
}
