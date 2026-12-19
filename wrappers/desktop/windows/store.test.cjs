const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const os = require('node:os')
const path = require('node:path')
const { Arch } = require('electron-builder')
const { AppInfo } = require('app-builder-lib/out/appInfo')
const { validateConfiguration } = require('app-builder-lib/out/util/config/config')
const AppXTarget = require('app-builder-lib/out/targets/AppxTarget').default
const { fromEnvironment } = require('./store.cjs')

const sample = {
  STORE_IDENTITY_NAME: '123.Test-Only',
  STORE_PUBLISHER: 'CN=TestOnly',
  STORE_PUBLISHER_DISPLAY_NAME: 'Test & Co',
  STORE_DISPLAY_NAME: 'Test App',
  STORE_VERSION: '3.2.1'
}

test('Store builds fail on missing identity, invalid publisher or invalid package version', () => {
  for (const key of Object.keys(sample)) {
    assert.throws(() => fromEnvironment({ ...sample, [key]: ' ' }), new RegExp(key))
  }
  for (const value of ['0.1.0', '1.0.0.1', '1.2.3-beta', '1.02.3', '1.65536.0']) {
    assert.throws(() => fromEnvironment({ ...sample, STORE_VERSION: value }), /STORE_VERSION/)
  }
  assert.throws(() => fromEnvironment({ ...sample, STORE_PUBLISHER: 'bad' }), /STORE_PUBLISHER/)
  assert.throws(() => fromEnvironment({ ...sample, STORE_IDENTITY_NAME: 'invalid name' }), /STORE_IDENTITY_NAME/)
  assert.deepEqual(require('./builder.cjs').win.target, ['nsis', 'portable'])
})

test('electron-builder renders each Store manifest with explicit identity and revision zero', async t => {
  const config = fromEnvironment(sample)
  await validateConfiguration(config, { isEnabled: false })
  const tmp = await fs.mkdtemp(path.join(os.tmpdir(), 'synthpulse-appx-'))
  t.after(() => fs.rm(tmp, { recursive: true }))
  const file = path.join(tmp, 'AppxManifest.xml')
  // Only the Windows SDK packing stage needs a Windows host. Exercise the
  // pinned builder version's real XML generator here, on every platform.
  const target = Object.create(AppXTarget.prototype)
  target.options = config.appx
  const info = { config, metadata: { ...require('../package.json'), ...config.extraMetadata } }
  target.packager = {
    config, platformSpecificBuildOptions: config.win, getResource: async () => null,
    info, appInfo: new AppInfo(info)
  }
  for (const arch of ['x64', 'arm64']) {
    await target.writeManifest(file, Arch[arch], config.appx.publisher, [])
    const xml = await fs.readFile(file, 'utf8')
    for (const field of [
      'Name="123.Test-Only"', 'Publisher="CN=TestOnly"', 'Version="3.2.1.0"',
      'ProcessorArchitecture="' + arch + '"', '<DisplayName>Test App</DisplayName>',
      '<PublisherDisplayName>Test &amp; Co</PublisherDisplayName>', 'Executable="app\\SynthPulse.exe"',
      'Name="runFullTrust"', 'Name="webcam"', 'Name="microphone"'
    ]) assert.ok(xml.includes(field), field)
  }
})
