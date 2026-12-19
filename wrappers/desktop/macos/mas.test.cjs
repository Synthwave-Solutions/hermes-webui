const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { createStoreConfig } = require('./store-config.cjs')

test('a packaging rehearsal cannot produce a signed release', () => {
  const config = createStoreConfig({ SYNTHPULSE_MAS_REHEARSAL: '1' })
  assert.deepEqual(config.mac.target, ['mas'])
  assert.equal(config.mas.identity, null)
  assert.equal(config.mas.provisioningProfile, undefined)
  assert.equal(config.directories.output, 'dist/store-check')
})

test('release requires a real profile, team and build number and refuses ad hoc settings', () => {
  const settings = { APPLE_TEAM_ID: 'ABC123DEF4', SYNTHPULSE_MAS_PROFILE: __filename, SYNTHPULSE_BUILD: '23' }
  for (const key of Object.keys(settings)) assert.throws(() => createStoreConfig({ ...settings, [key]: '' }))
  for (const override of [{SYNTHPULSE_ADHOC:'1'}, {SYNTHPULSE_BUILD:'-1'}, {APPLE_TEAM_ID:'abc'},
      {SYNTHPULSE_MAS_PROFILE:'absent'}, {SYNTHPULSE_MAS_REHEARSAL:'1'}]) {
    assert.throws(() => createStoreConfig({ ...settings, ...override }))
  }
  const release = createStoreConfig(settings)
  assert.equal(release.forceCodeSigning, true)
  assert.equal(release.mas.provisioningProfile, __filename)
  assert.equal(release.mac.bundleVersion, '23')
  assert.equal(release.mac.extendInfo.ElectronTeamID, 'ABC123DEF4')
  assert.equal(release.mac.identity, undefined)
  assert.equal(release.directories.output, 'dist/store-23')
  for (const file of [release.mas.entitlements, release.mas.entitlementsInherit]) {
    assert.ok(fs.existsSync(path.resolve(file)))
  }
})
