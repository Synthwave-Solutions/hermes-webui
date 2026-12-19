package solutions.synthwave.synthpulse

import java.net.InetAddress
import org.junit.Assert.*
import org.junit.Test

class ServerTest {
    private val url = "https://mijn-pi.voorbeeld.ts.net:8788"
    private val server = requireNotNull(Server.parse(url))

    @Test fun canonicalOrigin() {
        assertEquals(url, Server.parse(" HTTPS://Mijn-Pi.Voorbeeld.ts.net:8788/ ")?.origin)
        assertEquals("https://a.b.ts.net", Server.parse("https://a.b.ts.net:443")?.origin)
        assertEquals(1, Server.parse("https://a.b.ts.net:1")?.port)
        assertEquals(65535, Server.parse("https://a.b.ts.net:65535")?.port)
    }

    @Test fun rejectAmbiguousServerInputs() {
        listOf("", "http://a.b.ts.net", "https://ts.net", "https://x.ts.net", "https://a.b.c.ts.net",
            "https://-a.b.ts.net", "https://a.b-.ts.net", "https://pi.local", "https://100.64.1.1",
            "https://a.b.ts.net:0", "https://a.b.ts.net:65536", "https://a.b.ts.net:",
            "https://a.b.ts.net:88888888888888", "https://user@a.b.ts.net", "https://@a.b.ts.net",
            "https://a.b.ts.net./", "https://abc%2eabc.b.ts.net", "https://a.b.ts.net!/",
            "https://a.b.ts.net.evil.example", "https://a.b.ts.net/path", "$url?", "$url#",
            "$url//", "$url\\@elsewhere.net", "https://a.b.ts.net\n:443", "https://K.b.ts.net"
        ).forEach { assertNull(it, Server.parse(it)) }
    }

    @Test fun navigationAndMediaStayOnOrigin() {
        listOf("$url/login?next=%2F", "$url/#chat", "$url/een bestand.txt", "$url/").forEach {
            assertTrue(it, server.allows(it))
        }
        listOf("$url /", "$url\n/foo", "https://mijn-pi.voorbeeld.ts.net", "https://mijn-pi.voorbeeld.ts.net:8789/",
            "http://mijn-pi.voorbeeld.ts.net:8788", "$url@evil.example", "$url.evil.example",
            "intent://a", "file:///test", "data:text/html,test", "https://a.b.ts.net/",
            "$url\\@evil", "https://x@${server.authority}"
        ).forEach { assertFalse(it, server.allows(it)) }
    }

    @Test fun allAddressesMustBeTailnet() {
        fun ips(vararg values: String) = values.map { InetAddress.getByName(it) }.toTypedArray()
        assertTrue(isTailnet(ips("100.64.0.0", "100.127.255.255", "fd7a:115c:a1e0::1")))
        assertFalse(isTailnet(ips()))
        listOf("100.63.255.255", "100.128.0.0", "192.168.1.1", "127.0.0.1",
            "8.8.8.8", "::1", "fd7a:115c:a1e1::1").forEach {
            assertFalse(it, isTailnet(ips("100.64.0.1", it)))
        }
    }
}
