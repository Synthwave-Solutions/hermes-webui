const { desktopCapturer, dialog } = require('electron')
const { trusted } = require('./server.cjs')

// Grants last only for this open view. OS camera and recording permissions
// remain independent of the permissions used by SynthPulse agent tools.
function configureMedia(session, win, wc, server) {
  const granted = new Set()
  const active = () => !wc.isDestroyed() && trusted(server, wc.getURL())
  const allowed = (contents, details) => contents === wc && active() && details.isMainFrame &&
    trusted(server, details.requestingUrl || details.securityOrigin)

  session.setPermissionCheckHandler((contents, type, origin, details) =>
    allowed(contents, details) && trusted(server, origin) &&
    (type === 'display-capture' || (type === 'media' && granted.has(details.mediaType))))

  session.setPermissionRequestHandler(async (contents, type, callback, details) => {
    if (!allowed(contents, details)) return callback(false)
    if (type === 'display-capture') return callback(true)
    if (type !== 'media' || !details.mediaTypes?.length) return callback(false)
    const needed = details.mediaTypes.filter(key => !granted.has(key))
    if (needed.length) {
      const devices = needed.map(key => key === 'audio' ? 'microfoon' : 'camera').join(' en ')
      try {
        const { response } = await dialog.showMessageBox(win, {
          message: 'Mag SynthPulse je ' + devices + ' gebruiken?',
          detail: server.host, buttons: ['Annuleren', 'Toestaan'], cancelId: 0
        })
        if (response !== 1 || !active()) return callback(false)
        needed.forEach(device => granted.add(device))
      } catch { return callback(false) }
    }
    callback(true)
  })

  session.setDisplayMediaRequestHandler(async (request, callback) => {
    if (!active() || !request.userGesture || request.frame !== wc.mainFrame ||
        !trusted(server, request.securityOrigin)) return callback({})
    try {
      const screens = await desktopCapturer.getSources({ types: ['screen'] })
      if (!screens.length) return callback({})
      const { response } = await dialog.showMessageBox(win, {
        message: 'Welk scherm wil je delen met SynthPulse?',
        detail: server.host,
        buttons: ['Annuleren', ...screens.map(source => source.name)],
        cancelId: 0
      })
      const video = screens[response - 1]
      callback(video && active() && request.frame === wc.mainFrame ? { video } : {})
    } catch { callback({}) }
  }, { useSystemPicker: true })
}
module.exports = { configureMedia }
