const path = require('node:path')
const { readFile } = require('node:fs/promises')
const demoFiles = Object.keys(require('./app/demo-files.cjs'))

module.exports = {
  appId: 'solutions.synthwave.synthpulse',
  productName: 'SynthPulse',
  asar: true,
  files: [
    'app/**/*',
    { from: '../demo/site', to: 'demo', filter: demoFiles }
  ],
  directories: { output: 'dist' },
  async afterPack({ packager, appOutDir }) {
    const { extractFile } = require('@electron/asar')
    const archive = path.join(packager.getResourcesDir(appOutDir), 'app.asar')
    for (const file of demoFiles) {
      const expected = await readFile(path.resolve(__dirname, '../demo/site', file))
      if (!expected.length || !expected.equals(extractFile(archive, path.join('demo', file)))) {
        throw Error('Missing or outdated demo file in app.asar: ' + file)
      }
    }
  }
}
