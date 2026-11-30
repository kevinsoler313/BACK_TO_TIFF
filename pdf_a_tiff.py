#!/usr/bin/env python3
# =============================================================================
# PROYECTO: Digitalización Libros Patrimoniales - Colombia
# SCRIPT:   pdf_a_tiff.py  ─  PDF → carpeta de TIFF, lo más cerca posible al escaneo
# DESC:     Por cada PDF (un libro) crea <salida>/<libro>/<libro>_0001.tif, …
#
#           Cómo se consigue la mayor calidad:
#             · No se "imprime" la página: se saca la imagen escaneada tal como
#               está guardada dentro del PDF (Flate, JPEG, CCITT…) y se decodifica
#               una sola vez. Así no hay ni re-muestreo ni una segunda compresión.
#               Las páginas que el programa de OCR guardó sin pérdida (gris, texto)
#               salen idénticas píxel a píxel al TIFF original.
#             · El TIFF se guarda sin pérdida (LZW por defecto; G4 si es de 1 bit)
#               con el mismo modo de color y el DPI objetivo (300).
#             · La marca de agua y el texto OCR son capas aparte: no salen.
#             · Si la imagen del PDF es más pequeña que la página a 300 DPI (el
#               programa de OCR reduce las imágenes de más de 300 MB), se agranda
#               al tamaño original con Lanczos. Se avisa: el detalle perdido no vuelve.
#             · Una página sin imagen escaneada se renderiza a 300 DPI (pdftoppm)
#               y se avisa.
#
#           Seguro ante cortes: cada TIFF se escribe a un .tmp y se renombra; el
#           libro se arma en <libro>.en_proceso y solo al terminar y verificarse
#           pasa a <libro>. Si se corta, la siguiente vez sigue donde iba.
#
# SALIDA:   Líneas para la interfaz (además del texto normal):
#             LIBRO|libro|paginas
#             PROGRESO|libro|hechas|total
#             AVISO|libro|pagina|motivo
#             OK|libro|paginas|agrandadas|renderizadas|segundos
#             OMITIDO|libro|motivo
#             ERROR|libro|motivo
# USO:      python3 pdf_a_tiff.py --entrada <carpeta o PDF> --salida <carpeta>
#                  [--libro NOMBRE ...] [--procesos N] [--compresion lzw|ninguna|deflate]
#                  [--dpi 300] [--rehacer]
# =============================================================================

import argparse
import csv
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import pikepdf
from PIL import Image
from pikepdf import PdfImage

Image.MAX_IMAGE_PIXELS = None

COMPRESIONES = {"lzw": "tiff_lzw", "deflate": "tiff_adobe_deflate", "ninguna": None}
TOLERANCIA = 0.01          # hasta 1 % de diferencia con el tamaño esperado: no se re-muestrea
REGISTRO = "registro_pdf_a_tiff.csv"
SUFIJO_PARCIAL = ".en_proceso"


def emitir(*campos):
    print("|".join(str(c).replace("|", "/").replace("\n", " ") for c in campos), flush=True)


def digitos(total):
    return max(4, len(str(total)))


def nombre_tiff(libro, indice, total):
    return f"{libro}_{indice + 1:0{digitos(total)}d}.tif"


# ── Extracción de una página (corre en los procesos de trabajo) ──────────────

_PDF_ABIERTO = {}


def _abrir(ruta):
    pdf = _PDF_ABIERTO.get(ruta)
    if pdf is None:
        for viejo in _PDF_ABIERTO.values():
            viejo.close()
        _PDF_ABIERTO.clear()
        pdf = _PDF_ABIERTO[ruta] = pikepdf.open(ruta)
    return pdf


def _imagenes(recursos, vistos, profundidad=0):
    """Imágenes de la página, también las que están dentro de formularios (Form XObject)."""
    if profundidad > 4 or recursos is None or "/XObject" not in recursos:
        return
    for _, obj in recursos.XObject.items():
        clave = obj.objgen
        if clave in vistos and clave != (0, 0):
            continue
        vistos.add(clave)
        tipo = obj.get("/Subtype")
        if tipo == "/Image":
            yield obj
        elif tipo == "/Form":
            yield from _imagenes(obj.get("/Resources"), vistos, profundidad + 1)


def _tamano_pagina(pagina):
    caja = pagina.obj.get("/CropBox") or pagina.obj.get("/MediaBox") or pagina.mediabox
    x0, y0, x1, y1 = (float(v) for v in caja)
    unidad = float(pagina.obj.get("/UserUnit", 1))
    return abs(x1 - x0) * unidad, abs(y1 - y0) * unidad


