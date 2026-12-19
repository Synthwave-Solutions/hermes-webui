package solutions.synthwave.synthpulse

import android.annotation.SuppressLint
import android.content.Context
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import java.io.IOException

/** This WebView is never reused for live content. Its only resources are in the APK. */
@SuppressLint("SetJavaScriptEnabled")
fun demoView(context: Context): WebView = WebView(context).apply {
    settings.apply {
        blockNetworkLoads = true
        allowFileAccess = false
        allowContentAccess = false
        domStorageEnabled = false
        setGeolocationEnabled(false)
        javaScriptEnabled = true
        mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
    }
    webChromeClient = object : WebChromeClient() {
        override fun onPermissionRequest(request: PermissionRequest) = request.deny()
    }
    webViewClient = object : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true

        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
            val file = Demo.asset(request.url.toString(), request.method, request.isForMainFrame)
                ?: return denied()
            return try {
                WebResourceResponse(file.mime, if (file.mime == "image/png") null else "UTF-8",
                    200, "OK", mapOf(
                        "Cache-Control" to "no-store",
                        "Content-Security-Policy" to "default-src 'none'; script-src 'self'; " +
                            "style-src 'self'; img-src 'self'; form-action 'none'; base-uri 'none'",
                        "Permissions-Policy" to "camera=(), microphone=(), geolocation=()"
                    ), context.assets.open(file.name))
            } catch (_: IOException) {
                denied()
            }
        }

        private fun denied() = WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden", emptyMap(), null)
    }
}
