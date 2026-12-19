package solutions.synthwave.synthpulse

import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory

class Route private constructor(
    private val manager: ConnectivityManager,
    val network: Network,
    val server: Server,
    private val address: InetAddress,
    private val current: () -> Boolean
) {
    fun active(): Boolean = current() && vpn(manager) == network

    fun dial(): Socket {
        if (!active()) throw IOException("VPN disconnected")
        val socket = network.socketFactory.createSocket()
        try {
            if (!current()) throw IOException("Connection cancelled")
            socket.connect(InetSocketAddress(address, server.port), 5000)
            return socket
        } catch (e: Exception) {
            socket.close()
            throw e
        }
    }

    fun healthy(): Boolean = try {
        dial().use { socket ->
            if (!current()) return false
            val factory = SSLSocketFactory.getDefault() as SSLSocketFactory
            (factory.createSocket(socket, server.host, server.port, true) as SSLSocket).use { tls ->
                tls.soTimeout = 5000
                tls.sslParameters = tls.sslParameters.apply { endpointIdentificationAlgorithm = "HTTPS" }
                tls.startHandshake()
                if (!current()) return false
                tls.getOutputStream().write(
                    "GET /health HTTP/1.1\r\nHost: ${server.authority}\r\nConnection: close\r\n\r\n".toByteArray()
                )
                val line = tls.getInputStream().bufferedReader().readLine()
                line?.matches(Regex("HTTP/1\\.[01] 200 .*")) == true && active()
            }
        }
    } catch (_: IOException) {
        false
    }

    companion object {
        // Only accept the current app's VPN, with a Tailscale interface address.
        fun vpn(manager: ConnectivityManager): Network? {
            val network = manager.activeNetwork ?: return null
            return network.takeIf {
                manager.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_VPN) == true &&
                    manager.getLinkProperties(it)?.linkAddresses?.any { link ->
                        isTailnet(arrayOf(link.address))
                    } == true
            }
        }

        fun connect(manager: ConnectivityManager, server: Server, current: () -> Boolean): Route? {
            val network = vpn(manager) ?: return null
            if (!current()) return null
            val addresses = network.getAllByName(server.host)
            if (!isTailnet(addresses)) return null
            return addresses.map { Route(manager, network, server, it, current) }.firstOrNull { it.healthy() }
        }
    }
}