def _renderizar(ruta_pdf, indice, dpi):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "p"
        subprocess.run(["pdftoppm", "-f", str(indice + 1), "-l", str(indice + 1), "-r", str(dpi),
                        "-png", "-singlefile", ruta_pdf, str(base)], check=True, capture_output=True)
        return Image.open(f"{base}.png").copy()


def convertir_pagina(ruta_pdf, indice, destino, dpi, compresion):
    """Escribe una página como TIFF. Devuelve (indice, 'normal'|'agrandada'|'renderizada', detalle)."""
    pdf = _abrir(ruta_pdf)
    pagina = pdf.pages[indice]
    ancho_pt, alto_pt = _tamano_pagina(pagina)
    esperado = (round(ancho_pt * dpi / 72), round(alto_pt * dpi / 72))

    candidatas = list(_imagenes(pagina.obj.get("/Resources"), set()))
    candidatas.sort(key=lambda o: int(o.get("/Width", 0)) * int(o.get("/Height", 0)), reverse=True)
    tipo, detalle, img = "normal", "", None
    if candidatas:
        mayor = candidatas[0]
        w, h = int(mayor.Width), int(mayor.Height)
        # La imagen escaneada cubre la página: proporción igual y al menos la mitad de lado.
        # (Descarta el logo de la marca de agua cuando no hay escaneo.)
        if abs(w / h - esperado[0] / esperado[1]) < 0.02 and w >= esperado[0] * 0.5:
            pimg = PdfImage(mayor)
            img = pimg.as_pil_image()
            icc = None
            try:
                icc = pimg.icc
            except Exception:
                pass
            if icc is not None:
                img.info["icc_profile"] = icc.tobytes()
    if img is None:
        img = _renderizar(ruta_pdf, indice, dpi)
        tipo, detalle = "renderizada", "sin imagen escaneada; se renderizó a {} DPI".format(dpi)
    elif abs(img.width - esperado[0]) > esperado[0] * TOLERANCIA:
        original = img.size
        if img.mode in ("1", "P"):
            img = img.convert("L" if img.mode == "1" else "RGB")
        icc = img.info.get("icc_profile")
        img = img.resize(esperado, Image.LANCZOS)
        if icc:
            img.info["icc_profile"] = icc
        tipo, detalle = "agrandada", f"{original[0]}x{original[1]} → {esperado[0]}x{esperado[1]}"

    if img.mode not in ("1", "L", "RGB", "P", "CMYK", "LA", "RGBA", "I;16"):
        img = img.convert("RGB")
    opciones = {"dpi": (dpi, dpi)}
    if img.mode == "1":
        opciones["compression"] = "group4"
    elif COMPRESIONES[compresion]:
        opciones["compression"] = COMPRESIONES[compresion]
    if img.info.get("icc_profile"):
        opciones["icc_profile"] = img.info["icc_profile"]

    tmp = destino.with_name(destino.name + ".tmp")
    img.save(tmp, format="TIFF", **opciones)
    img.close()
    with Image.open(tmp) as prueba:
        prueba.load()
    os.replace(tmp, destino)
    return indice, tipo, detalle


def _inicio_proceso():
    signal.signal(signal.SIGINT, signal.SIG_IGN)


# ── Libro completo ───────────────────────────────────────────────────────────

def _registrar(salida, libro, pdf, paginas, agrandadas, renderizadas, segundos, estado):
    archivo = salida / REGISTRO
    nuevo = not archivo.exists()
    with open(archivo, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if nuevo:
            w.writerow(["fecha", "libro", "pdf", "paginas", "agrandadas", "renderizadas", "segundos", "estado"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), libro, pdf, paginas,
                    agrandadas, renderizadas, f"{segundos:.0f}", estado])


