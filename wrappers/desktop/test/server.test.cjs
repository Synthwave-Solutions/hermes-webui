const test = require('node:test')
const assert = require('node:assert/strict')
const http = require('node:http')
const net = require('node:net')
const { once } = require('node:events')
const { parseServer, trusted, resolveServer, openTunnel } = require('../app/server.cjs')

const origin = 'https://mijn-pi.voorbeeld.ts.net:8788'
const url = new URL(origin)

test('only HTTPS Tailscale Serve origins with optional valid port', () => {
  assert.equal(parseServer('  ' + origin.toUpperCase() + '/ ').origin, origin)
  assert.equal(parseServer('https://vps.tail-ab12.ts.net:443').port, '')
  for (const bad of [null, 1, {}, '', 'http://host.tail.ts.net', 'https://tail.ts.net',
    'https://-pi.tail.ts.net','https://host.tail.ts.net.example.org', 'https://100.64.0.2',
    'https://user@host.tail.ts.net', 'https://host.tail.ts.net\\@example.org',
    ...['/../','//','?','#','/user','/a/..','@foo.bar.ts.net',':0',':65536'].map(s=>origin.split(':8788')[0]+s)
  ]) assert.throws(() => parseServer(bad), { message: /server-URL/ })
})

test('requests allow only the same HTTPS origin and its socket endpoint', () => {
  assert.ok(trusted(url, origin + '/api/chat'))
  assert.ok(trusted(url, origin.replace('https','wss') + '/socket', true))
  for (const other of ['file:///tmp/x', 'data:text/html,test', 'https://else.tail.ts.net',
    origin.replace('https','wss'), origin.replace(':8788',''), origin.replace('https','http'),
    origin.replace('https://','https://username@'), 'invalid']) assert.equal(trusted(url, other), false)
})

test('all DNS answers must be tailnet addresses, including after a network change', async () => {
  const lookup = (...addresses) => async () => addresses
  for (const ip of ['100.64.0.1','100.127.255.255','fd7a:115c:a1e0::7777']) {
    assert.equal(await resolveServer(url, lookup(ip)), ip)
    await assert.rejects(resolveServer(url, lookup(ip, '1.2.3.4')))
  }
  for (const ip of ['100.63.255.255','100.128.0.1','fd7a:115c:a1e1::5','::1','192.168.1.1','127.0.0.1']) {
    await assert.rejects(resolveServer(url, lookup(ip)))
  }
  await assert.rejects(resolveServer(url, lookup()))
})

test('Chromium CONNECT goes only to the pinned endpoint and closes on disconnect', async t => {
  const echo = net.createServer(sock => sock.pipe(sock))
  echo.listen(0, '127.0.0.1')
  await once(echo, 'listening')
  t.after(() => echo.close())
  const target = new URL('https://example.tail.ts.net:' + echo.address().port)
  const tunnel = await openTunnel(target, '127.0.0.1')
  t.after(() => tunnel.close())
  async function connect(path) {
    const req = http.request({host:'127.0.0.1', port:tunnel.port, method:'CONNECT', path})
    req.end()
    return once(req, 'connect')
  }
  const [denied, blocked] = await connect('other.tail.ts.net:443')
  assert.equal(denied.statusCode, 403)
  blocked.destroy()
  const [ok, active] = await connect(target.host)
  assert.equal(ok.statusCode, 200)
  active.write('test')
  assert.equal(String((await once(active, 'data'))[0]), 'test')
  tunnel.close()
  await once(active, 'close')
})

test('switching to the demo cancels MagicDNS before it can start a health request', async t => {
  const { Resolver } = require('node:dns/promises')
  const { probe } = require('../app/server.cjs')
  const controller = new AbortController()
  let finish
  t.mock.method(Resolver.prototype, 'resolve4', () => new Promise(resolve => { finish = resolve }))
  const cancel = t.mock.method(Resolver.prototype, 'cancel', () => {})
  const get = t.mock.method(require('node:https'), 'get', () => { throw Error('unexpected HTTPS') })
  const pending = probe(url, controller.signal)
  controller.abort()
  finish(['100.64.0.1'])
  await assert.rejects(pending, { name: 'AbortError' })
  assert.equal(cancel.mock.callCount(), 1)
  assert.equal(get.mock.callCount(), 0)
})
