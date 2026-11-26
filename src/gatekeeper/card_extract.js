() => [...document.querySelectorAll('[componentkey^="job-card-component-ref-"]')].map(d => ({
  ck: d.getAttribute('componentkey'),
  lines: d.innerText.split('\n').map(s => s.trim()).filter(Boolean),
  text: d.innerText,
}))
