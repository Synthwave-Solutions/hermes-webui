package solutions.synthwave.synthpulse

import org.junit.Assert.*
import org.junit.Test

class DemoTest {
    private val base = "https://appassets.androidplatform.net/"

    @Test fun onlyLocalDocumentAndKnownSubresources() {
        assertEquals(base + "index.html", Demo.index)
        assertEquals("index.html", Demo.asset(Demo.index, "GET", true)?.name)
        listOf("demo.css", "demo.js", "icon.png").forEach { name ->
            assertEquals(name, Demo.asset(base + name, "GET", false)?.name)
            assertNull(Demo.asset(base + name, "GET", true))
        }
        assertNull(Demo.asset(Demo.index, "GET", false))
    }

    @Test fun rejectOtherFilesMethodsAndOrigins() {
        listOf("http://appassets.androidplatform.net/demo.js",
            "https://appassets.androidplatform.net.evil.example/demo.js",
            "https://pi.tailnet.ts.net/api/session", "file:///android_asset/demo.js",
            "content://demo.js", "javascript:alert()", base + "other.css",
            base + "../demo.js", base + "demo.js?remote", base + "%2e/demo.js"
        ).forEach { assertNull(it, Demo.asset(it, "GET", false)) }
        assertNull(Demo.asset(Demo.index, "POST", true))
        assertNull(Demo.asset(base + "demo.css", "PUT", false))
    }
}
