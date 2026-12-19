package solutions.synthwave.synthpulse

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.*
import android.widget.*
import androidx.webkit.ProxyConfig
import androidx.webkit.ProxyController
import androidx.webkit.WebViewFeature
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val manager by lazy { getSystemService(ConnectivityManager::class.java) }
    private val settings by lazy { getSharedPreferences("server", MODE_PRIVATE) }
    private val current get() = settings.getString("origin", "").orEmpty()
    private val tailscale get() = packageManager.getLaunchIntentForPackage("com.tailscale.ipn")
    private val root by lazy { LinearLayout(this).apply { orientation = LinearLayout.VERTICAL } }
    @Volatile private var generation = 0
    private var demoActive = false
    private var route: Route? = null
    private var tunnel: Tunnel? = null
    private var web: WebView? = null
    private var pendingMedia: PermissionRequest? = null
    private var pendingFiles: ValueCallback<Array<Uri>>? = null
    private var reconnect = false
    private var foreground = false
    private val networkEvents = object : ConnectivityManager.NetworkCallback() {
        override fun onLost(network: Network) {
            if (route?.network == network) offline()
        }

        override fun onAvailable(network: Network) {
            if (route?.active() == false) offline()
            if (foreground && reconnect && Route.vpn(manager) == network) resumeServer()
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        root.setBackgroundColor(Color.rgb(15, 23, 42))
        root.fitsSystemWindows = true
        setContentView(root)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, ::back
            )
        }
        manager.registerDefaultNetworkCallback(networkEvents, ui)
        if (state?.getBoolean(DEMO) == true) openDemo() else resumeServer()
    }

    override fun onSaveInstanceState(state: Bundle) {
        state.putBoolean(DEMO, demoActive)
        super.onSaveInstanceState(state)
    }

    private fun resumeServer() {
        if (demoActive) return
        val saved = Server.parse(current)
        if (saved == null) form() else connect(saved)
    }

    override fun onResume() {
        super.onResume()
        foreground = true
        if (route?.active() == false) offline()
        else if (reconnect && Route.vpn(manager) != null) resumeServer()
        web?.onResume()
    }

    override fun onPause() {
        foreground = false
        web?.onPause()
        super.onPause()
    }

    override fun onDestroy() {
        manager.unregisterNetworkCallback(networkEvents)
        reset()
        worker.shutdownNow()
        super.onDestroy()
    }

    @Deprecated("Fallback for Android 10 through 12")
    override fun onBackPressed() = back()

    private fun back() {
        if (demoActive) return form()
        val page = web
        if (page != null && page.canGoBack()) page.goBack() else finish()
    }

    private fun reset() {
        generation++
        demoActive = false
        reconnect = false
        ui.removeCallbacks(check)
        route = null
        pendingFiles?.onReceiveValue(null)
        pendingFiles = null
        pendingMedia?.deny()
        pendingMedia = null
        tunnel?.close()
        tunnel = null
        val previous = web
        web = null
        root.removeAllViews()
        previous?.stopLoading()
        previous?.destroy()
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    private fun label(value: String, size: Float, color: Int = Color.WHITE) = TextView(this).apply {
        text = value
        textSize = size
        setTextColor(color)
        setPadding(0, dp(8), 0, dp(8))
    }

    private fun button(caption: String, action: () -> Unit) = Button(this).apply {
        text = caption
        isAllCaps = false
        setOnClickListener { action() }
    }

    private fun form(message: String = "", input: String = current, busy: Boolean = false) {
        reset()
        val scroll = ScrollView(this).apply { isFillViewport = true }
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(24), dp(28), dp(24), dp(28))
        }
        val cyan = Color.rgb(115, 214, 255)
        panel.addView(ImageView(this).apply { setImageDrawable(applicationInfo.loadIcon(packageManager)) },
            dp(52), dp(52))
        panel.addView(label("SynthPulse", 28f))
        panel.addView(label("Verbind via Tailscale met je eigen Pi of VPS.", 16f))
        panel.addView(label("Server-URL", 14f, cyan))
        val field = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            isSingleLine = true
            setText(input)
            setSelection(text.length)
            hint = "https://mijn-pi.voorbeeld.ts.net:8788"
            textSize = 15f
            isEnabled = !busy
            setOnEditorActionListener { _, _, _ -> submit(text.toString()); true }
            addTextChangedListener(object : android.text.TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
                override fun afterTextChanged(s: android.text.Editable?) { reconnect = false }
                override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
            })
        }
        panel.addView(field)
        panel.addView(label("Bijvoorbeeld https://mijn-pi.voorbeeld.ts.net:8788", 13f))
        if (message.isNotBlank()) panel.addView(label(message, 15f, cyan).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        })
        if (busy) {
            panel.addView(ProgressBar(this))
            panel.addView(button("Annuleren") { form(input = input) })
        } else {
            panel.addView(button("Verbinden") { submit(field.text.toString()) }.apply {
                backgroundTintList = android.content.res.ColorStateList.valueOf(Color.rgb(30, 94, 210))
            })
        }
        panel.addView(button("Lokale demo") { openDemo() })
        if (!busy) {
            tailscale?.let { intent -> panel.addView(button("Open Tailscale") { startActivity(intent) }) }
            if (current.isNotEmpty()) panel.addView(button("Server vergeten") {
                settings.edit().clear().apply()
                CookieManager.getInstance().removeAllCookies(null)
                WebStorage.getInstance().deleteAllData()
                form()
            })
        }
        scroll.addView(panel)
        root.addView(scroll)
    }

    private fun offline() {
        form("Verbinding verbroken. Controleer Tailscale en je server.")
        reconnect = true
    }

    private fun submit(input: String) {
        val server = Server.parse(input)
        if (server == null) form("Gebruik het volledige HTTPS-adres van Tailscale Serve.", input)
        else connect(server)
    }

    private fun connect(server: Server) {
        if (tailscale == null) return form("Installeer eerst Tailscale op dit apparaat.", server.origin)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE)) {
            return form("Werk Android System WebView bij om veilig te verbinden.", server.origin)
        }
        form("Verbinding controleren…", server.origin, busy = true)
        val token = generation
        worker.execute {
            val result = runCatching {
                Route.connect(manager, server) { token == generation }
            }.getOrNull()
            ui.post {
                if (token != generation || isDestroyed) return@post
                if (result == null || !result.active()) {
                    form("Geen verbinding. Controleer Tailscale, de server-URL en het certificaat.", server.origin)
                    reconnect = server.origin == current && Route.vpn(manager) == null
                    return@post
                }
                route = result
                val local = runCatching { Tunnel(server, result::dial) }.getOrNull() ?: return@post offline()
                tunnel = local
                val config = ProxyConfig.Builder()
                    .addProxyRule("http://127.0.0.1:${local.port}").removeImplicitRules().build()
                runCatching {
                    ProxyController.getInstance().setProxyOverride(config, mainExecutor) {
                        if (token == generation) {
                            if (result.active()) open(server) else offline()
                        }
                    }
                }.onFailure { offline() }
            }
        }
    }

    private val check = object : Runnable {
        override fun run() {
            val active = route ?: return
            worker.execute {
                val ok = runCatching { active.healthy() }.getOrDefault(false)
                ui.post {
                    if (route == active) {
                        if (ok) ui.postDelayed(this, 30_000) else offline()
                    }
                }
            }
        }
    }

    private fun openDemo() {
        reset()
        demoActive = true
        toolbar("Lokale demo", "Sluit demo")
        val page = demoView(this)
        web = page
        root.addView(page, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        page.loadUrl(Demo.index)
    }

    private fun toolbar(title: String, action: String) {
        val toolbar = LinearLayout(this).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(12), 0, dp(4), 0)
            addView(label(title, 13f).apply {
                isSingleLine = true
                ellipsize = android.text.TextUtils.TruncateAt.END
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(button(action) { form() })
        }
        root.addView(toolbar)
    }

    @android.annotation.SuppressLint("SetJavaScriptEnabled")
    private fun open(server: Server) {
        settings.edit().putString("origin", server.origin).apply()
        root.removeAllViews()
        toolbar(server.origin.removePrefix("https://"), "Instellingen")
        val page = WebView(this)
        web = page
        page.setBackgroundColor(Color.rgb(15, 23, 42))
        page.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(page, false)
        page.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) =
                view !== web || !server.allows(request.url.toString())

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (view === web && request.isForMainFrame) ui.post { if (view === web) offline() }
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
                if (view === web && request.isForMainFrame && response.statusCode >= 500) {
                    ui.post { if (view === web) offline() }
                }
            }
        }
        page.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                val permissions = request.resources.mapNotNull(::mediaPermission)
                if (!trusted(page, server) || !server.allows(request.origin.toString()) ||
                    pendingMedia != null || permissions.size != request.resources.size || permissions.isEmpty()
                ) {
                    request.deny()
                } else if (permissions.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }) {
                    request.grant(request.resources)
                } else {
                    pendingMedia = request
                    requestPermissions(permissions.toTypedArray(), MEDIA)
                }
            }

            override fun onPermissionRequestCanceled(request: PermissionRequest) {
                if (pendingMedia === request) pendingMedia = null
            }

            override fun onShowFileChooser(
                view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams
            ): Boolean {
                if (!trusted(view, server) || pendingFiles != null) return false
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.mode == FileChooserParams.MODE_OPEN_MULTIPLE)
                }
                pendingFiles = callback
                try {
                    startActivityForResult(intent, FILES)
                } catch (_: android.content.ActivityNotFoundException) {
                    pendingFiles = null
                    return false
                }
                return true
            }
        }
        root.addView(page, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        page.loadUrl(server.origin + "/")
        ui.postDelayed(check, 30_000)
    }

    private fun mediaPermission(resource: String): String? = when (resource) {
        PermissionRequest.RESOURCE_VIDEO_CAPTURE -> Manifest.permission.CAMERA
        PermissionRequest.RESOURCE_AUDIO_CAPTURE -> Manifest.permission.RECORD_AUDIO
        else -> null
    }

    private fun trusted(view: WebView, server: Server): Boolean =
        view === web && route?.active() == true && server.allows(view.url.orEmpty())

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        if (code != MEDIA) return
        val request = pendingMedia ?: return
        pendingMedia = null
        val active = route
        if (active != null && active.active() && active.server.allows(request.origin.toString()) &&
            request.resources.all {
                mediaPermission(it)?.let { permission ->
                    checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
                } == true
            } && results.isNotEmpty() && results.all { it == PackageManager.PERMISSION_GRANTED }
        ) request.grant(request.resources) else request.deny()
    }

    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        super.onActivityResult(code, result, data)
        if (code != FILES) return
        val files = if (result == RESULT_OK && route?.active() == true) {
            val clip = data?.clipData
            val uris = if (clip == null) listOfNotNull(data?.data)
                else (0 until clip.itemCount).mapNotNull { clip.getItemAt(it).uri }
            uris.filter { it.scheme == "content" }.toTypedArray()
        } else null
        pendingFiles?.onReceiveValue(files)
        pendingFiles = null
    }

    companion object {
        private const val DEMO = "demo"
        private const val MEDIA = 10
        private const val FILES = 11
    }
}
