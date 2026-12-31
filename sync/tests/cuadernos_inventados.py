"""Cuadernos de GoodNotes inventados: escribe el mismo formato que lee `goodnotes.py`."""

from __future__ import annotations

import io
import struct
import zipfile

from onenote_latex.goodnotes import U

NEGRO, BLANCO, AZUL = (0.0, 0.0, 0.0, 1.0), (0.99, 0.99, 0.99, 1.0), (0.0, 0.48, 1.0, 1.0)
AMARILLO = (0.98, 0.95, 0.2, 1.0)


def numero(n):
    salida = b""
    while n > 127:
        salida, n = salida + bytes([n & 127 | 128]), n >> 7
    return salida + bytes([n])


def m(campos):
    """Un mensaje. Los enteros, decimales, textos y mensajes van cada uno con su codificación."""
    salida = b""
    pares = campos.items() if isinstance(campos, dict) else campos
    for n, v in pares:
        if isinstance(v, int):
            salida += numero(n << 3) + numero(v)
        elif isinstance(v, float):
            # los momentos van con más decimales que las medidas
            salida += numero(n << 3 | 1) + struct.pack("<d", v) if n == 10 else _corto(n, v)
        else:
            v = v.encode() if isinstance(v, str) else v if isinstance(v, bytes) else m(v)
            salida += numero(n << 3 | 2) + numero(len(v)) + v
    return salida


def _corto(n, v):
    return numero(n << 3 | 5) + struct.pack("<f", v)


def registros(*mensajes):
    return b"".join(numero(len(x)) + x for x in mensajes)


