const dns = require('node:dns/promises')
const net = require('node:net')
const http = require('node:http')
const https = require('node:https')
const { once } = require('node:events')

function parseServer(value) {
  const raw = typeof value === 'string' ? value.trim() : ''
  const match = /^https:\/\/([a-z0-9-]{1,63})\.([a-z0-9-]{1,63})\.ts\.net(?::([0-9]{1,5}))?\/?$/i.exec(raw)
  if (!match || [match[1], match[2]].some(label => /^-|-$/.test(label)) ||
      (match[3] && !(+match[3] >= 1 && +match[3] <= 65535))) {
    throw Error('Vul de HTTPS-server-URL van Tailscale in, eventueel met poortnummer.')
  }
  return new URL(raw)
}

function trusted(server, value, socket = false) {
  if (!URL.canParse(value)) return false
  const url = new URL(value)
  return (url.protocol === 'https:' || (socket && url.protocol === 'wss:')) &&
    url.host === server.host && !url.username && !url.password
}

const tailnet = new net.BlockList()
tailnet.addSubnet('100.64.0.0', 10)
tailnet.addSubnet('fd7a:115c:a1e0::', 48, 'ipv6')

async function magicDNS(hostname, signal) {
  signal?.throwIfAborted()
  const resolver = new dns.Resolver({ timeout: 2000, tries: 1 })
  resolver.setServers(['100.100.100.100'])
  const cancel = () => resolver.cancel()
  signal?.addEventListener('abort', cancel, { once: true })
  try {
    return await resolver.resolve4(hostname)
  } catch (error) {
    if (error.code !== 'ENODATA') throw error
    signal?.throwIfAborted()
    return await resolver.resolve6(hostname)
  } finally { signal?.removeEventListener('abort', cancel) }
}

async function resolveServer(server, lookup = magicDNS, signal) {
  const entries = await lookup(server.hostname, signal)
  signal?.throwIfAborted()
  if (!entries.length || entries.some(address =>
    !tailnet.check(address, net.isIP(address) === 6 ? 'ipv6' : 'ipv4'))) {
    throw Error('Geen privéadres gevonden.')
  }
  return entries[0]
}

// No redirects, no cookies. Preserve the hostname for TLS and pin the route.
async function probe(server, signal = new AbortController().signal) {
  const address = await resolveServer(server, magicDNS, signal)
  signal.throwIfAborted()
  await new Promise((resolve, reject) => {
    const req = https.get({
      hostname: address, port: server.port || 443, servername: server.hostname,
      headers: { Host: server.host }, path: '/health', agent: false,
      signal: AbortSignal.any([signal, AbortSignal.timeout(7000)])
    }, res => {
      let data = ''
      res.setEncoding('utf8')
      res.on('data', chunk => {
        data += chunk
        if (data.length > 65536) res.destroy(Error('health'))
      })
      res.on('error', reject)
      res.on('end', () => {
        try {
          if (res.statusCode === 200 && JSON.parse(data).status === 'ok') return resolve()
        } catch {}
        reject(Error('health'))
      })
    })
    req.on('error', reject)
  })
  return address
}

// Chromium resolves independently of Node. Pass encrypted traffic through a
// single-destination loopback CONNECT listener so a second DNS lookup cannot
// silently move the PWA to a public (Funnel) address. TLS stays end to end.
async function openTunnel(server, address) {
  const port = Number(server.port || 443)
  const sockets = new Set()
  const proxy = http.createServer((_, res) => res.writeHead(403).end())
  proxy.on('connection', socket => {
    sockets.add(socket)
    socket.on('close', () => sockets.delete(socket))
  })
  proxy.on('connect', (req, client, head) => {
    if (req.url !== server.hostname + ':' + port) {
      client.end('HTTP/1.1 403 Forbidden\r\n\r\n')
      return
    }
    const upstream = net.connect(port, address)
    const stop = () => { upstream.destroy(); client.destroy() }
    client.on('close', stop).on('error', stop)
    upstream.on('close', stop).on('error', stop)
    upstream.once('connect', () => {
      client.write('HTTP/1.1 200 Connection Established\r\n\r\n')
      if (head.length) upstream.write(head)
      upstream.pipe(client).pipe(upstream)
    })
  })
  proxy.listen(0, '127.0.0.1')
  await once(proxy, 'listening')
  return {
    port: proxy.address().port,
    close() {
      if (proxy.listening) proxy.close()
      for (const socket of sockets) socket.destroy()
    }
  }
}

module.exports = { parseServer, trusted, resolveServer, probe, openTunnel }
