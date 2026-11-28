package local.companion.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.net.http.SslError
import android.os.Bundle
import android.webkit.*
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import java.security.MessageDigest

/** Modo En Casa dentro de la app: un WebView sin puente que solo acepta el certificado cuya huella trae el enlace. */
class EnCasaActivity : ComponentActivity() {
    companion object {
        /** Huella normalizada (64 hex en mayúsculas) o null si no es válida. */
        fun huella(fp: String?): String? =
            fp?.replace(":", "")?.uppercase()?.takeIf { Regex("^[0-9A-F]{64}$").matches(it) }

        fun sha256(der: ByteArray) = MessageDigest.getInstance("SHA-256").digest(der).joinToString("") { "%02X".format(it) }
    }

    private lateinit var web: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val inicio = Uri.parse(intent.getStringExtra("url") ?: "")
        val fp = huella(intent.getStringExtra("fp"))
        if (inicio.scheme != "https" || inicio.host.isNullOrEmpty() || fp == null) { finish(); return }
        val origen = "https://${inicio.host}:${if (inicio.port > 0) inicio.port else 443}"
        fun mismoOrigen(u: Uri) = u.scheme == "https" && u.host == inicio.host &&
            (if (u.port > 0) u.port else 443) == (if (inicio.port > 0) inicio.port else 443)

        web = WebView(this)
        setContentView(web)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.mediaPlaybackRequiresUserGesture = false
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false)

        web.webViewClient = object : WebViewClient() {
            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                val u = Uri.parse(error.url)
                val der = error.certificate.x509Certificate?.encoded
                val ok = der != null && mismoOrigen(u) && sha256(der) == fp
                android.util.Log.i("EnCasa", "certificado ${if (ok) "aceptado" else "rechazado"} (primary=${error.primaryError})")
                if (ok) handler.proceed() else handler.cancel()
            }
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                if (mismoOrigen(req.url)) return false
                if (req.url.scheme == "http" || req.url.scheme == "https")
                    runCatching { startActivity(Intent(Intent.ACTION_VIEW, req.url)) }
                return true
            }
            override fun onReceivedError(view: WebView, req: WebResourceRequest, err: WebResourceError) {
                if (req.isForMainFrame) android.util.Log.i("EnCasa", "error ${err.errorCode}: ${err.description}")
            }
            override fun onPageFinished(view: WebView?, url: String?) { CookieManager.getInstance().flush() }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                val o = request.origin
                val ok = o != null && mismoOrigen(o) &&
                    checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                val pedidos = request.resources.filter { it == PermissionRequest.RESOURCE_AUDIO_CAPTURE }
                if (ok && pedidos.isNotEmpty()) request.grant(pedidos.toTypedArray()) else request.deny()
            }
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (web.canGoBack()) web.goBack() else finish() }
        })
        // Android 17 pide permiso para la red local (la PC está en ella): se pide antes de cargar.
        val red = "android.permission.ACCESS_LOCAL_NETWORK"
        if (android.os.Build.VERSION.SDK_INT >= 37 && checkSelfPermission(red) != PackageManager.PERMISSION_GRANTED)
            registerForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestPermission()) {
                web.loadUrl(inicio.toString())
            }.launch(red)
        else web.loadUrl(inicio.toString())
    }

    override fun onDestroy() { if (::web.isInitialized) web.destroy(); super.onDestroy() }
}
