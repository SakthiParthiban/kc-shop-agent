const fs = require('fs')
const path = require('path')
const file = path.join(__dirname, 'App.jsx')
let code = fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n')

function change(find, to) {
  const found = typeof find === 'string' ? code.includes(find) : find.test(code)
  if (!found) { console.log('NOT FOUND:', String(find)); process.exit(1) }
  code = code.replace(find, (match) => to(match))
}

// header fix
change("bg-[#CE0570] pl-5 text-white $${PAGE ? 'px-[max(20px,calc((100%-860px)/2))]' : 'pr-[92px]'}",
  () => "bg-[#CE0570] text-white ${PAGE ? 'px-[max(20px,calc((100%-860px)/2))]' : 'pl-5 pr-[92px]'}")

// New chat confirm box
change("const t = CLOSE_TEXT[lang] ?? CLOSE_TEXT.en",
  () => "const t = PAGE ? (NEW_TEXT[lang] ?? NEW_TEXT.en) : (CLOSE_TEXT[lang] ?? CLOSE_TEXT.en)")
change("onClick={onMinimize}", () => "onClick={PAGE ? onCancel : onMinimize}")
change(/<button type="button" onClick=\{onCancel\}\n[^\n]*\{t\.keep\}<\/button>/,
  (m) => "{!PAGE && " + m + "}")

// X button -> New chat button (page only)
change(/<button type="button" aria-label="Close chat".*<\/button>/, () =>
`{PAGE ? (
                <button type="button" onClick={() => setConfirmClose(true)}
                  className="cursor-pointer rounded-md border border-white/80 px-3 py-1.5 text-xs font-semibold hover:bg-white/15">
                  {(NEW_TEXT[lang] ?? NEW_TEXT.en).button}
                </button>
              ) : (
                <button type="button" aria-label="Close chat" title="Close" onClick={() => setConfirmClose(true)} className="cursor-pointer"><X className="size-5" /></button>
              )}`)

// Return & Exchange label (Tamil-la click panna error varum)
change("'Track My Order'],", () => "'Track My Order', 'Return & Exchange'],")
change("'ஆர்டர் நிலை'],", () => "'ஆர்டர் நிலை', 'ரிட்டர்ன் & எக்ஸ்சேஞ்ச்'],")

fs.writeFileSync(file, code)
console.log('DONE')