def convertir_libro(ruta_pdf, salida, pool, dpi, compresion, rehacer):
    libro = ruta_pdf.stem
    final = salida / libro
    parcial = salida / (libro + SUFIJO_PARCIAL)
    inicio = time.time()

    try:
        with pikepdf.open(ruta_pdf) as pdf:
            total = len(pdf.pages)
    except Exception as e:
        emitir("ERROR", libro, f"no se pudo abrir el PDF: {e}")
        _registrar(salida, libro, ruta_pdf, 0, 0, 0, 0, f"ERROR: {e}")
        return False
    emitir("LIBRO", libro, total)

    if final.exists():
        if not rehacer:
            emitir("OMITIDO", libro, f"ya existe la carpeta {final.name}")
            return True
        if parcial.exists():
            shutil.rmtree(parcial)
        final.rename(parcial)
        for f in parcial.glob("*.tif"):
            f.unlink()
    parcial.mkdir(parents=True, exist_ok=True)
    for f in parcial.glob("*.tmp"):
        f.unlink()

    nombres = [nombre_tiff(libro, i, total) for i in range(total)]
    pendientes = [i for i in range(total) if not (parcial / nombres[i]).exists()]
    hechas = total - len(pendientes)
    if hechas:
        print(f"[{libro}] Se retoma: {hechas} de {total} páginas ya estaban.", flush=True)
    emitir("PROGRESO", libro, hechas, total)

    agrandadas = renderizadas = 0
    futuros = {pool.submit(convertir_pagina, str(ruta_pdf), i, parcial / nombres[i], dpi, compresion): i
               for i in pendientes}
    error = None
    try:
        for fut in as_completed(futuros):
            i = futuros[fut]
            try:
                _, tipo, detalle = fut.result()
            except Exception as e:
                error = f"página {i + 1}: {e}"
                for otro in futuros:
                    otro.cancel()
                break
            if tipo == "agrandada":
                agrandadas += 1
                emitir("AVISO", libro, i + 1, f"imagen reducida en el PDF, agrandada {detalle}")
            elif tipo == "renderizada":
                renderizadas += 1
                emitir("AVISO", libro, i + 1, detalle)
            hechas += 1
            emitir("PROGRESO", libro, hechas, total)
    except KeyboardInterrupt:
        for otro in futuros:
            otro.cancel()
        raise

    segundos = time.time() - inicio
    if error is None:
        faltan = [n for n in nombres if not (parcial / n).exists()]
        sobran = sorted({f.name for f in parcial.glob("*.tif")} - set(nombres))
        if faltan:
            error = f"faltan {len(faltan)} TIFF (p. ej. {faltan[0]})"
        elif sobran:
            error = f"hay TIFF que no son de este PDF: {sobran[0]}"
    if error:
        emitir("ERROR", libro, error)
        _registrar(salida, libro, ruta_pdf, total, agrandadas, renderizadas, segundos, f"ERROR: {error}")
        return False

    parcial.rename(final)
    emitir("OK", libro, total, agrandadas, renderizadas, f"{segundos:.0f}")
    _registrar(salida, libro, ruta_pdf, total, agrandadas, renderizadas, segundos, "OK")
    return True


def listar_pdfs(entrada):
    entrada = Path(entrada)
    if entrada.is_file():
        return [entrada]
    return sorted((p for p in entrada.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"),
                  key=lambda p: p.name.lower())


def procesos_sugeridos():
    cpus = os.cpu_count() or 2
    try:
        ram_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (ValueError, OSError, AttributeError):
        ram_gb = 8
    # Una página grande decodificada y agrandada puede ocupar ~1.5 GB
    return max(1, min(cpus - 1, int(ram_gb // 1.5)))


def main():
    p = argparse.ArgumentParser(description="PDF → carpeta de TIFF con la mayor calidad posible")
    p.add_argument("--entrada", required=True, help="Carpeta con los PDF, o un PDF")
    p.add_argument("--salida", required=True, help="Carpeta donde se crea una carpeta de TIFF por libro")
    p.add_argument("--libro", action="append", default=[], help="Solo este libro (nombre del PDF sin .pdf); se repite")
    p.add_argument("--procesos", type=int, default=procesos_sugeridos())
    p.add_argument("--compresion", choices=sorted(COMPRESIONES), default="lzw")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--rehacer", action="store_true", help="Vuelve a convertir libros que ya tienen carpeta")
    a = p.parse_args()

    def _terminar(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _terminar)

    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    if not shutil.which("pdftoppm"):
        print("Aviso: falta pdftoppm (poppler-utils); las páginas sin imagen escaneada fallarán.", flush=True)
    pdfs = listar_pdfs(a.entrada)
    if a.libro:
        pedidos = set(a.libro)
        pdfs = [x for x in pdfs if x.stem in pedidos]
        for falta in sorted(pedidos - {x.stem for x in pdfs}):
            emitir("ERROR", falta, "no hay PDF con ese nombre en la entrada")
    if not pdfs:
        print("No hay PDF para convertir.", flush=True)
        return 1

    print(f"{len(pdfs)} libro(s) · {a.procesos} proceso(s) · {a.dpi} DPI · compresión {a.compresion}", flush=True)
    fallos = 0
    with ProcessPoolExecutor(max_workers=a.procesos, initializer=_inicio_proceso) as pool:
        try:
            for n, ruta in enumerate(pdfs, 1):
                print(f"[{ruta.stem}] Libro {n} de {len(pdfs)}", flush=True)
                if not convertir_libro(ruta, salida, pool, a.dpi, a.compresion, a.rehacer):
                    fallos += 1
        except KeyboardInterrupt:
            print("Detenido. Lo convertido queda en <libro>.en_proceso y se retoma la próxima vez.", flush=True)
            pool.shutdown(wait=True, cancel_futures=True)
            return 130
    print(f"Terminado: {len(pdfs) - fallos} bien, {fallos} con error.", flush=True)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
