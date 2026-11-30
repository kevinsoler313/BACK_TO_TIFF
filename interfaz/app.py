#!/usr/bin/env python3
# =============================================================================
# PROYECTO: Digitalización Libros Patrimoniales - Colombia
# SCRIPT:   interfaz/app.py  ─  INTERFAZ DE ESCRITORIO "PDF a TIFF" (PySide6)
# DESC:     Mismo diseño que la interfaz de PROCESAMIENTO_TM.
#             · Convertir: libros de la carpeta de PDF, avance y resultados
#             · Configuración: carpetas, propiedades del TIFF y versión
#           pdf_a_tiff.py es quien convierte; la interfaz lo ejecuta y lo
#           detiene con Ctrl+C (SIGINT), igual que en la terminal.
# =============================================================================

import os
import signal
import socket
import sys
import threading
from datetime import datetime
from pathlib import Path

import psutil
from PySide6.QtCore import QEvent, QObject, QProcess, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QSlider, QSpinBox, QStackedWidget, QTabBar, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

SCRIPT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPT_DIR))
import actualizacion as ACT  # noqa: E402
import pdf_a_tiff as PT      # noqa: E402

ICONO = Path(__file__).resolve().parent / "icono.png"
# Ajustes guardados (QSettings). PDF_A_TIFF_PERFIL permite probar sin tocar los del usuario.
PERFIL = "PDF_A_TIFF" + os.environ.get("PDF_A_TIFF_PERFIL", "")
VERSION = ACT.version_local()
TITULO = f"PDF a TIFF {VERSION}"

LOGO_TM = Path(__file__).resolve().parent / "logo_technomart.jpg"

# Sistema visual (DESIGN.md): planos azul-negro planos, separados por aros de 1 px,
# radios de 6 px en controles y 8 px en tarjetas, sin sombras ni degradados. La
# "señal" de acento es el rojo de TechnoMart (acciones principales y estado
# activo) y el azul de marca va en foco, avance y enlaces. El modo claro es el
# mismo sistema invertido sobre planos blancos.
TEMAS = {
    "oscuro": {
        "fondo": "#020618",        # Void Canvas: lienzo, barra superior, controles oscuros
        "card": "#080e21",         # Midnight Panel: tarjetas, barra lateral, tablas
        "panel": "#0f172b",        # Deep Slate: pestaña/ítem activo, paneles internos
        "barra": "#020618",
        "borde": "#1d293d",        # Steel Outline: aros de tarjetas y separadores
        "borde_fuerte": "#314158",  # Blue Steel: aros de controles
        "texto": "#e2e8f0",        # Pale Frost
        "titulo": "#ffffff",       # Signal White
        "texto_sub": "#90a1b9",    # Muted Fog
        "acento": "#4c9fe6", "acento_suave": "#0f2340",
        "rojo": "#e1283a", "rojo_hover": "#c81d2f", "rojo_off": "#4a1d26",
        "off": "#4a5a73", "log_fondo": "#020618", "log_texto": "#e2e8f0",
        "scroll": "#314158", "hover": "#0f172b",
        "nav_fondo": "#080e21", "nav_borde": "#1d293d", "nav_texto": "#90a1b9", "nav_hover": "#0f172b",
        "nav_activo": "#0f172b", "nav_texto_activo": "#ffffff", "nav_titulo": "#5d6d87", "nav_pie": "#5d6d87",
        "nav_icono": "#90a1b9", "nav_icono_activo": "#ffffff",
        "ok": ("#062b1f", "#4ade80"), "warn": ("#2e2108", "#fbbf24"), "error": ("#33101a", "#ff8a95"),
        "gris": ("#0f172b", "#90a1b9"), "info": ("#0d2238", "#7cc0f5"),
    },
    "claro": {
        "fondo": "#f8fafc", "card": "#ffffff", "panel": "#f1f5f9", "barra": "#ffffff",
        "borde": "#e2e8f0", "borde_fuerte": "#cbd5e1",
        "texto": "#1e293b", "titulo": "#0f172b", "texto_sub": "#64748b",
        "acento": "#0c5aa6", "acento_suave": "#e8f1fb",
        "rojo": "#c01120", "rojo_hover": "#a00e1b", "rojo_off": "#ecb8bd",
        "off": "#a3b1c2", "log_fondo": "#020618", "log_texto": "#e2e8f0",
        "scroll": "#cbd5e1", "hover": "#f1f5f9",
        "nav_fondo": "#ffffff", "nav_borde": "#e2e8f0", "nav_texto": "#475569", "nav_hover": "#f1f5f9",
        "nav_activo": "#f1f5f9", "nav_texto_activo": "#0f172b", "nav_titulo": "#94a3b8", "nav_pie": "#94a3b8",
        "nav_icono": "#64748b", "nav_icono_activo": "#c01120",
        "ok": ("#e7f6ec", "#15803d"), "warn": ("#fdf3dc", "#a16207"), "error": ("#fde8ea", "#b3121f"),
        "gris": ("#f1f5f9", "#475569"), "info": ("#e8f1fb", "#0c5aa6"),
    },
}

FUENTE_TEXTO = ["Public Sans", "Inter", "Segoe UI", "Noto Sans", "DejaVu Sans", "sans-serif"]
FUENTE_TITULOS = '"Public Sans", "Inter", "Segoe UI", "DejaVu Sans", sans-serif'
# Flechas de desplegables y campos numéricos (gris del sistema, sirven en ambos temas)
FLECHA_ABAJO = (Path(__file__).resolve().parent / "flecha_abajo.svg").as_posix()
FLECHA_ARRIBA = (Path(__file__).resolve().parent / "flecha_arriba.svg").as_posix()
CHECK = (Path(__file__).resolve().parent / "check.svg").as_posix()
FUENTE_MONO = '"SFMono-Regular", "Menlo", "Consolas", "DejaVu Sans Mono", "Liberation Mono", monospace'


