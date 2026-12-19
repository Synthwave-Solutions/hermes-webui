const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('settings', {
  connect: value => ipcRenderer.send('connect', value),
  listen: callback => ipcRenderer.on('state', (_, state) => callback(state))
})
