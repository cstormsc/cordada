"""What the assistant may answer from, and how it finds the relevant passages.

Sources: the methodology topics (Tema), the glossary and the client's own documents
(Documento) in the field guide. Nothing is trained: each question picks the passages that
share the most words with it (BM25) and only those go to the model, so a small local model
with a short context can answer from a few hundred pages.
"""

import html
import io
import math
import re
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass

from django.core.cache import cache
from django.urls import reverse

from apps.catalogs.models import Scale, SystemCatalog, SystemCatalogItem
from apps.guia import anchors, glosario
from apps.guia.models import Documento, Tema

FRAGMENTO_CHARS = 1200  # ~300 tokens: five of them fit a small model's context easily
SOLAPE_CHARS = 200
MAX_TEXTO_CHARS = 400_000  # per document; the rest is ignored
MAX_FILAS_EXCEL = 2000
CACHE_SEGUNDOS = 30 * 24 * 3600
PREFIJO_GLOSARIO = "Glosario: "
BONO_TERMINO = 10  # above any ordinary word match

# Formats whose text the assistant can read. Images and links are listed as not read.
LEGIBLES = {"pdf", "txt", "csv", "docx", "pptx", "xlsx"}

STOPWORDS = set(
    """a al algo como con cual cuando de del desde donde el ella ellas ellos en entre era es
    esa ese eso esta este esto estos estas fue ha hay la las le les lo los mas me mi muy nada
    ni no nos o para pero por que se sea ser si sin sobre son su sus tambien te tiene tu un
    una uno unos unas y ya yo cual cuales quien quienes cuanto cuantos hacer hace puedo puede
    debo debe llama llaman llamo dime explica explicame""".split()  # last ones: question phrasing
)


@dataclass
class Fuente:
    titulo: str
    texto: str
    url: str


@dataclass
class Fragmento:
    titulo: str
    texto: str
    url: str


@dataclass
class NoLeido:
    titulo: str
    motivo: str


# --- Sources ---


def fuentes(client_slug):
    """All sources for the current client, plus the documents that could not be read."""
    guia_url = reverse("guia:index", args=[client_slug])
    out = [
        Fuente(t.titulo, t.contenido, f"{guia_url}#{t.anchor}")
        for t in Tema.objects.filter(is_active=True)
    ]
    # One source per term, so "¿qué es…?" retrieves that definition and links straight to it.
    for seccion, items in glosario.SECCIONES:
        for key, term, definition in items:
            out.append(
                Fuente(
                    f"{PREFIJO_GLOSARIO}{term}",
                    f"{term} ({seccion}): {definition}",
                    f"{guia_url}#{glosario.anchor(key)}",
                )
            )

    # The system catalogs (times, fronts, ticket categories...) and the scales, as on the page.
    # Each value with its description, plus the whole list in one passage, so
    # "¿qué categorías de ticket existen?" gets every value and not only four.
    por_catalogo = {}
    for item in SystemCatalogItem.objects.active().order_by("catalog", "order", "pk"):
        por_catalogo.setdefault(item.catalog, []).append(item)
    for codigo, items in por_catalogo.items():
        catalogo = str(SystemCatalog(codigo).label)
        url = f"{guia_url}#{anchors.catalogo(codigo)}"
        for item in items:
            if not item.help_text.strip():
                continue  # only its name, already in the whole list below
            texto = f"{item.label} ({catalogo}). {item.help_text}".strip()
            out.append(Fuente(f"{catalogo}: {item.label}", texto, url))
        lista = ", ".join(i.label for i in items)
        out.append(Fuente(catalogo, f"{catalogo} ({len(items)} en total): {lista}.", url))
    for escala in Scale.objects.prefetch_related("levels"):
        niveles = "\n".join(
            f"{n.value} {n.label}: {n.definition}" for n in escala.levels.order_by("value")
        )
        out.append(
            Fuente(
                f"Escala: {escala.name}",
                f"Escala de {escala.name}. {escala.help_text}\n{niveles}",
                f"{guia_url}#{anchors.escala(escala.code)}",
            )
        )

    no_leidos = []
    for doc in Documento.objects.order_by("pk"):
        titulo = str(doc)
        if not doc.archivo:
            no_leidos.append(NoLeido(titulo, "es un enlace"))
            continue
        ext = doc.archivo.name.rsplit(".", 1)[-1].lower()
        if ext not in LEGIBLES:
            no_leidos.append(NoLeido(titulo, f"formato {ext} no legible"))
            continue
        texto = texto_documento(doc, ext)
        if not texto.strip():
            no_leidos.append(NoLeido(titulo, "no se pudo extraer texto (¿es un escaneo?)"))
            continue
        if doc.descripcion:
            texto = f"{doc.descripcion}\n{texto}"
        url = reverse("guia:descargar_documento", args=[client_slug, doc.pk])
        out.append(Fuente(titulo, texto, url))
    return out, no_leidos