def estilo(nombre_tema):
    """Hoja de estilos completa del tema. Los colores de estado van por propiedad
    'tipo' (pill, métricas), así un cambio de tema los repinta todos."""
    t = TEMAS[nombre_tema]
    pills = "".join(
        f'QLabel#pill[tipo="{k}"] {{ background: {t[k][0]}; color: {t[k][1]}; }}\n'
        for k in ("ok", "warn", "error", "gris", "info"))
    return f"""
QMainWindow, QScrollArea, #contenido {{ background: {t['fondo']}; }}
QWidget {{ color: {t['texto']}; font-size: 13px; }}
QToolTip {{ background: {t['card']}; color: {t['texto']}; border: 1px solid {t['borde_fuerte']};
            border-radius: 6px; padding: 6px 8px; }}

/* Barra lateral: plano contenido (como el árbol de archivos de un editor) */
QFrame#nav {{ background: {t['nav_fondo']}; border-right: 1px solid {t['nav_borde']}; }}
QFrame#logoChip {{ background: #ffffff; border-radius: 6px; }}
QLabel#navApp {{ color: {t['titulo']}; font-family: {FUENTE_TITULOS}; font-size: 15px; font-weight: 700;
                 letter-spacing: -0.3px; }}
QLabel#navAppSub {{ color: {t['nav_titulo']}; font-size: 12px; }}
QLabel#navTitulo {{ color: {t['nav_titulo']}; font-size: 10px; font-weight: 600; letter-spacing: 1.2px;
                    padding: 22px 22px 8px 22px; }}
QPushButton#navBoton {{ text-align: left; padding: 8px 10px; margin: 1px 12px; border: none;
    border-radius: 6px; background: transparent; color: {t['nav_texto']};
    font-weight: 500; font-size: 13px; }}
QPushButton#navBoton:hover {{ background: {t['nav_hover']}; color: {t['nav_texto_activo']}; border: none; }}
QPushButton#navBoton:checked {{ background: {t['nav_activo']}; color: {t['nav_texto_activo']}; font-weight: 600; }}
QFrame#navSeparador {{ background: {t['nav_borde']}; margin: 0 16px; }}
QLabel#navPie {{ color: {t['nav_pie']}; font-size: 11px; padding: 0 22px; }}

/* Barra superior de la sección: 64 px, línea de 1 px abajo */
QFrame#topbar {{ background: {t['barra']}; border-bottom: 1px solid {t['borde']}; }}
QLabel#pageTitulo {{ color: {t['titulo']}; font-family: {FUENTE_TITULOS}; font-size: 20px; font-weight: 700;
                     letter-spacing: -0.5px; }}
QLabel#pageSub {{ color: {t['texto_sub']}; font-size: 12px; }}

/* Pestañas tipo editor: la activa sobre Deep Slate, las demás transparentes */
QTabWidget#pestanas::pane {{ border: none; }}
QTabWidget#pestanas QTabBar {{ background: {t['barra']}; border-bottom: 1px solid {t['borde']}; }}
QTabWidget#pestanas QTabBar::tab {{ background: transparent; color: {t['texto_sub']}; border: none;
    border-radius: 6px; padding: 6px 12px; margin: 10px 2px 10px 2px; font-weight: 500; font-size: 13px; }}
QTabWidget#pestanas QTabBar::tab:first {{ margin-left: 24px; }}
QTabWidget#pestanas QTabBar::tab:hover {{ color: {t['texto']}; }}
QTabWidget#pestanas QTabBar::tab:selected {{ background: {t['panel']}; color: {t['titulo']};
    border: 1px solid {t['borde_fuerte']}; }}

/* Tarjetas: Midnight Panel con aro de 1 px, sin sombra */
QFrame#card {{ background: {t['card']}; border: 1px solid {t['borde']}; border-radius: 8px; }}
QFrame#lineaRoja {{ background: {t['rojo']}; border-radius: 1px; }}
QFrame#selector {{ background: {t['fondo']}; border: 1px solid {t['borde']}; border-radius: 8px; }}
QFrame#metrica {{ background: {t['fondo']}; border: 1px solid {t['borde']}; border-radius: 8px; }}
QLabel#antetitulo {{ color: {t['rojo']}; font-size: 10px; font-weight: 600; letter-spacing: 1.2px; }}
QLabel#titulo {{ color: {t['titulo']}; font-family: {FUENTE_TITULOS}; font-size: 18px; font-weight: 700;
                 letter-spacing: -0.4px; }}
QLabel#sub {{ color: {t['texto_sub']}; font-size: 12px; }}
QLabel#subtitulo {{ color: {t['titulo']}; font-weight: 600; font-size: 13px; }}
QLabel#aviso {{ color: {t['rojo']}; font-size: 12px; }}
QLabel#miniatura {{ background: #ffffff; border: 1px solid {t['borde']}; border-radius: 6px;
                    font-size: 11px; color: #64748b; }}
QLabel#pill {{ border-radius: 11px; padding: 3px 10px; font-size: 11px; font-weight: 600; }}
{pills}
QLabel#metricaValor {{ color: {t['titulo']}; font-family: {FUENTE_TITULOS}; font-size: 28px; font-weight: 700;
                       letter-spacing: -0.7px; }}
QLabel#metricaValor[tipo="error"] {{ color: {t['error'][1]}; }}
QLabel#metricaValor[tipo="warn"] {{ color: {t['warn'][1]}; }}

/* Botones: contorno oscuro por defecto; la señal roja solo en la acción principal */
QPushButton {{ padding: 6px 12px; border: 1px solid {t['borde_fuerte']}; border-radius: 6px;
               background: transparent; color: {t['texto']}; font-weight: 500; font-size: 13px; }}
QPushButton:hover {{ background: {t['hover']}; color: {t['titulo']}; border-color: {t['borde_fuerte']}; }}
QPushButton:pressed {{ background: {t['panel']}; }}
QPushButton:disabled {{ color: {t['off']}; border-color: {t['borde']}; background: transparent; }}
QPushButton#primario {{ background: {t['rojo']}; color: #ffffff; border: none; padding: 8px 16px;
                        font-size: 14px; font-weight: 600; }}
QPushButton#primario:hover {{ background: {t['rojo_hover']}; color: #ffffff; }}
QPushButton#primario:disabled {{ background: {t['rojo_off']}; color: {t['off']}; }}
QPushButton#tema {{ padding: 6px 10px; }}

/* Campos: plano oscuro con aro Blue Steel; foco en azul de marca */
QLineEdit, QSpinBox, QComboBox {{ background: {t['fondo']}; border: 1px solid {t['borde_fuerte']};
    border-radius: 6px; padding: 5px 8px; min-height: 20px; color: {t['texto']};
    selection-background-color: {t['acento']}; selection-color: #ffffff; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {t['acento']}; }}
QLineEdit[readOnly="true"] {{ background: {t['panel']}; border: 1px solid {t['borde']}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {t['off']}; background: {t['card']};
    border-color: {t['borde']}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 24px;
    border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url({FLECHA_ABAJO}); width: 10px; height: 10px; }}
QSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 20px; border: none;
    background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; margin-top: 3px; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; margin-bottom: 3px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {t['panel']}; border-radius: 4px; }}
QSpinBox::up-arrow {{ image: url({FLECHA_ARRIBA}); width: 9px; height: 9px; }}
QSpinBox::down-arrow {{ image: url({FLECHA_ABAJO}); width: 9px; height: 9px; }}
QComboBox {{ combobox-popup: 0; }}
QComboBox QAbstractItemView {{ background: {t['card']}; border: 1px solid {t['borde_fuerte']};
    selection-background-color: {t['panel']}; selection-color: {t['titulo']}; outline: none; }}

/* Casillas: aro Blue Steel; marcadas, en rojo de marca con ✓ blanca */
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTableWidget::indicator {{ width: 14px; height: 14px; border-radius: 4px;
    border: 1px solid {t['borde_fuerte']}; background: {t['fondo']}; }}
QCheckBox::indicator:hover, QTableWidget::indicator:hover {{ border-color: {t['acento']}; }}
QCheckBox::indicator:checked, QTableWidget::indicator:checked {{ background: {t['rojo']}; border-color: {t['rojo']};
    image: url({CHECK}); }}
QCheckBox::indicator:disabled, QTableWidget::indicator:disabled {{ background: {t['card']}; border-color: {t['borde']}; }}
/* Opciones (una de varias): mismo aro que las casillas, redondo; la elegida, en rojo */
QRadioButton {{ spacing: 8px; color: {t['texto']}; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px;
    border: 1px solid {t['borde_fuerte']}; background: {t['fondo']}; }}
QRadioButton::indicator:hover {{ border-color: {t['acento']}; }}
QRadioButton::indicator:checked {{ border: 4px solid {t['rojo']}; background: {t['titulo']}; width: 8px; height: 8px; }}

/* Barras de avance y deslizador */
QProgressBar {{ border: none; background: {t['borde']}; border-radius: 3px; }}
QProgressBar::chunk {{ background: {t['acento']}; border-radius: 3px; }}
QSlider::groove:horizontal {{ height: 4px; background: {t['borde']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {t['acento']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
    background: {t['titulo']}; border: 2px solid {t['acento']}; }}

/* Tablas: plano contenido con aro de 1 px */
QTableWidget {{ background: {t['card']}; alternate-background-color: {t['fondo']}; border: 1px solid {t['borde']};
    border-radius: 8px; gridline-color: transparent; }}
QTableWidget::item {{ padding: 0 6px; border-bottom: 1px solid {t['borde']}; }}
QTableWidget::item:disabled {{ color: {t['off']}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {t['card']}; border: none; border-bottom: 1px solid {t['borde']};
    padding: 8px 6px; color: {t['texto_sub']}; font-weight: 600; font-size: 12px; }}
QTableCornerButton::section {{ background: {t['card']}; border: none; }}

/* Log: como un fragmento de terminal */
QPlainTextEdit {{ background: {t['log_fondo']}; color: {t['log_texto']}; border: 1px solid {t['borde']};
    border-radius: 6px; font-family: {FUENTE_MONO}; font-size: 12px; padding: 8px 12px; }}

/* Barras de desplazamiento finas */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['scroll']}; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['scroll']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; height: 0; width: 0; }}
QMessageBox, QFileDialog {{ background: {t['card']}; color: {t['texto']}; }}
"""


