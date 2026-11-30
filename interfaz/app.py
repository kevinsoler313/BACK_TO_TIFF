#!/usr/bin/env python3
# =============================================================================
# PROYECTO: Digitalización Libros Patrimoniales - Colombia
# SCRIPT:   interfaz/app.py  ─  Interfaz de escritorio "PDF a TIFF"
# DESC:     Elige la carpeta de PDF y la de TIFF, marca los libros y corre
#           pdf_a_tiff.py mostrando el avance. Los ajustes se guardan solos.
# USO:      tiff_env/bin/python interfaz/app.py
# =============================================================================

import os
import signal
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QProcess, QSettings, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
                               QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QSlider, QSpinBox, QTabBar,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import actualizacion as ACT  # noqa: E402
import pdf_a_tiff as PT      # noqa: E402

VERSION = ACT.version_local()
TITULO = f"PDF a TIFF {VERSION}"
ICONO = RAIZ / "interfaz" / "icono.png"
LOGO = RAIZ / "interfaz" / "logo_technomart.jpg"

ESTILO = """
QWidget { font-size: 13px; }
QLabel#titulo { font-size: 20px; font-weight: 600; }
QLabel#seccion { font-size: 12px; font-weight: 700; color: #555; letter-spacing: 1px; margin-top: 8px; }
QLabel#sub { color: #666; }
QLabel#aviso { color: #a15c00; }
QLabel#ok { color: #1d7a35; }
QPushButton { padding: 5px 12px; }
QPushButton#primario { background: #1f5fa8; color: white; border-radius: 4px; padding: 7px 18px; font-weight: 600; }
QPushButton#primario:disabled { background: #9db3cc; }
QPushButton#peligro { background: #b3261e; color: white; border-radius: 4px; padding: 7px 18px; font-weight: 600; }
QPushButton#peligro:disabled { background: #d9a5a1; }
QPlainTextEdit { font-family: monospace; font-size: 12px; }
"""


class SinRueda(QObject):
    """La rueda del ratón nunca cambia una selección: sobre listas y números solo desplaza."""

    TIPOS = (QComboBox, QAbstractSpinBox, QSlider, QTabBar)

    def eventFilter(self, obj, evento):
        if evento.type() == QEvent.Wheel and isinstance(obj, self.TIPOS):
            w = obj.parentWidget()
            while w is not None and not isinstance(w, QAbstractScrollArea):
                w = w.parentWidget()
            if w is not None:
                QApplication.sendEvent(w.viewport(), evento)
            return True
        return False


def tamano(bytes_):
    for unidad in ("B", "KB", "MB", "GB"):
        if bytes_ < 1024 or unidad == "GB":
            return f"{bytes_:.0f} {unidad}" if unidad in ("B", "KB") else f"{bytes_:.1f} {unidad}"
        bytes_ /= 1024