def texto_documento(doc, ext):
    """Extracted text, cached by file name (each upload gets a new random name)."""
    key = f"asistente:texto:{doc.client_id}:{doc.archivo.name}"
    texto = cache.get(key)
    if texto is None:
        try:
            with doc.archivo.open("rb") as f:
                texto = extraer_texto(f.read(), ext)
        except Exception:  # a damaged or unusual file must not break the assistant
            texto = ""
        cache.set(key, texto, CACHE_SEGUNDOS)
    return texto


def extraer_texto(data: bytes, ext: str) -> str:
    texto = EXTRACTORES[ext](data)
    return re.sub(r"[ \t]+", " ", texto)[:MAX_TEXTO_CHARS]


def _pdf(data):
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join(page.extract_text() or "" for page in reader.pages)


def _plano(data):
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return ""


def _xml_texto(xml, tag):
    """Text of Office XML, one paragraph per line, without an XML parser."""
    parrafos = re.split(r"</(?:w|a):p>", xml)
    lineas = ("".join(re.findall(rf"<{tag}(?:\s[^>]*)?>([^<]*)</{tag}>", p)) for p in parrafos)
    return "\n".join(html.unescape(linea) for linea in lineas if linea.strip())


def _docx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return _xml_texto(z.read("word/document.xml").decode("utf-8", "replace"), "w:t")