def paleta(nombre_tema):
    """Paleta de Qt del tema: con ella Fusion dibuja casillas, flechas y diálogos
    con los colores correctos (la hoja de estilos no los cubre)."""
    t = TEMAS[nombre_tema]
    p = QPalette()
    for rol, color in [
        (QPalette.Window, t["fondo"]), (QPalette.WindowText, t["texto"]),
        (QPalette.Base, t["card"]), (QPalette.AlternateBase, t["panel"]),
        (QPalette.Text, t["texto"]), (QPalette.Button, t["card"]),
        (QPalette.ButtonText, t["texto"]), (QPalette.Highlight, t["acento"]),
        (QPalette.HighlightedText, "#ffffff"),
        (QPalette.ToolTipBase, t["card"]), (QPalette.ToolTipText, t["texto"]),
        (QPalette.PlaceholderText, t["texto_sub"]), (QPalette.Link, t["acento"]),
    ]:
        p.setColor(rol, QColor(color))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(t["off"]))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(t["off"]))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(t["off"]))
    return p


ICONOS_NAV = {
    "procesar": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M3 13h18"/>',
    "metadatos": '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="7.5" r="1.4"/>',
    "contenedor": '<path d="M3 4h18v4H3z"/><path d="M5 8h14v12H5z"/><path d="M10 12h4"/>',
    "registro": '<path d="M5 3h14v18H5z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    "configuracion": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3'
                     'M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
}


def icono_nav(nombre, tema="oscuro"):
    """Ícono de trazo: gris en reposo; en la sección activa, blanco (oscuro) o rojo (claro)."""
    t = TEMAS[tema]
    icono = QIcon()
    for color, estado in ((t["nav_icono"], QIcon.Off), (t["nav_icono_activo"], QIcon.On)):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24" '
               f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
               f'stroke-linejoin="round">{ICONOS_NAV[nombre]}</svg>')
        pix = QPixmap()
        pix.loadFromData(svg.encode(), "SVG")
        icono.addPixmap(pix, QIcon.Normal, estado)
    return icono


def pill(texto, tipo):
    lbl = QLabel(texto, objectName="pill")
    lbl.setProperty("tipo", tipo)
    lbl.setAlignment(Qt.AlignCenter)
    return lbl


def tipo_pill(lbl, texto, tipo):
    """Cambia texto y color de una pill ya creada (el color lo pone la hoja de estilos)."""
    lbl.setText(texto)
    lbl.setProperty("tipo", tipo)
    lbl.style().unpolish(lbl)
    lbl.style().polish(lbl)


ICONOS_NAV["tiff"] = '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 12h6M12 12v6"/>'


def formato_gb(nbytes):
    gb = nbytes / 1024 ** 3
    return f"{gb:,.1f} GB".replace(",", "X").replace(".", ",").replace("X", ".") if gb >= 0.1 \
        else f"{nbytes / 1024 ** 2:,.0f} MB".replace(",", ".")


class SinRueda(QObject):
    """La rueda del ratón nunca cambia una selección (listas, números, deslizadores,
    pestañas): sobre ellos solo desplaza la página, como si no estuvieran ahí."""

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


