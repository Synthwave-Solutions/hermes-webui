const path = require('node:path')
const { execFileSync } = require('node:child_process')
const desktop = require('../builder.cjs')

function fromEnvironment(env) {
  function required(key, pattern) {
    const value = env[key]
    if (!value || value !== value.trim() || /[\x00-\x1f]/.test(value) || (pattern && !pattern.test(value))) {
      throw Error('Missing or invalid ' + key)
    }
    return value
  }

  // The Store owns the fourth version component. It also rejects major 0,
  // so its release sequence must be independent of pre-1.0 desktop builds.
  const version = required('STORE_VERSION', /^[1-9]\d{0,4}(?:\.(?:0|[1-9]\d{0,4})){2}$/)
  if (version.split('.').some(part => Number(part) > 65535)) throw Error('Invalid STORE_VERSION')
  return {
    ...desktop,
    directories: { ...desktop.directories, buildResources: 'dist/store-resources' },
    extraMetadata: { version },
    win: { icon: 'app/icon.png', target: ['appx'], signExecutable: false },
    appx: {
      artifactName: '${productName}-${version}-Windows-${arch}.${ext}',
      identityName: required('STORE_IDENTITY_NAME', /^[a-zA-Z0-9.-]{3,50}$/),
      publisher: required('STORE_PUBLISHER', /^CN=\S.+/),
      publisherDisplayName: required('STORE_PUBLISHER_DISPLAY_NAME'),
      displayName: required('STORE_DISPLAY_NAME'),
      applicationId: desktop.productName,
      setBuildNumber: false,
      languages: ['nl-NL'],
      capabilities: ['internetClient', 'privateNetworkClientServer', 'microphone', 'webcam'],
      backgroundColor: '#0A111E'
    }
  }
}

module.exports = () => {
  const config = fromEnvironment(process.env)
  // Prepare all four logos before the packager scans its resources directory.
  execFileSync(require('electron'), [path.join(__dirname, 'store-assets.cjs')], { stdio: 'inherit' })
  return config
}
module.exports.fromEnvironment = fromEnvironment