def comprimir(b):
    """LZ4 sin repeticiones: solo copia, que también es válido."""
    n = len(b)
    largo = b"" if n < 15 else b"\xff" * ((n - 15) // 255) + bytes([(n - 15) % 255])
    bloque = bytes([min(n, 15) << 4]) + largo + b
    return b"bv41" + struct.pack("<II", n, len(bloque)) + bloque + b"bv4$"


def punto(x, y):
    return {1: float(x), 2: float(y)}


def color(c):
    return dict(enumerate(map(float, c), 1))


def _lista(formato, valores, de=1):
    return struct.pack(f"<I{len(valores)}{formato}", len(valores) // de, *valores)


def boligrafo(puntos, grosor=1.5):
    """Puntos en centésimas de milímetro, como en `notas_inventadas`."""
    p = [(x / U, y / U) for x, y in puntos]
    curvas = [v for a, b in zip(p, p[1:], strict=False) for v in ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, *b)]
    ordenes = [0] + [1] * (len(p) - 1)
    cuerpo = (
        struct.pack("<Hf", 2, grosor) + _lista("H", ordenes) + _lista("f", p[0], 2) + _lista("f", curvas, 4)
    )
    return plantilla("vuA(v)A(S(uu))A(S(uuuu))vA(f)", cuerpo + struct.pack("<HI", 1, 0))


def pluma(puntos, inclinada=False):
    """El grosor cambia en cada punto. Con inclinación, cada dato lleva además el ángulo."""
    p = [(x / U, y / U) for x, y in puntos]
    mas = 4 if inclinada else 0
    inicio = [*p[0], 2.0, *([1.1] if inclinada else [])]
    curvas = []
    for a, b in zip(p, p[1:], strict=False):
        curvas += [
            (a[0] + b[0]) / 2,
            (a[1] + b[1]) / 2,
            2.0,
            *b,
            2.0,
            *([1.1, 1.2, 0.3] if inclinada else []),
        ]
    ordenes = [0 + mas] + [1 + mas] * (len(p) - 1)
    vacias = b"".join(_lista(c, []) for c in "HHffffH")
    cuerpo = struct.pack("<H", 2) + _lista("H", ordenes) + _lista("f", inicio) + _lista("f", curvas) + vacias
    return plantilla("vA(v)A(u)A(u)A(v)A(v)A(u)A(u)A(u)A(u)A(v)", cuerpo)


def lapiz(puntos):
    p = [(x / U, y / U) for x, y in puntos]
    curvas = []
    for a, b in zip(p, p[1:], strict=False):
        curvas += [0.0, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.5, 1.0, 0.0, *b, 0.5, 1.0, 0.0]
    cuerpo = struct.pack("<Hf", 2, 2.0) + _lista("H", [0] + [1] * (len(p) - 1))
    cuerpo += _lista("f", [*p[0], 0.5, 1.0, 0.0], 5) + _lista("f", curvas, 11)
    vacias = _lista("f", []) + _lista("H", []) + b"".join(_lista("f", []) for _ in range(3))
    firma = "vuA(v)A(S(uuuuu))A(S(uuuuuuuuuuu))A(S(uu))A(v)A(S(uu))A(S(uuuu))A(u)"
    return plantilla(firma, cuerpo + vacias)


def plantilla(firma, cuerpo):
    datos = firma.encode() + b"\0" + cuerpo
    return comprimir(b"tpl\0" + struct.pack("<I", len(datos) + 8) + datos)


def trazo(forma, tinta=NEGRO, **campos):
    """`campos`: movido=(dx, dy), fluorescente=True, figura={…}."""
    d = {1: "t", 2: forma, 4: color(tinta)}
    if campos.get("fluorescente"):
        d[5] = 1
    d[6] = punto(*(v / U for v in campos["movido"])) if "movido" in campos else b""
    d[9] = campos.get("figura", b"")
    return {7: d}


def texto(x, y, *tramos, campo=32):
    """`tramos`: (texto, estilo, párrafo)."""
    rico = m([(1, {1: t, 2: estilo, 3: parrafo}) for t, estilo, parrafo in tramos])
    clase = 21 if campo == 32 else 20
    sitio = {1: punto(x / U, y / U)}
    return {clase: {1: "c", 20: sitio, 21: {2: punto(200, 50)}, campo: {1: {2: comprimir(rico)}}}}


def imagen(adjunto, x, y, ancho, alto, formato=0, giro=0.0):
    caja = {1: punto(x / U, y / U), 2: punto(ancho / U, alto / U)}
    return {1: {1: "i", 2: caja, 3: {3: giro}, 4: adjunto, 6: formato}}


def tinta(trazos, c=NEGRO):
    return [trazo(boligrafo(t), c) for t in trazos]


def pdf(*hojas, ancho=595, alto=842):
    """Un PDF con un texto en cada hoja. Una hoja puede ser (texto, giro)."""
    objetos = [b"<</Type/Catalog/Pages 2 0 R>>", b"", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    hijas = []
    for h in hojas:
        contenido, giro = h if isinstance(h, tuple) else (h, 0)
        lineas = (
            f"BT /F 24 Tf 60 {alto - 90} Td ({contenido}) Tj ET 40 40 {ancho - 80} {alto - 80} re S".encode()
        )
        objetos.append(b"<</Length %d>>stream\n%s\nendstream" % (len(lineas), lineas))
        hijas.append(len(objetos) + 1)
        objetos.append(
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {ancho} {alto}]/Rotate {giro}"
            f"/Resources<</Font<</F 3 0 R>>>>/Contents {len(objetos)} 0 R>>".encode()
        )
    objetos[1] = f"<</Type/Pages/Count {len(hijas)}/Kids[{' '.join(f'{k} 0 R' for k in hijas)}]>>".encode()
    salida, sitios = b"%PDF-1.7\n", []
    for k, o in enumerate(objetos, 1):
        sitios.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (k, o)
    tabla = b"".join(b"%010d 00000 n \n" % s for s in sitios)
    inicio, n = len(salida), len(objetos) + 1
    salida += b"xref\n0 %d\n0000000000 65535 f \n%strailer<</Size %d/Root 1 0 R>>\n" % (n, tabla, n)
    return salida + b"startxref\n%d\n%%%%EOF" % inicio


def pagina_id(n, nota=False):
    return f"AAAAAAAA-0000-4000-8000-{n * 16 + nota:012X}"


def cuaderno(paginas, id_="CUADERNO-1", titulo="Apuntes", cambio=1000.0, **opciones):
    """`paginas`: número → elementos, en el orden de lectura. Un elemento borrado va como (elemento,)."""
    adjuntos, oscuro = opciones.get("adjuntos", {}), opciones.get("oscuro", False)
    ancho, alto = opciones.get("medidas", (21000, 29700))
    papel = {1: id_, 4: "PAPEL", 5: opciones.get("hoja", 1), 8: punto(ancho / U, alto / U)}
    papel[18] = {5: 2 if oscuro else 1}
    eventos = [m({1: id_, 30: {1: id_, 2: {1: titulo}, 10: 1000.0 * cambio}}), m({1: "P", 2: papel})]
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for k, (n, elementos) in enumerate(paginas.items()):
            i = pagina_id(n)
            creada = opciones.get("creada", 0.0) * 1000 + k
            eventos.append(m({1: i, 54: {1: id_, 2: i, 3: {1: "P"}, 4: {1: chr(97 + k)}, 10: creada}}))
            partes = []
            # el archivo tampoco los guarda en el orden en que se escribieron
            for orden, e in sorted(enumerate(elementos, 1), key=lambda x: (x[0] % 3, x[0])):
                borrado = isinstance(e, tuple)
                partes += [m({1: "x", 3: int(borrado), 9: 300 + orden, 16: 24}), m(e[0] if borrado else e)]
            z.writestr(f"notes/{pagina_id(n, True)}", registros(*partes))
        # el orden del archivo no es el de lectura
        z.writestr("index.events.pb", registros(*eventos[:2], *reversed(eventos[2:])))
        for nombre, datos in adjuntos.items():
            z.writestr(f"attachments/{nombre}", datos)
    return salida.getvalue()
