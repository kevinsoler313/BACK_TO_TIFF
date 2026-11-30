# PDF a TIFF

Recupera la carpeta de TIFF de cada libro a partir del PDF que genera
[PROCESAMIENTO_TM](https://github.com/kevinsoler313/PROCESAMIENTO_TM), lo más
parecida posible a los TIFF escaneados originales.

```
<carpeta PDF>/AR10585.pdf   →   <carpeta TIFF>/AR10585/Hoja 0 Recto.tif
                                                      Hoja 1 Recto.tif
                                                      Hoja 1 Verso.tif
                                                      Hoja 2 Recto.tif …
```

## Cómo consigue la mayor calidad

- **No imprime la página.** El programa saca la imagen escaneada tal como
  está guardada dentro del PDF y la decodifica una sola vez. No hay
  re-muestreo ni una segunda compresión.
- **Páginas guardadas sin pérdida.** Tesseract guarda así las páginas en gris
  y las de 1 bit, que son las de texto. Esas salen **idénticas píxel a píxel**
  al TIFF original.
- **Páginas guardadas en JPEG.** Tesseract usa JPEG para las páginas a color o
  con aspecto de fotografía. El TIFF conserva exactamente lo que quedó en el
  PDF. Lo que el JPEG perdió no se puede recuperar.
  - En la prueba, una página a color quedó a 34 dB del original.
  - "Imprimir" esa misma página con pdftoppm la deja en 26 dB, y además con la
    marca de agua.
- **Sin marca de agua ni capa de OCR.** Son capas aparte del PDF, así que no
  pasan al TIFF.
- **Páginas reducidas en el PDF.** PROCESAMIENTO_TM reduce las imágenes de más
  de 300 MB. Esas páginas se agrandan al tamaño original de la página a
  300 DPI, con Lanczos. El registro lo avisa ("agrandada"), porque el detalle
  perdido no vuelve.
- **Páginas sin imagen escaneada.** Se renderizan a 300 DPI con pdftoppm y el
  registro lo avisa ("renderizada").
- **Formato del TIFF.** Igual a los del escáner:
  - Compresión: ninguna. Filas por tira: 64.
  - Mismo modo de color que la imagen del PDF, 300 DPI y perfil ICC si lo había.

## Propiedades del TIFF

| Propiedad (Windows) | Valor |
|---|---|
| Marca | Image Access |
| Modelo | El del PDF: su Creador, o "Equipo:" en las palabras clave. Si el PDF no lo dice, Bookeye 5 V2 Archive |
| Software | Batch Scan Wizard 6.02.43 |
| Equipo | DESKTOP-9IVINK9 |

El modelo sale del PDF para que cada libro diga el mismo escáner que su PDF.
La marca, el software y el equipo no están en el PDF, así que son fijos. Se
cambian en la interfaz, en **Propiedades del TIFF**.

## Instalación (Ubuntu)

```bash
cd ~/Documentos
git clone https://github.com/kevinsoler313/BACK_TO_TIFF.git
cd BACK_TO_TIFF && bash instalar.sh
```

Queda "PDF a TIFF" en el menú y en el escritorio. Para actualizar, usa
**Configuración › Buscar actualización**.

## Uso

La interfaz tiene el mismo diseño que la de Procesamiento: barra lateral,
tarjetas por paso y modo claro u oscuro.

1. **Carpetas.** En **Configuración**, elige la carpeta de PDF y la carpeta
   donde se crean los TIFF. Deben ser distintas.
2. **Libros.** En **Convertir › Paso 1**, marca los libros que quieres
   convertir. Al abrir quedan marcados los pendientes.
3. **Convertir.** El **Paso 2** muestra el avance por páginas, el uso del
   equipo y el log. El **Paso 3** muestra el resultado de cada libro.
   - **Detener** termina las páginas en curso y para.
   - Lo convertido queda en `<libro>.en_proceso` y la próxima vez sigue donde
     iba.
4. **Resultado.**
   - La carpeta `<libro>` aparece solo cuando el libro está completo y
     verificado, es decir, cuando tiene un TIFF por cada página del PDF.
   - Los libros que ya tienen carpeta se omiten, salvo que marques **Rehacer
     los ya convertidos**.
   - Cada libro queda anotado en `<carpeta TIFF>/registro_pdf_a_tiff.csv`, con
     las páginas, cuántas se agrandaron o renderizaron, el tiempo y el estado.

### Por línea de comandos

```bash
tiff_env/bin/python pdf_a_tiff.py --entrada <carpeta PDF> --salida <carpeta TIFF> \
    [--libro AR10585 ...] [--procesos 4] [--rehacer] \
    [--marca …] [--modelo …] [--software …] [--equipo …]
```

## Espacio en disco

Un TIFF sin compresión ocupa mucho más que el PDF. Por ejemplo, una página de
2480×3508 pesa 26 MB a color y 8.7 MB en gris. Revisa el espacio libre antes de
convertir libros grandes.
