const desktop = require('../builder.cjs')

module.exports = {
  ...desktop,
  toolsets: { nsis: '1.2.1' },
  win: {
    icon: 'app/icon.png',
    target: ['nsis', 'portable']
  },
  nsis: {
    artifactName: '${productName}-${version}-Windows-${arch}-Setup.${ext}',
    oneClick: true,
    perMachine: false,
    packElevateHelper: false
  },
  portable: {
    artifactName: '${productName}-${version}-Windows-${arch}-Portable.${ext}',
    requestExecutionLevel: 'user'
  }
}
