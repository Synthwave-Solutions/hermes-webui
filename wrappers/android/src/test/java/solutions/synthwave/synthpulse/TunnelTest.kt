package solutions.synthwave.synthpulse

import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.atomic.AtomicInteger
import org.junit.Assert.*
import org.junit.Test

class TunnelTest {
    private val server = requireNotNull(Server.parse("https://pi.example.ts.net:8788"))
    private fun connect(port: Int, line: String): Socket = Socket("127.0.0.1", port).apply {
        soTimeout = 3000
        getOutputStream().write("$line\r\nHost: pi.example.ts.net\r\n\r\n".toByteArray())
    }

    @Test fun rejectedRequestsNeverReachServer() {
        val calls = AtomicInteger()
        Tunnel(server) { calls.incrementAndGet(); Socket() }.use { tunnel ->
            listOf("GET / HTTP/1.1", "CONNECT evil.example:8788 HTTP/1.1",
                "CONNECT pi.example.ts.net:443 HTTP/1.1").forEach { line ->
                connect(tunnel.port, line).use { assertEquals(-1, it.getInputStream().read()) }
            }
        }
        assertEquals(0, calls.get())
    }

    @Test fun bidirectionalAndClosesOnDisconnect() {
        ServerSocket(0, 1, java.net.InetAddress.getByName("127.0.0.1")).use { remote ->
            remote.soTimeout = 3000
            Tunnel(server) { Socket("127.0.0.1", remote.localPort) }.use { tunnel ->
                connect(tunnel.port, "CONNECT pi.example.ts.net:8788 HTTP/1.1").use { local ->
                    remote.accept().use { peer ->
                        peer.soTimeout = 3000
                        val input = local.getInputStream().bufferedReader()
                        assertEquals("HTTP/1.1 200 Connection Established", input.readLine())
                        assertEquals("", input.readLine())
                        local.getOutputStream().write(65)
                        assertEquals(65, peer.getInputStream().read())
                        peer.getOutputStream().write(66)
                        assertEquals(66, input.read())
                        tunnel.close()
                        assertEquals(-1, input.read())
                        assertEquals(-1, peer.getInputStream().read())
                    }
                }
            }
        }
    }
}
