#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Returns the HTTPS port, or zero on rejection.
uint16_t sp_parse(const char *url, char *host, size_t capacity);
bool sp_private(const char *ip);
bool sp_connect_line(const char *line, const char *host, uint16_t port);
// Resolve once, reject mixed public/private records, and find a matching
// source address on an active Tailscale tunnel. Run outside the main queue.
bool sp_route(const char *host, char *source, char *destination, size_t capacity);
struct addrinfo;
struct ifaddrs;
bool sp_select(const struct addrinfo *addresses, const struct ifaddrs *interfaces,
               char *source, char *destination, size_t capacity);
