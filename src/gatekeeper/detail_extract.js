() => {
  const head = [...document.querySelectorAll('h2, h3, span, p')].find(e => /^About the job$/i.test((e.innerText || '').trim()));
  let node = head ? (head.closest('section, div') || head.parentElement) : null;
  for (let i = 0; i < 4 && node && node.innerText.length < 400; i++) node = node.parentElement;
  const about = node ? node.innerText : '';
  const TYPES = /^(Full-time|Part-time|Contract|Temporary|Permanent|Internship|Volunteer)$/i;
  const chip = [...document.querySelectorAll('span, li')].find(e => TYPES.test((e.innerText || '').trim()));
  const type = chip ? chip.innerText.trim() : null;
  return type ? 'Employment type: ' + type + '\n' + about : about || null;
}
