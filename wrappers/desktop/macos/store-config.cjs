const fs = require('node:fs')
const path = require('node:path')
const desktop = require('./builder.cjs')

function createStoreConfig(env) {
  const {
    APPLE_TEAM_ID: team,
    SYNTHPULSE_MAS_PROFILE: profile,
    SYNTHPULSE_BUILD: build
  } = env
  const rehearsal = env.SYNTHPULSE_MAS_REHEARSAL === '1'
  if (env.SYNTHPULSE_ADHOC || desktop.mac.identity === '-') {
    throw Error('Remove SYNTHPULSE_ADHOC for the Mac App Store.')
  }
  if (rehearsal) {
    if (profile || team || build) throw Error('Keep signing inputs outside the unsigned packaging check.')
  } else {
    if (!/^[A-Z0-9]{10}$/.test(team || '')) throw Error('Provide APPLE_TEAM_ID.')
    if (!/^[1-9][0-9]{0,3}$/.test(build || '')) throw Error('Set SYNTHPULSE_BUILD to 1–9999.')
    if (!profile || !path.isAbsolute(profile) || !fs.statSync(profile, {throwIfNoEntry:false})?.isFile()) {
      throw Error('Provide an absolute path to the Mac App Store provisioning profile in SYNTHPULSE_MAS_PROFILE.')
    }
  }

  return {
    ...desktop,
    directories: { output: rehearsal ? 'dist/store-check' : 'dist/store-' + build },
    forceCodeSigning: !rehearsal,
    mac: {
      ...desktop.mac,
      target: ['mas'],
      ...(!rehearsal && {
        bundleVersion: build,
        extendInfo: { ...desktop.mac.extendInfo, ElectronTeamID: team }
      })
    },
    mas: {
      type: 'distribution',
      entitlements: 'macos/store.plist',
      entitlementsInherit: 'macos/inherit.plist',
      ...(rehearsal ? { identity: null } : { provisioningProfile: profile })
    }
  }
}

module.exports = { createStoreConfig }
