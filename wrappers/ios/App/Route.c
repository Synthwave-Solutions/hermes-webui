#include "Route.h"
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <netdb.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

static bool label(const char *start, size_t count) {
    if (!count || count > 63 || *start == '-' || start[count - 1] == '-') return false;
    return strspn(start, "abcdefghijklmnopqrstuvwxyz0123456789-") == count;
}

uint16_t sp_parse(const char *url, char *host, size_t capacity) {
    if (strncasecmp(url, "https://", 8)) return 0;
    const char *start = url + 8;
    size_t count = strcspn(start, ":/");
    if (!count || count >= capacity) return 0;
    for (size_t i = 0; i < count; ++i) {
        char c = start[i];
        host[i] = c >= 'A' && c <= 'Z' ? (char)(c + 'a' - 'A') : c;
    }
    host[count] = 0;
    const char *dot = strchr(host, '.');
    if (!dot || !label(host, dot - host)) return 0;
    const char *suffix = strchr(dot + 1, '.');
    if (!suffix || strcmp(suffix, ".ts.net") || !label(dot + 1, suffix - dot - 1)) return 0;

    const char *rest = start + count;
    unsigned port = 443;
    if (*rest == ':') {
        ++rest;
        port = 0;
        while (*rest >= '0' && *rest <= '9') {
            port = port * 10 + (unsigned)(*rest++ - '0');
            if (port > UINT16_MAX) return 0;
        }
    }
    return (!*rest || !strcmp(rest, "/")) ? (uint16_t)port : 0;
}

bool sp_private(const char *ip) {
    struct in_addr v4;
    struct in6_addr v6;
    static const unsigned char prefix[] = {0xfd, 0x7a, 0x11, 0x5c, 0xa1, 0xe0};
    if (inet_pton(AF_INET, ip, &v4) == 1)
        return (ntohl(v4.s_addr) & 0xffc00000u) == 0x64400000u;
    return inet_pton(AF_INET6, ip, &v6) == 1 && !memcmp(v6.s6_addr, prefix, sizeof(prefix));
}

bool sp_connect_line(const char *line, const char *host, uint16_t port) {
    char wanted[256];
    int n = snprintf(wanted, sizeof(wanted), "CONNECT %s:%u HTTP/1.1", host, (unsigned)port);
    return n > 0 && (size_t)n < sizeof(wanted) && !strcasecmp(line, wanted);
}

static bool private_address(const struct sockaddr *address, char *output) {
    const void *bytes;
    if (address->sa_family == AF_INET) bytes = &((const struct sockaddr_in *)address)->sin_addr;
    else if (address->sa_family == AF_INET6) bytes = &((const struct sockaddr_in6 *)address)->sin6_addr;
    else return false;
    return inet_ntop(address->sa_family, bytes, output, INET6_ADDRSTRLEN) && sp_private(output);
}

bool sp_route(const char *host, char *source, char *destination, size_t capacity) {
    struct addrinfo hints = {.ai_family = AF_UNSPEC, .ai_socktype = SOCK_STREAM};
    struct addrinfo *addresses = NULL;
    struct ifaddrs *interfaces = NULL;
    if (capacity < INET6_ADDRSTRLEN || getaddrinfo(host, NULL, &hints, &addresses)) return false;
    bool found = false;
    if (getifaddrs(&interfaces) == 0) {
        found = sp_select(addresses, interfaces, source, destination, capacity);
        freeifaddrs(interfaces);
    }
    freeaddrinfo(addresses);
    return found;
}

bool sp_select(const struct addrinfo *addresses, const struct ifaddrs *interfaces,
               char *source, char *destination, size_t capacity) {
    if (capacity < INET6_ADDRSTRLEN) return false;
    bool found = false;
    char address[INET6_ADDRSTRLEN];
    for (const struct addrinfo *item = addresses; item; item = item->ai_next) {
        if (!private_address(item->ai_addr, address)) {
            found = false;
            break;
        }
        // Prefer IPv4 where a local and remote address of both families exist.
        if (found && item->ai_family == AF_INET6) continue;
        for (const struct ifaddrs *it = interfaces; it; it = it->ifa_next) {
            if (!it->ifa_addr || it->ifa_addr->sa_family != item->ai_family ||
                !(it->ifa_flags & IFF_UP) || strncmp(it->ifa_name, "utun", 4)) continue;
            char local[INET6_ADDRSTRLEN];
            if (!private_address(it->ifa_addr, local)) continue;
            strcpy(source, local);
            strcpy(destination, address);
            found = true;
            break;
        }
    }
    return found;
}