class Ventana(QWidget):
    actualizacion_lista = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle(TITULO)
        self.resize(980, 760)
        self.ajustes = QSettings("TechnoMart", "PDF_A_TIFF" + os.environ.get("PDF_A_TIFF_PERFIL", ""))
        self.proceso = None
        self.libros_corrida = []
        self.libro_actual = ""
        self.resumen = {"ok": 0, "error": 0, "omitido": 0, "avisos": 0}
        self.version_nueva = None
        self._armar()
        self.actualizacion_lista.connect(self._actualizacion_lista)
        self.actualizar_lista()

    # ── Armado ──────────────────────────────────────────────────────────────
    def _armar(self):
        raiz = QVBoxLayout(self)
        cab = QHBoxLayout()
        if LOGO.exists():
            logo = QLabel()
            logo.setPixmap(QPixmap(str(LOGO)).scaledToHeight(40, Qt.SmoothTransformation))
            cab.addWidget(logo)
        textos = QVBoxLayout()
        textos.addWidget(QLabel("PDF a TIFF", objectName="titulo"))
        textos.addWidget(QLabel("Recupera la carpeta de TIFF de cada libro con la mayor calidad posible "
                                "(sin marca de agua ni capa de OCR)", objectName="sub"))
        cab.addLayout(textos)
        cab.addStretch()
        raiz.addLayout(cab)

        raiz.addWidget(QLabel("CARPETAS", objectName="seccion"))
        self.campo_pdf = self._fila_carpeta(raiz, "PDF (entrada)", "pdf")
        self.campo_tiff = self._fila_carpeta(raiz, "TIFF (salida)", "tiff")

        raiz.addWidget(QLabel("LIBROS", objectName="seccion"))
        fila = QHBoxLayout()
        self.buscar = QLineEdit(placeholderText="Buscar libro…")
        self.buscar.textChanged.connect(self._filtrar)
        fila.addWidget(self.buscar, 1)
        for texto, accion in (("Todos", lambda: self._marcar(True)), ("Ninguno", lambda: self._marcar(False)),
                              ("Solo pendientes", self._marcar_pendientes), ("Actualizar", self.actualizar_lista)):
            b = QPushButton(texto)
            b.clicked.connect(accion)
            fila.addWidget(b)
        raiz.addLayout(fila)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["", "Libro", "Tamaño del PDF", "Estado"])
        self.tabla.verticalHeader().hide()
        self.tabla.setSelectionMode(QTableWidget.NoSelection)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        h = self.tabla.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tabla.itemChanged.connect(lambda *_: self._contar())
        raiz.addWidget(self.tabla, 1)
        self.cuenta = QLabel(objectName="sub")
        raiz.addWidget(self.cuenta)

        raiz.addWidget(QLabel("OPCIONES", objectName="seccion"))
        op = QHBoxLayout()
        op.addWidget(QLabel("Procesos a la vez"))
        self.procesos = QSpinBox(minimum=1, maximum=max(1, os.cpu_count() or 1))
        self.procesos.setValue(int(self.ajustes.value("procesos", PT.procesos_sugeridos())))
        self.procesos.valueChanged.connect(lambda v: self.ajustes.setValue("procesos", v))
        op.addWidget(self.procesos)
        op.addSpacing(20)
        self.rehacer = QCheckBox("Rehacer los ya convertidos")
        op.addWidget(self.rehacer)
        op.addStretch()
        raiz.addLayout(op)

        raiz.addWidget(QLabel("PROPIEDADES DEL TIFF", objectName="seccion"))
        raiz.addWidget(QLabel("Sin compresión, 64 filas por tira. El modelo del escáner se toma del PDF "
                              "(Creador); el de aquí solo se usa si el PDF no lo dice.", objectName="sub"))
        rejilla = QGridLayout()
        self.propiedades = {}
        for n, (clave, etiqueta) in enumerate((("marca", "Marca"), ("modelo", "Modelo (si el PDF no lo dice)"),
                                               ("software", "Software"), ("equipo", "Equipo"))):
            campo = QLineEdit(self.ajustes.value(f"prop_{clave}", PT.PREDETERMINADAS[clave]))
            campo.editingFinished.connect(lambda c=clave, w=campo: self.ajustes.setValue(f"prop_{c}", w.text().strip()))
            rejilla.addWidget(QLabel(etiqueta), n // 2, (n % 2) * 2)
            rejilla.addWidget(campo, n // 2, (n % 2) * 2 + 1)
            self.propiedades[clave] = campo
        rejilla.setColumnStretch(1, 1)
        rejilla.setColumnStretch(3, 1)
        raiz.addLayout(rejilla)
        b = QPushButton("Restablecer predeterminadas")
        b.clicked.connect(self._propiedades_predeterminadas)
        fila_b = QHBoxLayout()
        fila_b.addWidget(b)
        fila_b.addStretch()
        raiz.addLayout(fila_b)

        acciones = QHBoxLayout()
        self.btn_iniciar = QPushButton("Convertir", objectName="primario")
        self.btn_iniciar.clicked.connect(self.iniciar)
        self.btn_detener = QPushButton("Detener", objectName="peligro", enabled=False)
        self.btn_detener.clicked.connect(self.detener)
        acciones.addWidget(self.btn_iniciar)
        acciones.addWidget(self.btn_detener)
        self.estado = QLabel(objectName="sub")
        acciones.addWidget(self.estado, 1)
        raiz.addLayout(acciones)
        self.barra = QProgressBar()
        self.barra.setFormat("%v de %m páginas")
        self.barra.setValue(0)
        raiz.addWidget(self.barra)
        self.registro = QPlainTextEdit(readOnly=True)
        self.registro.setMaximumBlockCount(5000)
        self.registro.setMinimumHeight(140)
        raiz.addWidget(self.registro)

        pie = QHBoxLayout()
        pie.addWidget(QLabel(f"Versión {VERSION}", objectName="sub"))
        self.btn_buscar_act = QPushButton("Buscar actualización")
        self.btn_buscar_act.clicked.connect(self._buscar_actualizacion)
        pie.addWidget(self.btn_buscar_act)
        self.btn_instalar_act = QPushButton("Actualizar", objectName="primario")
        self.btn_instalar_act.clicked.connect(self._instalar_actualizacion)
        self.btn_instalar_act.hide()
        pie.addWidget(self.btn_instalar_act)
        self.estado_act = QLabel(objectName="sub")
        pie.addWidget(self.estado_act, 1)
        raiz.addLayout(pie)
        self.setStyleSheet(ESTILO)

    def _fila_carpeta(self, raiz, etiqueta, clave):
        fila = QHBoxLayout()
        lbl = QLabel(etiqueta)
        lbl.setMinimumWidth(110)
        fila.addWidget(lbl)
        campo = QLineEdit(self.ajustes.value(clave, ""))
        campo.setPlaceholderText("Elige una carpeta…")
        campo.editingFinished.connect(lambda: self._guardar_carpeta(clave, campo.text().strip()))
        fila.addWidget(campo, 1)
        b = QPushButton("Elegir…")
        b.clicked.connect(lambda: self._elegir(clave, campo))
        fila.addWidget(b)
        abrir = QPushButton("Abrir")
        abrir.clicked.connect(lambda: self._abrir(campo.text().strip()))
        fila.addWidget(abrir)
        raiz.addLayout(fila)
        return campo

    def _propiedades_predeterminadas(self):
        for clave, campo in self.propiedades.items():
            campo.setText(PT.PREDETERMINADAS[clave])
            self.ajustes.setValue(f"prop_{clave}", PT.PREDETERMINADAS[clave])

    # ── Carpetas y lista ────────────────────────────────────────────────────
    def _elegir(self, clave, campo):
        ruta = QFileDialog.getExistingDirectory(self, "Elegir carpeta", campo.text() or str(Path.home()))
        if ruta:
            campo.setText(ruta)
            self._guardar_carpeta(clave, ruta)

    def _guardar_carpeta(self, clave, ruta):
        self.ajustes.setValue(clave, ruta)
        self.actualizar_lista()

    def _abrir(self, ruta):
        if ruta and Path(ruta).is_dir():
            QProcess.startDetached("xdg-open", [ruta])

    def _estado_libro(self, libro):
        salida = Path(self.campo_tiff.text().strip())
        if not self.campo_tiff.text().strip():
            return "Pendiente", True
        if (salida / libro).is_dir():
            n = sum(1 for _ in (salida / libro).glob("*.tif"))
            return f"Convertido ({n} TIFF)", False
        parcial = salida / (libro + PT.SUFIJO_PARCIAL)
        if parcial.is_dir():
            n = sum(1 for _ in parcial.glob("*.tif"))
            return f"A medias ({n} TIFF), se retoma", True
        return "Pendiente", True

    def actualizar_lista(self):
        if self.proceso:
            return
        marcados = {self.tabla.item(r, 1).text() for r in range(self.tabla.rowCount())
                    if self.tabla.item(r, 0).checkState() == Qt.Checked}
        habia = self.tabla.rowCount() > 0
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(0)
        entrada = Path(self.campo_pdf.text().strip())
        pdfs = []
        if self.campo_pdf.text().strip() and entrada.is_dir():
            try:
                pdfs = PT.listar_pdfs(entrada)
            except OSError as e:
                self.cuenta.setText(f"No se pudo leer la carpeta de PDF: {e}")
        for pdf in pdfs:
            r = self.tabla.rowCount()
            self.tabla.insertRow(r)
            estado, pendiente = self._estado_libro(pdf.stem)
            caja = QTableWidgetItem()
            caja.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            marcar = (pdf.stem in marcados) if habia else pendiente
            caja.setCheckState(Qt.Checked if marcar else Qt.Unchecked)
            self.tabla.setItem(r, 0, caja)
            self.tabla.setItem(r, 1, QTableWidgetItem(pdf.stem))
            try:
                peso = tamano(pdf.stat().st_size)
            except OSError:
                peso = "?"
            t = QTableWidgetItem(peso)
            t.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla.setItem(r, 2, t)
            self.tabla.setItem(r, 3, QTableWidgetItem(estado))
        self.tabla.blockSignals(False)
        self._filtrar()
        self._contar()

    def _filtrar(self):
        texto = self.buscar.text().strip().lower()
        for r in range(self.tabla.rowCount()):
            self.tabla.setRowHidden(r, texto not in self.tabla.item(r, 1).text().lower())

    def _marcar(self, valor):
        self.tabla.blockSignals(True)
        for r in range(self.tabla.rowCount()):
            if not self.tabla.isRowHidden(r):
                self.tabla.item(r, 0).setCheckState(Qt.Checked if valor else Qt.Unchecked)
        self.tabla.blockSignals(False)
        self._contar()

    def _marcar_pendientes(self):
        self.tabla.blockSignals(True)
        for r in range(self.tabla.rowCount()):
            pendiente = not self.tabla.item(r, 3).text().startswith("Convertido")
            self.tabla.item(r, 0).setCheckState(Qt.Checked if pendiente else Qt.Unchecked)
        self.tabla.blockSignals(False)
        self._contar()

    def _seleccion(self):
        return [self.tabla.item(r, 1).text() for r in range(self.tabla.rowCount())
                if self.tabla.item(r, 0).checkState() == Qt.Checked]

    def _contar(self):
        total = self.tabla.rowCount()
        if not self.campo_pdf.text().strip():
            self.cuenta.setText("Elige la carpeta de PDF.")
        elif total == 0:
            self.cuenta.setText("No hay PDF en la carpeta de entrada.")
        else:
            self.cuenta.setText(f"{len(self._seleccion())} de {total} libros marcados")

    # ── Conversión ──────────────────────────────────────────────────────────
    def log(self, texto):
        self.registro.appendPlainText(f"{datetime.now():%H:%M:%S}  {texto}")

    def iniciar(self):
        entrada, salida = self.campo_pdf.text().strip(), self.campo_tiff.text().strip()
        if not entrada or not Path(entrada).is_dir():
            QMessageBox.warning(self, TITULO, "Elige una carpeta de PDF que exista.")
            return
        if not salida:
            QMessageBox.warning(self, TITULO, "Elige la carpeta donde se guardan los TIFF.")
            return
        if Path(salida).resolve() == Path(entrada).resolve():
            QMessageBox.warning(self, TITULO, "La carpeta de TIFF debe ser distinta a la de PDF.")
            return
        libros = self._seleccion()
        if not libros:
            QMessageBox.information(self, TITULO, "Marca al menos un libro.")
            return
        if self.rehacer.isChecked():
            hechos = [r for r in range(self.tabla.rowCount()) if self.tabla.item(r, 1).text() in libros
                      and self.tabla.item(r, 3).text().startswith("Convertido")]
            if hechos and QMessageBox.question(
                    self, TITULO, f"{len(hechos)} libro(s) marcados ya están convertidos. Sus TIFF se "
                    "borrarán y se volverán a crear. ¿Seguir?") != QMessageBox.Yes:
                return
        args = [str(RAIZ / "pdf_a_tiff.py"), "--entrada", entrada, "--salida", salida,
                "--procesos", str(self.procesos.value()), "--compresion", "ninguna"]
        for clave, campo in self.propiedades.items():
            args += [f"--{clave}", campo.text().strip()]
        for libro in libros:
            args += ["--libro", libro]
        if self.rehacer.isChecked():
            args.append("--rehacer")

        self.libros_corrida = libros
        self.resumen = {"ok": 0, "error": 0, "omitido": 0, "avisos": 0}
        self.registro.clear()
        self.log(f"Convirtiendo {len(libros)} libro(s)…")
        self.proceso = QProcess(self)
        self.proceso.setProcessChannelMode(QProcess.MergedChannels)
        self.proceso.readyReadStandardOutput.connect(self._leer)
        self.proceso.finished.connect(self._fin)
        self.proceso.start(sys.executable, ["-u", *args])
        self._bloquear(True)
        self.estado.setText("Iniciando…")

    def _bloquear(self, corriendo):
        self.btn_iniciar.setEnabled(not corriendo)
        self.btn_detener.setEnabled(corriendo)
        for w in (self.campo_pdf, self.campo_tiff, self.procesos, self.rehacer, self.tabla,
                  self.btn_instalar_act, *self.propiedades.values()):
            w.setEnabled(not corriendo)

    def _leer(self):
        while self.proceso and self.proceso.canReadLine():
            linea = bytes(self.proceso.readLine()).decode("utf-8", "replace").rstrip("\n")
            self._linea(linea)

    def _linea(self, linea):
        partes = linea.split("|")
        tipo = partes[0]
        if tipo == "LIBRO" and len(partes) >= 3:
            self.libro_actual = partes[1]
            n = self.libros_corrida.index(partes[1]) + 1 if partes[1] in self.libros_corrida else "?"
            self.estado.setText(f"Libro {n} de {len(self.libros_corrida)}: {partes[1]}")
            self.barra.setMaximum(int(partes[2]))
            self.barra.setValue(0)
            self.log(f"▶ {partes[1]} ({partes[2]} páginas)")
            self._poner_estado(partes[1], "Convirtiendo…")
        elif tipo == "PROGRESO" and len(partes) >= 4:
            self.barra.setMaximum(int(partes[3]))
            self.barra.setValue(int(partes[2]))
        elif tipo == "AVISO" and len(partes) >= 4:
            self.resumen["avisos"] += 1
            self.log(f"⚠ {partes[1]}, página {partes[2]}: {partes[3]}")
        elif tipo == "OK" and len(partes) >= 6:
            self.resumen["ok"] += 1
            extra = []
            if partes[3] != "0":
                extra.append(f"{partes[3]} agrandada(s)")
            if partes[4] != "0":
                extra.append(f"{partes[4]} renderizada(s)")
            self.log(f"✅ {partes[1]}: {partes[2]} TIFF en {partes[5]} s" + (f" · {', '.join(extra)}" if extra else ""))
            self._poner_estado(partes[1], f"Convertido ({partes[2]} TIFF)")
        elif tipo == "OMITIDO" and len(partes) >= 3:
            self.resumen["omitido"] += 1
            self.log(f"⏭ {partes[1]}: {partes[2]}")
        elif tipo == "ERROR" and len(partes) >= 3:
            self.resumen["error"] += 1
            self.log(f"❌ {partes[1]}: {partes[2]}")
            self._poner_estado(partes[1], "Error")
        elif linea.strip():
            self.log(linea)

    def _poner_estado(self, libro, texto):
        for r in range(self.tabla.rowCount()):
            if self.tabla.item(r, 1).text() == libro:
                self.tabla.item(r, 3).setText(texto)

    def detener(self):
        if not self.proceso:
            return
        self.btn_detener.setEnabled(False)
        self.estado.setText("Deteniendo: se terminan las páginas en curso…")
        os.kill(int(self.proceso.processId()), signal.SIGINT)

    def _fin(self, codigo, _estado):
        self._leer()
        self.proceso = None
        self._bloquear(False)
        r = self.resumen
        partes = [f"{r['ok']} convertido(s)"]
        if r["omitido"]:
            partes.append(f"{r['omitido']} ya estaban")
        if r["error"]:
            partes.append(f"{r['error']} con error")
        if r["avisos"]:
            partes.append(f"{r['avisos']} aviso(s)")
        if codigo == 130:
            self.estado.setText("Detenido. Lo convertido se retoma la próxima vez. " + " · ".join(partes))
        else:
            self.estado.setText("Terminado: " + " · ".join(partes))
        self.log(self.estado.text())
        self.tabla.setRowCount(0)   # se vuelven a marcar solo los pendientes
        self.actualizar_lista()

    def closeEvent(self, evento):
        if self.proceso:
            if QMessageBox.question(self, TITULO, "Hay una conversión en curso. ¿Detenerla y cerrar? "
                                    "Lo convertido se retoma la próxima vez.") != QMessageBox.Yes:
                evento.ignore()
                return
            os.kill(int(self.proceso.processId()), signal.SIGINT)
            self.proceso.waitForFinished(120000)
        evento.accept()

    # ── Actualización ───────────────────────────────────────────────────────
    def _en_segundo_plano(self, paso, funcion):
        def correr():
            try:
                resultado = funcion()
            except ACT.ErrorActualizacion as e:
                resultado = e
            except Exception as e:
                resultado = ACT.ErrorActualizacion(str(e))
            self.actualizacion_lista.emit(paso, resultado)
        threading.Thread(target=correr, daemon=True).start()

    def _buscar_actualizacion(self):
        self.btn_buscar_act.setEnabled(False)
        self.btn_instalar_act.hide()
        self.estado_act.setText("Buscando en GitHub…")
        self._en_segundo_plano("buscar", ACT.buscar)

    def _instalar_actualizacion(self):
        if self.proceso:
            self.estado_act.setText("Hay una conversión en curso. Espera a que termine para actualizar.")
            return
        if QMessageBox.question(self, TITULO, f"¿Instalar la versión {self.version_nueva}? "
                                "Después hay que volver a abrir el programa.") != QMessageBox.Yes:
            return
        self.btn_instalar_act.setEnabled(False)
        self.estado_act.setText(f"Instalando la versión {self.version_nueva}…")
        version = self.version_nueva
        self._en_segundo_plano("instalar", lambda: ACT.instalar(version, registro=lambda _: None))

    def _actualizacion_lista(self, paso, resultado):
        self.btn_buscar_act.setEnabled(True)
        self.btn_instalar_act.setEnabled(True)
        if isinstance(resultado, ACT.ErrorActualizacion):
            self.estado_act.setText(str(resultado))
            return
        if paso == "buscar":
            if resultado["hay_nueva"]:
                self.version_nueva = resultado["remota"]
                self.estado_act.setText(f"Hay una versión nueva: {resultado['remota']}")
                self.btn_instalar_act.show()
            else:
                self.estado_act.setText("Ya está en la última versión.")
        else:
            self.btn_instalar_act.hide()
            self.estado_act.setText(f"Actualizado a {ACT.version_local()}. Cierra y vuelve a abrir el programa.")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDF a TIFF")
    app.setDesktopFileName("pdf-a-tiff")
    app.setWindowIcon(QIcon(str(ICONO)))
    app.setStyle("Fusion")
    sin_rueda = SinRueda(app)
    app.installEventFilter(sin_rueda)
    ventana = Ventana()
    ventana.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
