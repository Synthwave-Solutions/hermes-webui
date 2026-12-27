// Some browsers require an explicit click after a cross-app redirect.
history.replaceState(null, '', location.pathname)
location.replace(document.getElementById('resume').href)
