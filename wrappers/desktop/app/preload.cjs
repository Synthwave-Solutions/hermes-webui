const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('settings', {
  demo: active => ipcRenderer.send('demo', active),
  connect: value => ipcRenderer.send('connect', value),
  listen: callback => ipcRenderer.on('state', (_, state) => callback(state))
})
