#include "Route.h"
#include <assert.h>
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <netdb.h>
#include <net/if.h>
#include <stdio.h>
#include <string.h>

static void check(const char *input, const char *host, int port) {
    char actual[256] = {0};
    assert(sp_parse(input, actual, sizeof(actual)) == port);
    if (port) assert(!strcmp(host, actual));
}

static void test_route(void) {
    char local[64], remote[64];
    struct sockaddr_in ip = {.sin_family = AF_INET}, phone = {.sin_family = AF_INET};
    struct sockaddr_in6 ip6 = {.sin6_family = AF_INET6}, phone6 = {.sin6_family = AF_INET6};
    struct addrinfo result = {.ai_family = AF_INET, .ai_addr = (struct sockaddr *)&ip};
    struct addrinfo result6 = {.ai_family = AF_INET6, .ai_addr = (struct sockaddr *)&ip6};
    struct ifaddrs tunnel = {.ifa_name = "utun3", .ifa_flags = IFF_UP, .ifa_addr = (struct sockaddr *)&phone};
    struct ifaddrs tunnel6 = {.ifa_name = "utun3", .ifa_flags = IFF_UP, .ifa_addr = (struct sockaddr *)&phone6};

    inet_pton(AF_INET, "100.72.0.4", &ip.sin_addr);
    inet_pton(AF_INET, "100.79.1.1", &phone.sin_addr);
    inet_pton(AF_INET6, "fd7a:115c:a1e0::3", &ip6.sin6_addr);
    inet_pton(AF_INET6, "fd7a:115c:a1e0::4", &phone6.sin6_addr);
    assert(sp_select(&result, &tunnel, local, remote, sizeof(local)));
    assert(!strcmp(local, "100.79.1.1") && !strcmp(remote, "100.72.0.4"));
    assert(!sp_select(&result, NULL, local, remote, sizeof(local)));
    tunnel.ifa_name = "en0";
    assert(!sp_select(&result, &tunnel, local, remote, sizeof(local)));
    tunnel.ifa_name = "utun3";
    tunnel.ifa_flags = 0;
    assert(!sp_select(&result, &tunnel, local, remote, sizeof(local)));
    tunnel.ifa_flags = IFF_UP;
    assert(!sp_select(&result6, &tunnel, local, remote, sizeof(local)));
    assert(sp_select(&result6, &tunnel6, local, remote, sizeof(local)));
    assert(!strcmp(remote, "fd7a:115c:a1e0::3"));
    result6.ai_next = &result;
    tunnel.ifa_next = &tunnel6;
    assert(sp_select(&result6, &tunnel, local, remote, sizeof(local)));
    assert(!strcmp(remote, "100.72.0.4"));
    inet_pton(AF_INET, "8.8.8.8", &ip.sin_addr);
    assert(!sp_select(&result6, &tunnel, local, remote, sizeof(local)));
}

int main(void) {
    test_route();
    check("https://mijn-pi.voorbeeld.ts.net:8788/", "mijn-pi.voorbeeld.ts.net", 8788);
    check("HTTPS://A.B.TS.NET", "a.b.ts.net", 443);
    check("https://a.b.ts.net:1", "a.b.ts.net", 1);
    check("https://a.b.ts.net:65535", "a.b.ts.net", 65535);
    const char *bad[] = {
        "", "http://a.b.ts.net", "https://a.b.ts.net:0", "https://a.b.ts.net:65536",
        "https://a.b.ts.net:+80", "https://a.b.ts.net: 80", "https://a.b.ts.net:",
        "https://a.b.ts.net:8080/a", "https://a.b.ts.net?key=abc", "https://a.b.ts.net#x",
        "https://a.b.ts.net@evil.org", "https://evil.org@a.b.ts.net", "https://a.b.ts.net.evil.org",
        "https://a.b.c.ts.net", "https://a-.b.ts.net", "https://.b.ts.net",
        "https://a.ts.net", "https://a.b.ts.net//", "https://100.64.1.1",
        "https://%61.b.ts.net", "https://a.b.ts.net\\", "https://a.b.ts.net\r\n"
    };
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++) check(bad[i], NULL, 0);

    assert(sp_private("100.64.0.0"));
    assert(sp_private("100.127.255.255"));
    assert(!sp_private("100.63.255.255"));
    assert(!sp_private("100.128.0.0"));
    assert(sp_private("fd7a:115c:a1e0::1"));
    assert(!sp_private("fd7a:115c:a1e1::1"));
    assert(!sp_private("::ffff:100.64.1.1"));
    assert(!sp_private("127.0.0.1"));
    assert(!sp_private("192.168.10.1"));
    assert(!sp_private("8.8.8.8"));
    assert(!sp_private("not-an-address"));
    assert(sp_connect_line("CONNECT a.b.ts.net:8788 HTTP/1.1", "a.b.ts.net", 8788));
    assert(!sp_connect_line("CONNECT a.b.ts.net:443 HTTP/1.1", "a.b.ts.net", 8788));
    assert(!sp_connect_line("CONNECT a.b.ts.net.evil:8788 HTTP/1.1", "a.b.ts.net", 8788));
    assert(!sp_connect_line("GET https://a.b.ts.net:8788 HTTP/1.1", "a.b.ts.net", 8788));
    assert(!sp_connect_line("CONNECT a.b.ts.net:8788 HTTP/1.1 ", "a.b.ts.net", 8788));
    puts("iOS endpoint, Tailscale range and tunnel policy passed");
}
