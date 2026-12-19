package solutions.synthwave.synthpulse

/** Dedicated local origin, unrelated to any configured server or login cookies. */
object Demo {
    private const val base = "https://appassets.androidplatform.net/"
    const val index = base + "index.html"
    data class Asset(val name: String, val mime: String)
    private val resources = listOf(
        Asset("index.html", "text/html"),
        Asset("demo.css", "text/css"),
        Asset("demo.js", "text/javascript"),
        Asset("icon.png", "image/png")
    ).associateBy { base + it.name }

    fun asset(url: String, method: String, mainFrame: Boolean): Asset? {
        if (method != "GET" || mainFrame != (url == index)) return null
        return resources[url]
    }
}