def _pptx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        slides = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        slides.sort(key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
        return "\n\n".join(_xml_texto(z.read(n).decode("utf-8", "replace"), "a:t") for n in slides)


def _xlsx(data):
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    lineas = []
    for ws in wb.worksheets:
        lineas.append(f"Hoja {ws.title}")
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= MAX_FILAS_EXCEL:
                break
            celdas = [str(c) for c in row if c not in (None, "")]
            if celdas:
                lineas.append(" | ".join(celdas))
    wb.close()
    return "\n".join(lineas)


EXTRACTORES = {
    "pdf": _pdf,
    "txt": _plano,
    "csv": _plano,
    "docx": _docx,
    "pptx": _pptx,
    "xlsx": _xlsx,
}


# --- Retrieval ---


def palabras(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto.lower())
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return [
        _raiz(w) for w in re.findall(r"[a-z0-9]+", sin_tildes) if len(w) > 2 and w not in STOPWORDS
    ]


SUFIJOS = sorted(
    "aciones acion amente mente ados adas idos idas ado ada ido ida ar er ir an en a o".split(),
    key=len,
    reverse=True,
)


def _raiz(w):
    """A rough Spanish stem, so forms of a word match: impactos / impacto,
    campeones / campeón, deriva / derivado / derivar, comunicación / comunicar."""
    if len(w) > 3 and w.endswith("s"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    for sufijo in SUFIJOS:
        if w.endswith(sufijo) and len(w) - len(sufijo) >= 3:
            return w[: -len(sufijo)]
    return w


def fragmentar(fuente):
    """Splits a source into overlapping passages, cutting at paragraph breaks when it can."""
    texto = fuente.texto.strip()
    pedazos, inicio = [], 0
    while inicio < len(texto):
        fin = min(inicio + FRAGMENTO_CHARS, len(texto))
        if fin < len(texto):
            corte = texto.rfind("\n", inicio + FRAGMENTO_CHARS // 2, fin)
            if corte == -1:
                corte = texto.rfind(" ", inicio + FRAGMENTO_CHARS // 2, fin)
            if corte != -1:
                fin = corte
        pedazos.append(texto[inicio:fin].strip())
        if fin >= len(texto):
            break
        inicio = max(fin - SOLAPE_CHARS, inicio + 1)
    return [Fragmento(fuente.titulo, p, fuente.url) for p in pedazos if p]


def nombres_del_termino(titulo):
    """The ways a term can be named: "Agentes de cambio / Campeones" and
    "Gestión del cambio (Change Management)" each give two, as sets of words."""
    if ": " in titulo:
        prefijo, titulo = titulo.split(": ", 1)
        if f"{prefijo}: " not in (PREFIJO_GLOSARIO, "Escala: "):
            return []  # a catalog value ("Frentes: Impactos") is not the definition of a term
    partes = re.findall(r"\(([^)]*)\)", titulo) + re.split(
        r"\s*/\s*", re.sub(r"\(.*?\)", "", titulo)
    )
    return [set(palabras(p)) for p in partes if palabras(p)]


def nombra_un_termino(pregunta, lista_fuentes):
    """True if the question names a defined term in full ("¿y qué es la bitácora?"): it
    stands on its own, so it is not a follow-up of the previous question."""
    consulta = set(palabras(pregunta))
    return any(
        t <= consulta for fuente in lista_fuentes for t in nombres_del_termino(fuente.titulo)
    )


PUNTAJE_RELATIVO = 0.35  # passages scoring under this share of the best one are left out
MAX_POR_FUENTE = 2  # passages of one long topic, so it does not crowd out the rest
PESO_CONTEXTO = 0.3  # words of the previous question help, but never outweigh the new one
MARCO = set(palabras("Cordada"))
# Everyday words for the framework's own names: people ask about "etapas", the guide
# speaks of "tiempos".
SINONIMOS = {
    w: set(palabras(otros))
    for grupo, otros in [("etapa fase", "tiempo"), ("tiempo", "etapa")]
    for w in palabras(grupo)
}
PESO_SINONIMO = 0.7


def unir_por_fuente(fragmentos):
    """One passage per source, in order of first appearance, so the answer cites each
    source under a single number. Neighbouring passages lose their shared overlap."""
    por_titulo = {}
    for f in fragmentos:
        previo = por_titulo.get((f.titulo, f.url))
        if previo is None:
            por_titulo[(f.titulo, f.url)] = Fragmento(f.titulo, f.texto, f.url)
            continue
        inicio = previo.texto.find(f.texto[:60])
        if inicio != -1 and f.texto.startswith(previo.texto[inicio:]):
            previo.texto = previo.texto[:inicio] + f.texto
        else:
            previo.texto += "\n[…]\n" + f.texto
    return list(por_titulo.values())


def buscar(pregunta, lista_fuentes, k=4, contexto=""):
    """The k passages that best match the question (BM25), best first; none if no word matches.

    contexto: the previous question of a follow-up ("¿y quién lo cierra?"). Its words count
    for less, and a term it names is not ranked first: the new question decides the topic.
    """
    fragmentos = [f for fuente in lista_fuentes for f in fragmentar(fuente)]
    consulta = set(palabras(pregunta))
    # "… en Cordada" names the framework, not the topic: its own entry does not go first.
    nombrables = consulta - MARCO or consulta
    sinonimos = {s for w in consulta for s in SINONIMOS.get(w, ())} - consulta
    pesos = (
        {w: PESO_CONTEXTO for w in palabras(contexto)}
        | {w: PESO_SINONIMO for w in sinonimos}
        | {w: 1.0 for w in consulta}
    )
    if not fragmentos or not consulta:
        return []
    docs = [Counter(palabras(f"{f.titulo} {f.texto}")) for f in fragmentos]
    n = len(docs)
    largo_medio = sum(sum(d.values()) for d in docs) / n or 1
    df = Counter(w for d in docs for w in pesos if w in d)
    k1, b = 1.5, 0.75
    variantes = [nombres_del_termino(f.titulo) for f in fragmentos]
    puntajes = []
    for i, d in enumerate(docs):
        largo = sum(d.values())
        score = 0.0
        for w, peso in pesos.items():
            tf = d.get(w, 0)
            if tf:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                bm25 = idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * largo / largo_medio))
                score += peso * bm25
        # A defined term named in full in the question ("¿qué es un impacto?") goes first,
        # the more specific the term the higher.
        nombrados = [t for t in variantes[i] if t <= nombrables]
        if nombrados:
            score += BONO_TERMINO + max(len(t) for t in nombrados)
        if score > 0:
            puntajes.append((score, i))
    puntajes.sort(key=lambda s: (-s[0], s[1]))
    # On a CPU, reading the passages takes most of the answer time (about 40 tokens a
    # second), and a weak passage invites the model to stray: keep only the close ones.
    minimo = puntajes[0][0] * PUNTAJE_RELATIVO if puntajes else 0
    elegidos, por_fuente = [], Counter()
    for score, i in puntajes:
        f = fragmentos[i]
        if score < minimo or por_fuente[f.titulo] >= MAX_POR_FUENTE:
            continue
        por_fuente[f.titulo] += 1
        elegidos.append(f)
        if len(elegidos) == k:
            break
    # A follow-up ("¿y quién lo clasifica?") keeps the passage the previous question
    # was about, even when the new words alone rank it low.
    if contexto:
        previo = [f for f in buscar(contexto, lista_fuentes, k=1) if f not in elegidos]
        elegidos = elegidos[: k - len(previo)] + previo
    return unir_por_fuente(elegidos)
