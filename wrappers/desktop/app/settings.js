const form = document.querySelector('form')
const field = document.querySelector('input')
const button = document.querySelector('button')
const message = document.querySelector('[role=status]')

window.settings.listen(({ value, error, busy }) => {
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
