package solutions.synthwave.synthpulse

import java.io.Closeable
import java.io.IOException
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.Semaphore

/**
 * Single-destination CONNECT tunnel. WebView still owns end-to-end TLS and cookies.
 * Every accepted connection goes to the checked VPN socket, never to a hostname
 * supplied in an HTTP request. No cleartext, external sites or direct fallback.
 */
class Tunnel(private val server: Server, private val dial: () -> Socket) : Closeable {
    private val listener = ServerSocket(0, 16, InetAddress.getByName("127.0.0.1"))
    val port = listener.localPort
    private val workers = Executors.newCachedThreadPool()
    private val sockets = ConcurrentHashMap.newKeySet<Socket>()
    private val slots = Semaphore(16)

    init {
        workers.execute {
            try {
                while (!listener.isClosed) {
                    val client = listener.accept()
                    if (!slots.tryAcquire()) {
                        client.close()
                        continue
                    }
                    attach(client) {
                        try {
                            client.soTimeout = 4000
                            if (!validRequest(client)) return@attach
                            client.soTimeout = 0
                            dial().use { upstream ->
                                client.getOutputStream().write("HTTP/1.1 200 Connection Established\r\n\r\n".toByteArray())
                                attach(upstream) { pipe(upstream, client) }
                                pipe(client, upstream)
                            }
                        } finally {
                            slots.release()
                        }
                    }
                }
            } catch (_: IOException) {
                close()
            }
        }
    }

    @Synchronized private fun attach(socket: Socket, action: () -> Unit) {
        if (listener.isClosed) {
            socket.close()
            return
        }
        sockets.add(socket)
        workers.execute {
            try {
                socket.use { action() }
            } catch (_: IOException) {
                // Both peers can close independently.
            } finally {
                sockets.remove(socket)
            }
        }
    }

    private fun validRequest(client: Socket): Boolean {
        val stream = client.getInputStream()
        val header = StringBuilder()
        // Read exactly through the CONNECT header, leaving the TLS handshake intact.
        repeat(8192) {
            val b = stream.read()
            if (b == -1) return false
            header.append(b.toChar())
            if (header.endsWith("\r\n\r\n")) {
                return header.toString().substringBefore("\r\n") == "CONNECT ${server.authority} HTTP/1.1"
            }
        }
        return false
    }

    private fun pipe(from: Socket, to: Socket) {
        try {
            from.getInputStream().copyTo(to.getOutputStream())
        } finally {
            to.close()
        }
    }

    @Synchronized override fun close() {
        listener.close()
        sockets.forEach { it.close() }
        workers.shutdownNow()
    }
}
