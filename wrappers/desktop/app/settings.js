const form = document.querySelector('form')
const field = document.querySelector('input')
const button = form.querySelector('button')
const leave = document.querySelector('#leave')
const message = document.querySelector('[role=status]')

window.settings.listen(({ value, error, busy, demo = false }) => {
  document.querySelector('main').hidden = demo
  document.querySelector('aside').hidden = !demo
  if (demo) return leave.focus()
  if (value !== undefined) field.value = value
  field.disabled = button.disabled = busy
  button.textContent = busy ? 'Verbinden…' : error ? 'Opnieuw proberen' : 'Verbinden'
  message.textContent = error || ''
  if (!busy) field.focus()
})

form.addEventListener('submit', event => {
  event.preventDefault()
  window.settings.connect(field.value)
})

document.querySelector('#demo').addEventListener('click', () => window.settings.demo(true))
leave.addEventListener('click', () => window.settings.demo(false))
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !leave.closest('aside').hidden) window.settings.demo(false)
})
