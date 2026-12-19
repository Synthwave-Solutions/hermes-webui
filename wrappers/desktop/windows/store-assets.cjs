// Run with the same Electron used to build the app. Avoid the sample logos
// bundled with the Windows SDK, including the default wide Start tile.
const { app, nativeImage } = require('electron')
const fs = require('node:fs')
const path = require('node:path')

try {
  const dir = path.join(__dirname, '../dist/store-resources/appx')
  fs.mkdirSync(dir, { recursive: true })
  const logo = nativeImage.createFromPath(path.join(__dirname, '../app/icon.png'))
  if (logo.isEmpty()) throw Error('Missing SynthPulse app icon')
  for (const [file, size] of [['StoreLogo', 50], ['Square44x44Logo', 44], ['Square150x150Logo', 150]]) {
    const image = logo.resize({ width: size, height: size, quality: 'best' })
    fs.writeFileSync(path.join(dir, file + '.png'), image.toPNG())
  }
  const pixels = logo.resize({ width: 150, height: 150, quality: 'best' }).toBitmap()
  const wide = Buffer.alloc(310 * 150 * 4)
  for (let y = 0; y < 150; y++) pixels.copy(wide, (y * 310 + 80) * 4, y * 600, (y + 1) * 600)
  const tile = nativeImage.createFromBitmap(wide, { width: 310, height: 150 })
  fs.writeFileSync(path.join(dir, 'Wide310x150Logo.png'), tile.toPNG())
  app.exit(0)
} catch (error) {
  console.error(error.message)
  app.exit(1)
}
