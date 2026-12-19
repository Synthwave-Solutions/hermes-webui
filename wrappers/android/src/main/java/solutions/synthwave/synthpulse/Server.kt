package solutions.synthwave.synthpulse

import java.net.InetAddress

class Server private constructor(val host: String, val port: Int) {
    val authority = "$host:$port"
    val origin = "https://" + if (port == 443) host else authority

    fun allows(url: String): Boolean {
        val boundary = url.indexOfAny(charArrayOf('/', '?', '#'), startIndex = 8)
        val authority = if (boundary == -1) url else url.substring(0, boundary)
        return authority == authority.trim() && parse(authority)?.origin == origin
    }

    companion object {
        private const val LABEL = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        private val pattern = Regex("https://($LABEL\\.$LABEL\\.ts\\.net)(?::([1-9][0-9]{0,4}))?/?")

        fun parse(input: String): Server? {
            val trimmed = input.trim()
            if (trimmed.any { it.code !in 33..126 }) return null
            val parts = pattern.matchEntire(trimmed.lowercase()) ?: return null
            val port = parts.groups[2]?.value?.toInt() ?: 443
            return if (port <= 65535) Server(parts.groupValues[1], port) else null
        }
    }
}

fun isTailnet(addresses: Array<InetAddress>): Boolean = addresses.isNotEmpty() && addresses.all {
    val bytes = it.address
    when (bytes.size) {
        4 -> bytes[0].toInt() == 100 && bytes[1].toInt() in 64..127
        16 -> bytes.copyOfRange(0, 6).contentEquals(
            byteArrayOf(0xfd.toByte(), 0x7a, 0x11, 0x5c, 0xa1.toByte(), 0xe0.toByte())
        )
        else -> false
    }
}
