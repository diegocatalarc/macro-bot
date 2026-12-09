// Plantilla de maquetación (sin texto propio): todo el contenido llega en sys.inputs.payload,
// redactado por separado en cada idioma (narrative_es.py / narrative_en.py).
#let P = json(bytes(sys.inputs.payload))
#let L = P.labels
#let ink = rgb("#191919")
#let ink2 = rgb("#666666")
#let accent = rgb("#1b64be")
#let tint = rgb("#f2f7fd")
#let hair = rgb("#e7e7e7")

#set document(title: P.title, date: auto)
#set text(font: "Inter", size: 9.6pt, lang: P.lang, fill: ink, hyphenate: true)
#set par(justify: true, leading: 0.62em, spacing: 0.95em)
#set page(
  paper: "a4", margin: (x: 2.1cm, top: 2.2cm, bottom: 2.0cm),
  header: context {
    if counter(page).get().first() > 1 [
      #set text(size: 7.5pt, fill: ink2)
      #P.title #h(1fr) #P.date
      #v(-4pt)
      #line(length: 100%, stroke: 0.4pt + hair)
    ]
  },
  footer: context {
    set text(size: 7.5pt, fill: ink2)
    if counter(page).get().first() > 1 [
      #P.subtitle #h(1fr) #counter(page).display()
    ]
  },
)
#show heading.where(level: 1): it => {
  v(0.6em)
  block(text(size: 15pt, weight: "semibold", fill: accent, it.body))
  v(0.2em)
}
#show heading.where(level: 2): it => block(above: 1.1em, below: 0.5em, text(size: 11pt, weight: "semibold", it.body))
#show figure.caption: it => align(left, text(size: 8.5pt, weight: "semibold", it))
#set figure(supplement: L.figure, gap: 0.5em)
#set figure.caption(position: top)

// ---------------------------------------------------------------- portada
#v(3.2cm)
#text(size: 10pt, fill: ink2, upper(P.subtitle))
#v(0.3cm)
#block(width: 88%, text(size: 25pt, weight: "bold", fill: ink, P.title))
#v(0.2cm)
#text(size: 12pt, fill: ink2, P.date)
#v(1.2cm)
#block(fill: tint, inset: 14pt, radius: 4pt, width: 100%)[
  #text(size: 10.5pt, weight: "semibold", fill: accent, L.summary)
  #v(0.2em)
  #set par(justify: false)
  #for s in P.summary [
    #block(below: 0.75em)[#grid(columns: (10pt, 1fr), text(fill: accent, "■"), text(size: 9.4pt, s))]
  ]
]
#v(1fr)
#block(stroke: (top: 0.4pt + hair), inset: (top: 8pt), width: 100%,
  text(size: 7.5pt, fill: ink2, P.disclaimer))
#pagebreak()

// ---------------------------------------------------------------- cifras clave
= #L.key_figures
#table(
  columns: (1fr, auto, auto), stroke: none, inset: (x: 6pt, y: 5pt),
  align: (left, right, right),
  table.hline(stroke: 0.6pt + ink2),
  table.header(text(fill: ink2, size: 8.5pt, L.indicator), text(fill: ink2, size: 8.5pt, L.value),
               text(fill: ink2, size: 8.5pt, L.period)),
  table.hline(stroke: 0.4pt + hair),
  ..P.key_figures.map(r => (r.at(0), text(weight: "semibold", r.at(1)), text(fill: ink2, r.at(2)))).flatten(),
  table.hline(stroke: 0.6pt + ink2),
)
#v(0.6em)
#outline(title: P.toc_title, depth: 1, indent: 0pt)

// ---------------------------------------------------------------- secciones
#for sec in P.sections [
  #pagebreak(weak: true)
  #heading(level: 1, sec.title)
  #for p in sec.paragraphs [ #par(p) ]
  #for fig in sec.figures [
    #figure(
      block(width: 100%)[
        #image(fig.chart + ".svg", width: 100%)
        #align(left, text(size: 7pt, fill: ink2, L.source + ": " + fig.source))
      ],
      caption: fig.caption, kind: image,
    ) #label("fig-" + fig.chart)
    #v(0.4em)
  ]
]

// ---------------------------------------------------------------- anexo
#pagebreak()
#heading(level: 1, P.annex.title)
#for p in P.annex.paragraphs [ #par(p) ]
#if "tables" in P.annex [
  #for t in P.annex.tables [
    #heading(level: 2, t.title)
    #table(
      columns: t.header.len(), stroke: none, inset: (x: 5pt, y: 3.5pt),
      align: (x, _) => if x == 0 { left } else { right },
      table.hline(stroke: 0.6pt + ink2),
      table.header(..t.header.map(h => text(fill: ink2, size: 8pt, h))),
      table.hline(stroke: 0.4pt + hair),
      ..t.rows.flatten().map(c => text(size: 8pt, c)),
      table.hline(stroke: 0.6pt + ink2),
    )
  ]
]