class Ventana(QMainWindow):
    actualizacion_lista = Signal(str, object)  # paso ('buscar' | 'instalar'), resultado o ErrorActualizacion

    def __init__(self):
        super().__init__()
        self.setWindowTitle(TITULO)
        self.setWindowIcon(QIcon(str(ICONO)))
        self.resize(1320, 940)
        self.ajustes = QSettings("TechnoMart", PERFIL)
        self.tema = "claro"
        self.proceso = None
        self.libros_corrida = []
        self.pendiente = {}        # libro -> True si falta convertirlo
        self.resumen = {}
        self.version_nueva = None

        raiz = QWidget(objectName="contenido")
        cuerpo = QHBoxLayout(raiz)
        cuerpo.setContentsMargins(0, 0, 0, 0)
        cuerpo.setSpacing(0)
        cuerpo.addWidget(self._barra_lateral())
        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        derecha.addWidget(self._barra_superior())
        self.secciones = QStackedWidget()
        derecha.addWidget(self.secciones, 1)
        cuerpo.addLayout(derecha, 1)
        self.setCentralWidget(raiz)

        # ── Sección CONVERTIR ──
        self.col = self._pagina("CONVERTIR", "tiff", "PDF de cada libro → carpeta de TIFF, lo más cerca posible "
                                                     "al escaneo original")
        self._seccion_libros()
        self._seccion_proceso()
        self._seccion_resultados()
        self.col.addStretch()

        # ── Sección CONFIGURACIÓN: al pie de la barra, aparte de las de trabajo ──
        self.nav_lay.addStretch()
        separador = QFrame(objectName="navSeparador")
        separador.setFixedHeight(1)
        self.nav_lay.addWidget(separador)
        self.nav_lay.addSpacing(8)
        self.col = self._pagina("CONFIGURACIÓN", "configuracion",
                                "Carpetas, propiedades del TIFF y versión del programa")
        self._seccion_carpetas()
        self._seccion_propiedades()
        self._seccion_version()
        self.col.addStretch()
        self.nav_lay.addSpacing(10)
        self.nav_pie = QLabel(f"v{VERSION}\n{socket.gethostname()}", objectName="navPie")
        self.nav_lay.addWidget(self.nav_pie)

        self.actualizacion_lista.connect(self._actualizacion_lista)
        for combo in self.findChildren(QComboBox):
            combo.activated.connect(combo.hidePopup)
        self._ir_a(int(self.ajustes.value("seccion", 0)))

        self.reloj = QTimer(self, interval=1000, timeout=self._tic)
        self.reloj.start()
        psutil.cpu_percent(None)

        self.aplicar_tema(self.ajustes.value("tema", "oscuro"))
        self._pintar_carpetas()
        self.refrescar_libros()

    # ── Construcción ────────────────────────────────────────────────────────

    @staticmethod
    def _desplazable():
        """Área desplazable para apilar tarjetas: (widget, layout)."""
        cont = QWidget(objectName="contenido")
        col = QVBoxLayout(cont)
        col.setContentsMargins(22, 18, 22, 22)
        col.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(cont)
        return scroll, col

    def _pagina(self, nombre, icono, descripcion):
        scroll, col = self._desplazable()
        self._seccion_nav(nombre, scroll, icono, descripcion)
        return col

    def _seccion_nav(self, nombre, widget, icono, descripcion):
        indice = self.secciones.addWidget(widget)
        titulo = nombre.capitalize()
        b = QPushButton(f"  {titulo}", objectName="navBoton")
        b.setIcon(icono_nav(icono, self.tema))
        b.setProperty("icono", icono)
        b.setIconSize(QSize(18, 18))
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, i=indice: self._ir_a(i))
        self.nav_lay.addWidget(b)
        self.botones_nav.append((b, titulo, descripcion))

    def _ir_a(self, indice):
        indice = indice if 0 <= indice < self.secciones.count() else 0
        self.secciones.setCurrentIndex(indice)
        for i, (b, titulo, descripcion) in enumerate(self.botones_nav):
            b.setChecked(i == indice)
            if i == indice:
                self.page_titulo.setText(titulo)
                self.page_sub.setText(descripcion)
        self.ajustes.setValue("seccion", indice)

    def _card(self, paso, titulo):
        """Tarjeta con el encabezado de la web: línea roja + antetítulo + título."""
        card = QFrame(objectName="card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 20, 18)
        lay.setSpacing(10)
        fila = QHBoxLayout()
        textos = QVBoxLayout()
        textos.setSpacing(2)
        ante = QHBoxLayout()
        ante.setSpacing(8)
        linea = QFrame(objectName="lineaRoja")
        linea.setFixedSize(22, 3)
        ante.addWidget(linea, 0, Qt.AlignVCenter)
        ante.addWidget(QLabel(f"PASO {paso}" if isinstance(paso, int) else paso, objectName="antetitulo"))
        ante.addStretch()
        textos.addLayout(ante)
        textos.addWidget(QLabel(titulo, objectName="titulo"))
        fila.addLayout(textos)
        fila.addStretch()
        lay.addLayout(fila)
        self.col.addWidget(card)
        return lay, fila

    def _barra_lateral(self):
        nav = QFrame(objectName="nav")
        nav.setFixedWidth(272)
        self.nav_lay = QVBoxLayout(nav)
        self.nav_lay.setContentsMargins(0, 18, 0, 16)
        self.nav_lay.setSpacing(0)
        marca = QHBoxLayout()
        marca.setContentsMargins(18, 0, 18, 0)
        chip = QFrame(objectName="logoChip")
        hc = QHBoxLayout(chip)
        hc.setContentsMargins(10, 6, 10, 6)
        logo = QLabel()
        pix = QPixmap(str(LOGO_TM))
        if not pix.isNull():
            logo.setPixmap(pix.scaledToHeight(40, Qt.SmoothTransformation))
        hc.addWidget(logo)
        marca.addWidget(chip)
        marca.addStretch()
        self.nav_lay.addLayout(marca)
        textos = QVBoxLayout()
        textos.setContentsMargins(22, 12, 18, 0)
        textos.setSpacing(1)
        textos.addWidget(QLabel("PDF a TIFF", objectName="navApp"))
        textos.addWidget(QLabel("Recuperación de libros escaneados", objectName="navAppSub"))
        self.nav_lay.addLayout(textos)
        self.nav_lay.addWidget(QLabel("SECCIONES", objectName="navTitulo"))
        self.botones_nav = []
        return nav

    def _barra_superior(self):
        barra = QFrame(objectName="topbar")
        barra.setFixedHeight(64)
        fila = QHBoxLayout(barra)
        fila.setContentsMargins(24, 8, 20, 8)
        fila.setSpacing(14)
        textos = QVBoxLayout()
        textos.setSpacing(1)
        self.page_titulo = QLabel(objectName="pageTitulo")
        self.page_sub = QLabel(objectName="pageSub")
        textos.addWidget(self.page_titulo)
        textos.addWidget(self.page_sub)
        fila.addLayout(textos, 1)
        self.estado_general = pill("Listo para convertir", "ok")
        fila.addWidget(self.estado_general, 0, Qt.AlignVCenter)
        self.btn_tema = QPushButton(objectName="tema")
        self.btn_tema.setCursor(Qt.PointingHandCursor)
        self.btn_tema.setMinimumWidth(140)
        self.btn_tema.clicked.connect(self.cambiar_tema)
        fila.addWidget(self.btn_tema, 0, Qt.AlignVCenter)
        return barra

    # ── PASO 1 · Libros ─────────────────────────────────────────────────────

    def _seccion_libros(self):
        lay, _ = self._card(1, "Libros a convertir")
        self.resumen_carpetas = QLabel(objectName="sub")
        self.resumen_carpetas.setWordWrap(True)
        lay.addWidget(self.resumen_carpetas)

        busq = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar libro, p. ej. AR105")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(self._filtrar_libros)
        busq.addWidget(self.buscar, 1)
        lay.addLayout(busq)

        cab = QHBoxLayout()
        self.libros_titulo = QLabel("Libros en la carpeta de PDF", objectName="sub")
        cab.addWidget(self.libros_titulo)
        cab.addStretch()
        for texto, ayuda, accion in (
                ("Todos", "Marca los libros que se ven en la lista", lambda: self._marcar_todos(True)),
                ("Ninguno", "Desmarca los libros que se ven en la lista", lambda: self._marcar_todos(False)),
                ("Solo pendientes", "Marca los que aún no tienen su carpeta de TIFF", self._marcar_pendientes),
                ("Actualizar", "Vuelve a leer las carpetas", self.refrescar_libros)):
            b = QPushButton(texto)
            b.setToolTip(ayuda)
            b.clicked.connect(accion)
            cab.addWidget(b)
        lay.addLayout(cab)

        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["", "Libro", "Tamaño del PDF", "Estado"])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setSelectionMode(QTableWidget.NoSelection)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.setFocusPolicy(Qt.NoFocus)
        h = self.tabla.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.Fixed)
        self.tabla.setColumnWidth(3, 230)
        self.tabla.verticalHeader().setDefaultSectionSize(34)
        self.tabla.setMinimumHeight(220)
        self.tabla.itemChanged.connect(lambda *_: self._actualizar_titulo_libros())
        lay.addWidget(self.tabla)

        abajo = QHBoxLayout()
        abajo.addWidget(QLabel("Procesos a la vez", objectName="subtitulo"))
        self.procesos = QSpinBox(minimum=1, maximum=max(1, os.cpu_count() or 1))
        self.procesos.setValue(min(self.procesos.maximum(),
                                   int(self.ajustes.value("procesos", PT.procesos_sugeridos()))))
        self.procesos.setToolTip(f"Páginas que se convierten al mismo tiempo. Sugerido para este equipo: "
                                 f"{PT.procesos_sugeridos()}")
        self.procesos.valueChanged.connect(lambda v: self.ajustes.setValue("procesos", v))
        abajo.addWidget(self.procesos)
        abajo.addSpacing(16)
        self.rehacer = QCheckBox("Rehacer los ya convertidos")
        self.rehacer.setToolTip("Borra la carpeta de TIFF de esos libros y la vuelve a crear")
        abajo.addWidget(self.rehacer)
        abajo.addSpacing(16)
        self.aviso = QLabel(objectName="aviso")
        abajo.addWidget(self.aviso, 1)
        self.btn_iniciar = QPushButton("▶  Iniciar conversión", objectName="primario")
        self.btn_iniciar.clicked.connect(self.iniciar)
        abajo.addWidget(self.btn_iniciar)
        lay.addLayout(abajo)

    def _estado_libro(self, libro):
        """(texto, tipo de pill, pendiente)."""
        salida = self.ajustes.value("tiff", "")
        if not salida:
            return "Elige la carpeta de TIFF", "gris", True
        salida = Path(salida)
        if (salida / libro).is_dir():
            n = sum(1 for _ in (salida / libro).glob("*.tif"))
            return f"Convertido · {n} TIFF", "gris", False
        parcial = salida / (libro + PT.SUFIJO_PARCIAL)
        if parcial.is_dir():
            n = sum(1 for _ in parcial.glob("*.tif"))
            return f"A medias · {n} TIFF", "warn", True
        return "Pendiente", "ok", True

    def refrescar_libros(self):
        if self.proceso:
            return
        marcados = {self.tabla.item(r, 1).text() for r in range(self.tabla.rowCount())
                    if self.tabla.item(r, 0).checkState() == Qt.Checked}
        habia = self.tabla.rowCount() > 0
        entrada = self.ajustes.value("pdf", "")
        pdfs, error = [], ""
        if entrada and Path(entrada).is_dir():
            try:
                pdfs = PT.listar_pdfs(Path(entrada))
            except OSError as e:
                error = f"No se pudo leer la carpeta de PDF: {e}"
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(0)
        self.pendiente = {}
        for pdf in pdfs:
            fila = self.tabla.rowCount()
            self.tabla.insertRow(fila)
            texto, tipo, pendiente = self._estado_libro(pdf.stem)
            self.pendiente[pdf.stem] = pendiente
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            marcar = (pdf.stem in marcados) if habia else pendiente
            chk.setCheckState(Qt.Checked if marcar else Qt.Unchecked)
            self.tabla.setItem(fila, 0, chk)
            self.tabla.setItem(fila, 1, QTableWidgetItem(pdf.stem))
            try:
                peso = formato_gb(pdf.stat().st_size)
            except OSError:
                peso = "?"
            celda_peso = QTableWidgetItem(peso)
            celda_peso.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla.setItem(fila, 2, celda_peso)
            self._poner_estado(fila, texto, tipo)
        self.tabla.blockSignals(False)
        self._filtrar_libros()
        self._actualizar_titulo_libros()
        if error:
            self.aviso.setText(error)

    def _poner_estado(self, fila, texto, tipo):
        celda = QWidget()
        hc = QHBoxLayout(celda)
        hc.setContentsMargins(6, 4, 6, 4)
        hc.addWidget(pill(texto, tipo))
        hc.addStretch()
        self.tabla.setCellWidget(fila, 3, celda)

    def _estado_de(self, libro, texto, tipo):
        for fila in range(self.tabla.rowCount()):
            if self.tabla.item(fila, 1).text() == libro:
                self._poner_estado(fila, texto, tipo)

    def _filtrar_libros(self):
        texto = self.buscar.text().strip().lower()
        for fila in range(self.tabla.rowCount()):
            self.tabla.setRowHidden(fila, texto not in self.tabla.item(fila, 1).text().lower())

    def _marcar_todos(self, valor):
        self.tabla.blockSignals(True)
        for fila in range(self.tabla.rowCount()):
            if not self.tabla.isRowHidden(fila):
                self.tabla.item(fila, 0).setCheckState(Qt.Checked if valor else Qt.Unchecked)
        self.tabla.blockSignals(False)
        self._actualizar_titulo_libros()

    def _marcar_pendientes(self):
        self.tabla.blockSignals(True)
        for fila in range(self.tabla.rowCount()):
            libro = self.tabla.item(fila, 1).text()
            self.tabla.item(fila, 0).setCheckState(Qt.Checked if self.pendiente.get(libro) else Qt.Unchecked)
        self.tabla.blockSignals(False)
        self._actualizar_titulo_libros()

    def _seleccionados(self):
        return [self.tabla.item(f, 1).text() for f in range(self.tabla.rowCount())
                if self.tabla.item(f, 0).checkState() == Qt.Checked]

    def _actualizar_titulo_libros(self):
        total = self.tabla.rowCount()
        self.libros_titulo.setText(f"Libros en la carpeta de PDF · {len(self._seleccionados())} de {total} marcados")
        self.aviso.setText("")
        if not self.ajustes.value("pdf", ""):
            self.aviso.setText("Elige la carpeta de PDF en Configuración.")
        elif not self.ajustes.value("tiff", ""):
            self.aviso.setText("Elige la carpeta de TIFF en Configuración.")
        elif total == 0:
            self.aviso.setText("No hay PDF en la carpeta.")

    # ── PASO 2 · En proceso ─────────────────────────────────────────────────

    def _seccion_proceso(self):
        lay, fila = self._card(2, "En proceso")
        self.btn_detener = QPushButton("■  Detener")
        self.btn_detener.setEnabled(False)
        self.btn_detener.setToolTip("Termina las páginas en curso y para; lo convertido se retoma la próxima vez")
        self.btn_detener.clicked.connect(self.detener)
        fila.addWidget(self.btn_detener)

        self.sin_activos = QLabel("Nada en proceso.", objectName="sub")
        lay.addWidget(self.sin_activos)
        self.activo = QWidget()
        v = QVBoxLayout(self.activo)
        v.setContentsMargins(0, 0, 0, 4)
        v.setSpacing(4)
        f = QHBoxLayout()
        self.activo_nombre = QLabel()
        self.activo_detalle = QLabel(objectName="sub")
        f.addWidget(self.activo_nombre)
        f.addStretch()
        f.addWidget(self.activo_detalle)
        v.addLayout(f)
        self.activo_barra = QProgressBar(maximum=100, textVisible=False)
        self.activo_barra.setFixedHeight(8)
        v.addWidget(self.activo_barra)
        self.activo.hide()
        lay.addWidget(self.activo)

        recursos = QGridLayout()
        recursos.setHorizontalSpacing(16)
        self.rec = {}
        for i, (clave, titulo) in enumerate([("cpu", "CPU"), ("ram", "RAM"), ("disco", "Disco de TIFF")]):
            recursos.addWidget(QLabel(titulo, objectName="sub"), 0, i)
            barra = QProgressBar(maximum=100, textVisible=False)
            barra.setFixedHeight(8)
            recursos.addWidget(barra, 1, i)
            texto = QLabel()
            recursos.addWidget(texto, 2, i)
            self.rec[clave] = (barra, texto)
        lay.addLayout(recursos)

        lay.addWidget(QLabel("Log en vivo", objectName="sub"))
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumBlockCount(3000)
        self.log.setMinimumHeight(160)
        lay.addWidget(self.log)

    # ── PASO 3 · Resultados ─────────────────────────────────────────────────

    def _seccion_resultados(self):
        lay, fila = self._card(3, "Resultados de esta ejecución")
        b = QPushButton("Abrir carpeta de TIFF")
        b.clicked.connect(lambda: self.abrir(self.ajustes.value("tiff", "")))
        fila.addWidget(b)
        metricas = QHBoxLayout()
        self.metrica = {}
        for clave, titulo, tipo in [("ok", "Convertidos", ""), ("omitido", "Ya estaban", ""),
                                    ("aviso", "Páginas con aviso", "warn"), ("error", "Con error", "error")]:
            caja = QFrame(objectName="metrica")
            v = QVBoxLayout(caja)
            v.setContentsMargins(12, 8, 12, 8)
            v.addWidget(QLabel(titulo, objectName="sub"))
            valor = QLabel("0", objectName="metricaValor")
            valor.setProperty("tipo", tipo)
            v.addWidget(valor)
            metricas.addWidget(caja)
            self.metrica[clave] = valor
        lay.addLayout(metricas)
        self.lista_res = QVBoxLayout()
        self.lista_res.setSpacing(4)
        lay.addLayout(self.lista_res)

    def _resultado(self, libro, texto, tipo):
        fila = QHBoxLayout()
        fila.addWidget(pill(texto, tipo))
        fila.addWidget(QLabel(libro))
        fila.addStretch()
        cont = QWidget()
        cont.setLayout(fila)
        fila.setContentsMargins(0, 0, 0, 0)
        self.lista_res.addWidget(cont)

    def _limpiar_resultados(self):
        while self.lista_res.count():
            w = self.lista_res.takeAt(0).widget()
            if w:
                w.deleteLater()
        for valor in self.metrica.values():
            valor.setText("0")

    def _sumar(self, clave):
        self.resumen[clave] = self.resumen.get(clave, 0) + 1
        self.metrica[clave].setText(str(self.resumen[clave]))

    # ── Configuración ──────────────────────────────────────────────────────

    def _seccion_carpetas(self):
        lay, _ = self._card("CARPETAS DE TRABAJO", "Dónde se leen los PDF y se dejan los TIFF")
        bloque = QFrame(objectName="selector")
        gc = QGridLayout(bloque)
        gc.setContentsMargins(14, 10, 14, 12)
        gc.setHorizontalSpacing(10)
        gc.setVerticalSpacing(6)
        cab = QHBoxLayout()
        cab.addWidget(QLabel("Carpetas de trabajo", objectName="subtitulo"))
        cab.addStretch()
        gc.addLayout(cab, 0, 0, 1, 4)
        self.campo_carpeta = {}
        self.botones_carpeta = []
        for fila, (clave, nombre, ayuda) in enumerate([
                ("pdf", "PDF", "PDF finales de cada libro (los de OUTPUT de Procesamiento)"),
                ("tiff", "TIFF", "Aquí se crea una carpeta de TIFF por libro")], 1):
            etiqueta = QLabel(nombre)
            etiqueta.setStyleSheet("font-weight:700;")
            etiqueta.setToolTip(ayuda)
            etiqueta.setMinimumWidth(96)
            gc.addWidget(etiqueta, fila, 0)
            campo = QLineEdit(readOnly=True)
            campo.setToolTip(ayuda)
            gc.addWidget(campo, fila, 1)
            b = QPushButton("Elegir…")
            b.clicked.connect(lambda _=False, c=clave, n=nombre: self.elegir_carpeta(c, n))
            gc.addWidget(b, fila, 2)
            abrir = QPushButton("Abrir")
            abrir.clicked.connect(lambda _=False, c=clave: self.abrir(self.ajustes.value(c, "")))
            gc.addWidget(abrir, fila, 3)
            self.campo_carpeta[clave] = campo
            self.botones_carpeta += [b]
        gc.setColumnStretch(1, 1)
        nota = QLabel("La carpeta de TIFF debe ser distinta a la de PDF. Cada libro queda en "
                      "<TIFF>/<libro>/Hoja 0 Recto.tif, Hoja 1 Recto.tif, Hoja 1 Verso.tif…", objectName="sub")
        nota.setWordWrap(True)
        gc.addWidget(nota, 3, 0, 1, 4)
        self.aviso_carpetas = QLabel(objectName="aviso")
        self.aviso_carpetas.setWordWrap(True)
        gc.addWidget(self.aviso_carpetas, 4, 0, 1, 4)
        lay.addWidget(bloque)

    def _pintar_carpetas(self):
        for clave, campo in self.campo_carpeta.items():
            campo.setText(self.ajustes.value(clave, ""))
        pdf, tiff = self.ajustes.value("pdf", ""), self.ajustes.value("tiff", "")
        self.aviso_carpetas.setText("")
        if pdf and tiff and Path(pdf).resolve() == Path(tiff).resolve():
            self.aviso_carpetas.setText("La carpeta de TIFF debe ser distinta a la de PDF.")
        self.resumen_carpetas.setText(f"PDF: {pdf or 'sin elegir'}   →   TIFF: {tiff or 'sin elegir'}")

    def elegir_carpeta(self, clave, nombre):
        ruta = QFileDialog.getExistingDirectory(self, f"Carpeta de {nombre}",
                                                self.ajustes.value(clave, "") or str(Path.home()))
        if ruta:
            self.ajustes.setValue(clave, ruta)
            self._pintar_carpetas()
            self.refrescar_libros()

    def abrir(self, ruta):
        if ruta and Path(ruta).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))

    def _seccion_propiedades(self):
        lay, _ = self._card("PROPIEDADES DEL TIFF", "Como las deja el escáner")
        nota = QLabel("Cada TIFF se guarda sin compresión y con 64 filas por tira. El modelo del escáner se toma "
                      "del PDF (su Creador), para que sea el mismo de su PDF; el de aquí solo se usa si el PDF no "
                      "lo dice. La marca, el software y el equipo no están en el PDF.", objectName="sub")
        nota.setWordWrap(True)
        lay.addWidget(nota)
        bloque = QFrame(objectName="selector")
        gc = QGridLayout(bloque)
        gc.setContentsMargins(14, 10, 14, 12)
        gc.setHorizontalSpacing(10)
        gc.setVerticalSpacing(6)
        self.propiedades = {}
        for fila, (clave, etiqueta) in enumerate((("marca", "Marca"), ("modelo", "Modelo si el PDF no lo dice"),
                                                  ("software", "Software"), ("equipo", "Equipo"))):
            lbl = QLabel(etiqueta)
            lbl.setStyleSheet("font-weight:700;")
            gc.addWidget(lbl, fila, 0)
            campo = QLineEdit(self.ajustes.value(f"prop_{clave}", PT.PREDETERMINADAS[clave]))
            campo.editingFinished.connect(
                lambda c=clave, w=campo: self.ajustes.setValue(f"prop_{c}", w.text().strip()))
            gc.addWidget(campo, fila, 1)
            self.propiedades[clave] = campo
        gc.setColumnStretch(1, 1)
        lay.addWidget(bloque)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Compresión: ninguna  ·  Filas por tira: 64  ·  300 DPI", objectName="sub"))
        fila.addStretch()
        b = QPushButton("Restablecer predeterminadas")
        b.clicked.connect(self._propiedades_predeterminadas)
        fila.addWidget(b)
        lay.addLayout(fila)

    def _propiedades_predeterminadas(self):
        for clave, campo in self.propiedades.items():
            campo.setText(PT.PREDETERMINADAS[clave])
            self.ajustes.setValue(f"prop_{clave}", PT.PREDETERMINADAS[clave])

    # ── Versión y actualización ──

    def _seccion_version(self):
        lay, _ = self._card("CONFIGURACIÓN", "Versión del programa")
        nota = QLabel("Busca en GitHub si hay una versión más nueva y la instala. Los ajustes y las "
                      "carpetas de datos se conservan.", objectName="sub")
        nota.setWordWrap(True)
        lay.addWidget(nota)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Instalada", objectName="subtitulo"))
        fila.addWidget(QLabel(f"v{VERSION}"))
        fila.addSpacing(16)
        self.btn_buscar_act = QPushButton("Buscar actualización")
        self.btn_buscar_act.clicked.connect(self._buscar_actualizacion)
        fila.addWidget(self.btn_buscar_act)
        self.btn_instalar_act = QPushButton("Actualizar", objectName="primario")
        self.btn_instalar_act.clicked.connect(self._instalar_actualizacion)
        self.btn_instalar_act.hide()
        fila.addWidget(self.btn_instalar_act)
        fila.addStretch()
        lay.addLayout(fila)
        self.estado_act = QLabel(objectName="sub")
        self.estado_act.setWordWrap(True)
        self.estado_act.hide()
        lay.addWidget(self.estado_act)

    def _estado_actualizacion(self, texto, tipo="sub"):
        self.estado_act.setText(texto)
        self.estado_act.setObjectName(tipo)
        self.estado_act.style().unpolish(self.estado_act)
        self.estado_act.style().polish(self.estado_act)
        self.estado_act.show()

    def _en_segundo_plano(self, paso, funcion):
        def correr():
            try:
                resultado = funcion()
            except ACT.ErrorActualizacion as e:
                resultado = e
            except Exception as e:  # cualquier otro fallo se muestra, no tumba la ventana
                resultado = ACT.ErrorActualizacion(str(e))
            self.actualizacion_lista.emit(paso, resultado)
        threading.Thread(target=correr, daemon=True).start()

    def _buscar_actualizacion(self):
        self.btn_buscar_act.setEnabled(False)
        self.btn_instalar_act.hide()
        self._estado_actualizacion("Buscando en GitHub…")
        self._en_segundo_plano("buscar", ACT.buscar)

    def _instalar_actualizacion(self):
        if self.proceso:
            self._estado_actualizacion("Hay una conversión en curso. Espera a que termine para actualizar.", "aviso")
            return
        r = QMessageBox.question(
            self, "Actualizar",
            f"Se instalará la versión {self.version_nueva} y el programa se reiniciará.\n"
            "Los ajustes y las carpetas de datos se conservan.\n¿Continuar?")
        if r != QMessageBox.Yes:
            return
        self.btn_buscar_act.setEnabled(False)
        self.btn_instalar_act.setEnabled(False)
        self._estado_actualizacion(f"Instalando la versión {self.version_nueva}…")
        version = self.version_nueva
        self._en_segundo_plano("instalar", lambda: ACT.instalar(version, registro=lambda _: None))

    def _actualizacion_lista(self, paso, resultado):
        self.btn_buscar_act.setEnabled(True)
        self.btn_instalar_act.setEnabled(True)
        if isinstance(resultado, ACT.ErrorActualizacion):
            self._estado_actualizacion(str(resultado), "aviso")
            return
        if paso == "buscar":
            if resultado["hay_nueva"]:
                self.version_nueva = resultado["remota"]
                self.btn_instalar_act.setText(f"Actualizar a v{self.version_nueva}")
                self.btn_instalar_act.show()
                self._estado_actualizacion(f"Hay una versión nueva: v{self.version_nueva}.")
            elif not resultado["remota"]:
                self._estado_actualizacion("Aún no hay versiones publicadas en GitHub.")
            else:
                self._estado_actualizacion(f"✓ Tienes la última versión (v{VERSION}).")
            return
        self._estado_actualizacion(f"✓ Actualizado a v{ACT.version_local()}. Reiniciando…")
        QMessageBox.information(self, "Actualizar",
                                f"Se instaló la versión {ACT.version_local()}. El programa se reiniciará.")
        self.ajustes.sync()
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())])

    # ── Tema claro / oscuro ────────────────────────────────────────────────

    def aplicar_tema(self, nombre):
        self.tema = nombre
        self.ajustes.setValue("tema", nombre)
        app = QApplication.instance()
        app.setPalette(paleta(nombre))
        app.setStyleSheet(estilo(nombre))
        for b, _, _ in getattr(self, "botones_nav", []):
            b.setIcon(icono_nav(b.property("icono"), nombre))
        self.btn_tema.setText("☀  Modo claro" if nombre == "oscuro" else "☾  Modo oscuro")

    def cambiar_tema(self):
        self.aplicar_tema("claro" if self.tema == "oscuro" else "oscuro")

    # ── Conversión ──────────────────────────────────────────────────────────

    def escribir(self, texto):
        self.log.appendPlainText(f"[{datetime.now():%H:%M:%S}] {texto}")

    def iniciar(self):
        entrada, salida = self.ajustes.value("pdf", ""), self.ajustes.value("tiff", "")
        if not entrada or not Path(entrada).is_dir():
            QMessageBox.warning(self, TITULO, "Elige en Configuración una carpeta de PDF que exista.")
            return
        if not salida:
            QMessageBox.warning(self, TITULO, "Elige en Configuración la carpeta donde se guardan los TIFF.")
            return
        if Path(salida).resolve() == Path(entrada).resolve():
            QMessageBox.warning(self, TITULO, "La carpeta de TIFF debe ser distinta a la de PDF.")
            return
        libros = self._seleccionados()
        if not libros:
            QMessageBox.information(self, TITULO, "Marca al menos un libro.")
            return
        if self.rehacer.isChecked():
            hechos = [l for l in libros if not self.pendiente.get(l, True)]
            if hechos and QMessageBox.question(
                    self, TITULO, f"{len(hechos)} libro(s) marcados ya están convertidos. Sus TIFF se "
                    "borrarán y se volverán a crear. ¿Seguir?") != QMessageBox.Yes:
                return
        args = [str(SCRIPT_DIR / "pdf_a_tiff.py"), "--entrada", entrada, "--salida", salida,
                "--procesos", str(self.procesos.value()), "--compresion", "ninguna"]
        for clave, campo in self.propiedades.items():
            args += [f"--{clave}", campo.text().strip()]
        for libro in libros:
            args += ["--libro", libro]
        if self.rehacer.isChecked():
            args.append("--rehacer")

        self.libros_corrida = libros
        self.resumen = {}
        self._limpiar_resultados()
        self.log.clear()
        self.escribir(f"Convirtiendo {len(libros)} libro(s)…")
        self.proceso = QProcess(self)
        self.proceso.setProcessChannelMode(QProcess.MergedChannels)
        self.proceso.readyReadStandardOutput.connect(self._leer)
        self.proceso.finished.connect(self._fin)
        self.proceso.start(sys.executable, ["-u", *args])
        self._en_curso(True)

    def _en_curso(self, si):
        self.btn_iniciar.setEnabled(not si)
        self.btn_detener.setEnabled(si)
        for w in (self.procesos, self.rehacer, self.tabla, self.btn_instalar_act, *self.botones_carpeta,
                  *self.propiedades.values()):
            w.setEnabled(not si)
        tipo_pill(self.estado_general, "Convirtiendo…" if si else "Listo para convertir", "info" if si else "ok")
        self.sin_activos.setVisible(not si)
        self.activo.setVisible(si)
        if si:
            self.activo_nombre.setText("Iniciando…")
            self.activo_detalle.setText("")
            self.activo_barra.setValue(0)

    def _leer(self):
        while self.proceso and self.proceso.canReadLine():
            self._linea(bytes(self.proceso.readLine()).decode("utf-8", "replace").rstrip("\n"))

    def _linea(self, linea):
        p = linea.split("|")
        tipo = p[0]
        if tipo == "LIBRO" and len(p) >= 3:
            n = self.libros_corrida.index(p[1]) + 1 if p[1] in self.libros_corrida else "?"
            self.activo_nombre.setText(f"{p[1]} · libro {n} de {len(self.libros_corrida)}")
            self.activo_detalle.setText(f"0 de {p[2]} páginas")
            self.activo_barra.setMaximum(max(1, int(p[2])))
            self.activo_barra.setValue(0)
            self.escribir(f"▶ {p[1]} ({p[2]} páginas)")
            self._estado_de(p[1], "Convirtiendo…", "info")
        elif tipo == "PROGRESO" and len(p) >= 4:
            self.activo_barra.setMaximum(max(1, int(p[3])))
            self.activo_barra.setValue(int(p[2]))
            self.activo_detalle.setText(f"{p[2]} de {p[3]} páginas")
        elif tipo == "AVISO" and len(p) >= 4:
            self._sumar("aviso")
            self.escribir(f"⚠ {p[1]}, página {p[2]}: {p[3]}")
        elif tipo == "OK" and len(p) >= 6:
            self._sumar("ok")
            extra = []
            if p[3] != "0":
                extra.append(f"{p[3]} agrandada(s)")
            if p[4] != "0":
                extra.append(f"{p[4]} renderizada(s)")
            self.escribir(f"✓ {p[1]}: {p[2]} TIFF en {p[5]} s" + (f" · {', '.join(extra)}" if extra else ""))
            self._estado_de(p[1], f"Convertido · {p[2]} TIFF", "gris")
            self._resultado(p[1], "Convertido" + (" con avisos" if extra else ""), "warn" if extra else "ok")
        elif tipo == "OMITIDO" and len(p) >= 3:
            self._sumar("omitido")
            self.escribir(f"⏭ {p[1]}: {p[2]}")
            self._resultado(p[1], "Ya estaba", "gris")
        elif tipo == "ERROR" and len(p) >= 3:
            self._sumar("error")
            self.escribir(f"✗ {p[1]}: {p[2]}")
            self._estado_de(p[1], "Error", "error")
            self._resultado(f"{p[1]}: {p[2]}", "Error", "error")
        elif linea.strip():
            self.escribir(linea)

    def detener(self):
        if not self.proceso:
            return
        self.btn_detener.setEnabled(False)
        self.activo_nombre.setText("Deteniendo: se terminan las páginas en curso…")
        os.kill(int(self.proceso.processId()), signal.SIGINT)

    def _fin(self, codigo, _estado):
        self._leer()
        self.proceso = None
        self._en_curso(False)
        r = self.resumen
        partes = [f"{r.get('ok', 0)} convertido(s)"]
        if r.get("omitido"):
            partes.append(f"{r['omitido']} ya estaban")
        if r.get("error"):
            partes.append(f"{r['error']} con error")
        if codigo == 130:
            self.escribir("Detenido. Lo convertido se retoma la próxima vez. " + " · ".join(partes))
            tipo_pill(self.estado_general, "Detenido", "warn")
        else:
            self.escribir("Terminado: " + " · ".join(partes))
            if r.get("error"):
                tipo_pill(self.estado_general, "Terminado con errores", "error")
        self.tabla.setRowCount(0)   # se vuelven a marcar solo los pendientes
        self.refrescar_libros()

    def _tic(self):
        cpu = psutil.cpu_percent(None)
        ram = psutil.virtual_memory()
        barra, texto = self.rec["cpu"]
        barra.setValue(int(cpu))
        texto.setText(f"{cpu:.0f}%")
        barra, texto = self.rec["ram"]
        barra.setValue(int(ram.percent))
        texto.setText(f"{(ram.total - ram.available) / 1024 ** 3:.1f} / {ram.total / 1024 ** 3:.1f} GB")
        barra, texto = self.rec["disco"]
        ruta = Path(self.ajustes.value("tiff", "") or Path.home())
        while not ruta.exists() and ruta != ruta.parent:
            ruta = ruta.parent
        try:
            d = psutil.disk_usage(str(ruta))
            barra.setValue(int(d.percent))
            texto.setText(f"{formato_gb(d.used)} / {formato_gb(d.total)}  ·  libres {formato_gb(d.free)}")
        except OSError:
            texto.setText("No disponible")

    def closeEvent(self, evento):
        if self.proceso:
            if QMessageBox.question(self, TITULO, "Hay una conversión en curso. ¿Detenerla y cerrar? "
                                    "Lo convertido se retoma la próxima vez.") != QMessageBox.Yes:
                evento.ignore()
                return
            os.kill(int(self.proceso.processId()), signal.SIGINT)
            self.proceso.waitForFinished(120000)
        evento.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDF a TIFF")
    app.setDesktopFileName("pdf-a-tiff")
    app.setWindowIcon(QIcon(str(ICONO)))
    app.setStyle("Fusion")
    for ttf in (Path(__file__).resolve().parent / "fuentes").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(ttf))
    fuente = QFont()
    fuente.setFamilies(FUENTE_TEXTO)
    fuente.setPixelSize(13)
    app.setFont(fuente)
    sin_rueda = SinRueda(app)
    app.installEventFilter(sin_rueda)
    ventana = Ventana()
    ventana.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
