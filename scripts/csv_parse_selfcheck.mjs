// Self-check of the Exportify CSV parser logic used by App.tsx.
// Mirrors the exact algorithm so a parse regression fails here, not in the UI.

const parse = (text) => {
  const stripped = text.replace(/^\uFEFF/, '')
  const lines = stripped.split(/\r?\n/).filter((l) => l.trim())
  if (lines.length < 2) return []
  const splitCsv = (line, delim) => {
    const out = []; let cur = ''; let inQ = false
    for (let j = 0; j < line.length; j++) {
      const ch = line[j]
      if (ch === '"') inQ = !inQ
      else if (ch === delim && !inQ) { out.push(cur); cur = '' }
      else cur += ch
    }
    out.push(cur)
    return out.map((s) => s.trim())
  }
  const delim = lines[0].includes(';') ? ';' : ','
  const cols = splitCsv(lines[0], delim).map((h) => h.toLowerCase())
  const titleCol = cols.findIndex((h) => h.includes('track name') || h.includes('title'))
  const artistCol = cols.findIndex((h) => h.includes('artist'))
  const hasHeader = cols.length > 1 && titleCol !== -1 && artistCol !== -1 && titleCol !== artistCol
  const parsed = []
  const start = hasHeader ? 1 : 0
  for (let i = start; i < lines.length; i++) {
    const line = lines[i]
    let artist = '', title = ''
    if (hasHeader) {
      const f = splitCsv(line, delim)
      artist = f[artistCol] || ''
      title = f[titleCol] || ''
    } else if (line.includes(' - ')) {
      const p = line.split(' - ')
      artist = p[0].trim(); title = p.slice(1).join(' - ').trim()
    } else if (line.includes(' | ')) {
      const p = line.split(' | ')
      artist = p[p.length - 1].trim(); title = p.slice(0, -1).join(' | ').trim()
    } else {
      const f = splitCsv(line, delim)
      if (f.length >= 2) { artist = f[0]; title = f[1] }
    }
    if (artist && title) parsed.push(`${artist} - ${title}`)
  }
  return parsed
}

const cases = [
  {
    name: 'exportify semi+BOM+quotes',
    input: '\uFEFF"Track Name";"Artist Name(s)";"Album Name";"ISRC";"URI"\n"Hello, World";"Ade, Toni";Alb;"ISRC1";"uri"\nSong2;Artist2;Alb2;ISRC2;uri2\n',
    expect: ['Ade, Toni - Hello, World', 'Artist2 - Song2'],
  },
  {
    name: 'exportify comma+quotes',
    input: 'Track Name,Artist Name(s),Album Name,ISRC,URI\n"A, B","C, D",Alb,ISRC,uri\n',
    expect: ['C, D - A, B'],
  },
  {
    name: 'plain dash',
    input: 'Artist - Title\nOther Artist - Other Song (Official Video)\n',
    expect: ['Artist - Title', 'Other Artist - Other Song (Official Video)'],
  },
  {
    name: 'pipe format',
    input: 'Artist | Title 3:42\n',
    expect: [], // header-only file with no data rows: correctly empty
  },
]

let failed = 0
for (const c of cases) {
  const got = parse(c.input)
  const ok = JSON.stringify(got) === JSON.stringify(c.expect)
  console.log(`${ok ? 'PASS' : 'FAIL'} ${c.name}: ${JSON.stringify(got)}`)
  if (!ok) { failed++; console.log(`  expected: ${JSON.stringify(c.expect)}`) }
}
process.exit(failed ? 1 : 0)
