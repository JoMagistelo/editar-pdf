#pyinstaller --onefile --windowed --name UnirPDFs editar_pdfs.py
import os
import tkinter as tk
from tkinter import filedialog, messagebox

from pypdf import PdfWriter, PdfReader

# ============================================================
# DRAG & DROP
# ============================================================

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DRAG_DROP_DISPONIBLE = True
except ImportError:
    DRAG_DROP_DISPONIBLE = False

# ============================================================
# PREVISUALIZACIÓN
# ============================================================

try:
    import fitz  # PyMuPDF
    from PIL import Image, ImageTk
    PREVIEW_DISPONIBLE = True
except ImportError:
    PREVIEW_DISPONIBLE = False


# ============================================================
# VARIABLES GLOBALES
# ============================================================

ventana = None
lista = None


# ============================================================
# DRAG & DROP
# ============================================================

def obtener_archivos_drag_drop(data):
    """
    Convierte la cadena recibida de Windows mediante Drag & Drop
    en una lista de rutas.
    """
    try:
        rutas = ventana.tk.splitlist(data)
    except Exception:
        rutas = [data]

    archivos = []

    for ruta in rutas:
        ruta = ruta.strip("{}")

        if os.path.isfile(ruta) and ruta.lower().endswith(".pdf"):
            archivos.append(ruta)

    return archivos


def archivos_soltar(event):
    """
    Agrega PDFs arrastrados desde el Explorador de Windows.
    """
    archivos = obtener_archivos_drag_drop(event.data)

    if not archivos:
        return

    existentes = set(lista.get(0, tk.END))

    for archivo in archivos:
        if archivo not in existentes:
            lista.insert(tk.END, archivo)
            existentes.add(archivo)


# ============================================================
# SELECCIONAR PDFS
# ============================================================

def seleccionar_pdfs():
    archivos = filedialog.askopenfilenames(
        title="Selecciona uno o varios PDFs",
        filetypes=[
            ("Archivos PDF", "*.pdf"),
            ("Todos los archivos", "*.*")
        ]
    )

    if not archivos:
        return

    # Se conserva el comportamiento original:
    # el botón reemplaza el contenido de la lista.
    lista.delete(0, tk.END)

    for archivo in archivos:
        lista.insert(tk.END, archivo)


# ============================================================
# UNIR PDFS
# ============================================================

def guardar_pdf():

    archivos = lista.get(0, tk.END)

    if not archivos:
        messagebox.showwarning(
            "Sin archivos",
            "Primero selecciona los PDFs que quieres unir."
        )
        return

    archivo_salida = filedialog.asksaveasfilename(
        title="Guardar PDF unido",
        defaultextension=".pdf",
        filetypes=[
            ("Archivo PDF", "*.pdf")
        ],
        initialfile="PDF_unido.pdf"
    )

    if not archivo_salida:
        return

    # Nunca permitir que la unión destruya uno de los originales.
    if any(
        os.path.normcase(os.path.realpath(archivo_salida)) ==
        os.path.normcase(os.path.realpath(archivo))
        for archivo in archivos
    ):
        messagebox.showwarning(
            "Destino no válido",
            "No puedes guardar el PDF unido encima de un PDF de origen."
        )
        return

    writer = None

    try:

        writer = PdfWriter()

        for archivo in archivos:
            writer.append(archivo)

        with open(
            archivo_salida,
            "wb"
        ) as salida:
            writer.write(salida)

        messagebox.showinfo(
            "Proceso terminado",
            (
                "PDF creado correctamente:\n\n"
                f"{archivo_salida}"
            )
        )

    except Exception as e:

        messagebox.showerror(
            "Error",
            (
                "No se pudieron unir los PDFs.\n\n"
                f"Detalle:\n{e}"
            )
        )

    finally:

        if writer is not None:
            try:
                writer.close()
            except Exception:
                pass


# ============================================================
# EDITOR DE ROTACIÓN
# ============================================================

class EditorRotacion:

    def __init__(self, parent, archivo):

        self.parent = parent
        self.archivo = archivo

        # ----------------------------------------------------
        # PDF
        # ----------------------------------------------------

        self.reader = None
        self.total_paginas = 0

        # ----------------------------------------------------
        # PÁGINA ACTUAL
        # ----------------------------------------------------

        self.pagina_actual = 0

        # ----------------------------------------------------
        # ROTACIONES
        #
        # {
        #     indice_pagina: grados
        # }
        #
        # Ejemplo:
        #
        # {
        #     0: 90,
        #     2: 180,
        #     5: 270
        # }
        # ----------------------------------------------------

        self.rotaciones = {}

        # ----------------------------------------------------
        # PREVIEW
        # ----------------------------------------------------

        self.documento_preview = None
        self.imagen_preview = None

        # ----------------------------------------------------
        # VENTANA
        # ----------------------------------------------------

        self.ventana = tk.Toplevel(parent)

        self.ventana.title(
            f"Rotar PDF - {os.path.basename(archivo)}"
        )

        self.ventana.geometry(
            "950x800"
        )

        self.ventana.minsize(
            850,
            700
        )

        self.ventana.transient(parent)

        self.ventana.grab_set()

        # ----------------------------------------------------
        # ABRIR PDF
        # ----------------------------------------------------

        try:

            self.reader = PdfReader(
                self.archivo
            )

            self.total_paginas = len(
                self.reader.pages
            )

            if self.total_paginas == 0:

                raise ValueError(
                    "El PDF no contiene páginas."
                )

        except Exception as e:

            self.ventana.destroy()

            messagebox.showerror(
                "Error",
                f"No se pudo abrir el PDF.\n\n{e}",
                parent=parent
            )

            return

        # ----------------------------------------------------
        # INTERFAZ
        # ----------------------------------------------------

        self.crear_interfaz()

        # ----------------------------------------------------
        # CARGAR PRIMERA PÁGINA
        # ----------------------------------------------------

        self.mostrar_pagina(
            0
        )

    # ========================================================
    # INTERFAZ
    # ========================================================

    def crear_interfaz(self):

        # ----------------------------------------------------
        # ENCABEZADO
        # ----------------------------------------------------

        frame_header = tk.Frame(
            self.ventana
        )

        frame_header.pack(
            fill=tk.X,
            padx=20,
            pady=(10, 3)
        )

        tk.Label(
            frame_header,
            text="Rotar PDF",
            font=("Arial", 20, "bold")
        ).pack()

        tk.Label(
            frame_header,
            text=os.path.basename(
                self.archivo
            ),
            font=("Arial", 10)
        ).pack(
            pady=(2, 0)
        )

        # ----------------------------------------------------
        # VISTA PREVIA
        # ----------------------------------------------------

        frame_preview = tk.Frame(
            self.ventana,
            bd=1,
            relief=tk.SOLID,
            height=330
        )

        frame_preview.pack(
            fill=tk.X,
            padx=20,
            pady=8
        )

        # Evita que el contenido expanda verticalmente
        # el área de vista previa.
        frame_preview.pack_propagate(
            False
        )

        self.preview = tk.Label(
            frame_preview,
            text="Cargando vista previa...",
            font=("Arial", 12)
        )

        self.preview.pack(
            fill=tk.BOTH,
            expand=True,
            padx=10,
            pady=10
        )

        # ----------------------------------------------------
        # ESTADO
        # ----------------------------------------------------

        frame_estado = tk.Frame(
            self.ventana
        )

        frame_estado.pack(
            pady=3
        )

        self.label_pagina = tk.Label(
            frame_estado,
            text="Página 1 de 1",
            font=("Arial", 11, "bold")
        )

        self.label_pagina.pack()

        self.label_rotacion = tk.Label(
            frame_estado,
            text="Rotación: 0°",
            font=("Arial", 10)
        )

        self.label_rotacion.pack(
            pady=(1, 0)
        )

        # ----------------------------------------------------
        # MODO DE ROTACIÓN
        # ----------------------------------------------------

        frame_modo = tk.Frame(
            self.ventana
        )

        frame_modo.pack(
            pady=(2, 2)
        )

        self.rotar_todo = tk.BooleanVar(
            value=False
        )

        self.check_rotar_todo = tk.Checkbutton(
            frame_modo,
            text="Rotar todo el documento",
            variable=self.rotar_todo,
            command=self.cambiar_modo_rotacion,
            font=("Arial", 11, "bold"),
            cursor="hand2"
        )

        self.check_rotar_todo.pack()

        # ----------------------------------------------------
        # NAVEGACIÓN DE PÁGINAS
        # ----------------------------------------------------

        frame_navegacion = tk.Frame(
            self.ventana
        )

        frame_navegacion.pack(
            pady=3
        )

        self.boton_anterior = tk.Button(
            frame_navegacion,
            text="◀ Página anterior",
            command=self.pagina_anterior,
            width=18,
            height=2
        )

        self.boton_anterior.pack(
            side=tk.LEFT,
            padx=5
        )

        self.boton_siguiente = tk.Button(
            frame_navegacion,
            text="Página siguiente ▶",
            command=self.pagina_siguiente,
            width=18,
            height=2
        )

        self.boton_siguiente.pack(
            side=tk.LEFT,
            padx=5
        )

        # ----------------------------------------------------
        # ROTACIÓN
        # ----------------------------------------------------

        frame_rotacion = tk.Frame(
            self.ventana
        )

        frame_rotacion.pack(
            pady=2
        )

        tk.Label(
            frame_rotacion,
            text="Rotar:",
            font=("Arial", 11, "bold")
        ).pack()

        frame_flechas = tk.Frame(
            frame_rotacion
        )

        frame_flechas.pack(
            pady=2
        )

        self.boton_izquierda = tk.Button(
            frame_flechas,
            text="↶",
            command=self.rotar_izquierda,
            font=("Arial", 26, "bold"),
            width=5,
            height=1,
            cursor="hand2"
        )

        self.boton_izquierda.pack(
            side=tk.LEFT,
            padx=10
        )

        self.boton_derecha = tk.Button(
            frame_flechas,
            text="↷",
            command=self.rotar_derecha,
            font=("Arial", 26, "bold"),
            width=5,
            height=1,
            cursor="hand2"
        )

        self.boton_derecha.pack(
            side=tk.LEFT,
            padx=10
        )

        # ----------------------------------------------------
        # ACCIONES
        # ----------------------------------------------------

        frame_acciones = tk.Frame(
            self.ventana
        )

        frame_acciones.pack(
            pady=(4, 10)
        )

        tk.Button(
            frame_acciones,
            text="Guardar PDF rotado",
            command=self.guardar,
            width=24,
            height=2,
            cursor="hand2"
        ).pack(
            side=tk.LEFT,
            padx=6
        )

        tk.Button(
            frame_acciones,
            text="Cancelar",
            command=self.cerrar,
            width=14,
            height=2,
            cursor="hand2"
        ).pack(
            side=tk.LEFT,
            padx=6
        )

    # ========================================================
    # CAMBIAR MODO DE ROTACIÓN
    # ========================================================

    def cambiar_modo_rotacion(self):

        # ----------------------------------------------------
        # TODO EL DOCUMENTO
        # ----------------------------------------------------

        if self.rotar_todo.get():

            self.boton_anterior.config(
                state=tk.DISABLED
            )

            self.boton_siguiente.config(
                state=tk.DISABLED
            )

            self.label_pagina.config(
                text=(
                    f"Todo el documento "
                    f"({self.total_paginas} páginas)"
                )
            )

            self.label_rotacion.config(
                text=self.obtener_texto_rotacion_global()
            )

        # ----------------------------------------------------
        # PÁGINA POR PÁGINA
        # ----------------------------------------------------

        else:

            self.actualizar_estado()

            self.actualizar_navegacion()

            self.actualizar_preview()

    # ========================================================
    # TEXTO ROTACIÓN GLOBAL
    # ========================================================

    def obtener_texto_rotacion_global(self):

        rotaciones = [
            self.rotaciones.get(
                pagina,
                0
            )
            for pagina in range(
                self.total_paginas
            )
        ]

        if not rotaciones:

            return (
                "Rotación de todo el documento: 0°"
            )

        primera = rotaciones[0]

        if all(
            rotacion == primera
            for rotacion in rotaciones
        ):

            return (
                "Rotación de todo el documento: "
                f"{primera}°"
            )

        return (
            "Rotación de todo el documento: "
            "varía por página"
        )

    # ========================================================
    # MOSTRAR PÁGINA
    # ========================================================

    def mostrar_pagina(
        self,
        indice
    ):

        if indice < 0:

            return

        if indice >= self.total_paginas:

            return

        self.pagina_actual = indice

        self.actualizar_estado()

        self.actualizar_preview()

        self.actualizar_navegacion()

    # ========================================================
    # PREVISUALIZACIÓN
    # ========================================================

    def actualizar_preview(self):

        if not PREVIEW_DISPONIBLE:

            self.preview.config(
                text=(
                    "La vista previa requiere:\n\n"
                    "pip install pymupdf pillow"
                ),
                image=""
            )

            return

        try:

            # -----------------------------------------------
            # CERRAR PREVIEW ANTERIOR
            # -----------------------------------------------

            if self.documento_preview:

                self.documento_preview.close()

                self.documento_preview = None

            # -----------------------------------------------
            # ABRIR PDF
            # -----------------------------------------------

            self.documento_preview = fitz.open(
                self.archivo
            )

            pagina = (
                self.documento_preview.load_page(
                    self.pagina_actual
                )
            )

            # -----------------------------------------------
            # RENDER
            # -----------------------------------------------

            matriz = fitz.Matrix(
                1.2,
                1.2
            )

            pix = pagina.get_pixmap(
                matrix=matriz,
                alpha=False
            )

            imagen = Image.frombytes(
                "RGB",
                [pix.width, pix.height],
                pix.samples
            )

            # -----------------------------------------------
            # ROTACIÓN VISUAL
            # -----------------------------------------------

            rotacion = self.rotaciones.get(
                self.pagina_actual,
                0
            )

            if rotacion:

                imagen = imagen.rotate(
                    -rotacion,
                    expand=True
                )

            # -----------------------------------------------
            # REDIMENSIONAR
            # -----------------------------------------------

            max_ancho = 650
            max_alto = 285

            imagen.thumbnail(
                (
                    max_ancho,
                    max_alto
                ),
                Image.LANCZOS
            )

            # -----------------------------------------------
            # TK IMAGE
            # -----------------------------------------------

            self.imagen_preview = ImageTk.PhotoImage(
                imagen
            )

            self.preview.config(
                image=self.imagen_preview,
                text=""
            )

        except Exception as e:

            self.preview.config(
                image="",
                text=(
                    "No se pudo cargar la vista previa.\n\n"
                    f"{e}"
                )
            )

    # ========================================================
    # ESTADO
    # ========================================================

    def actualizar_estado(self):

        # ----------------------------------------------------
        # TODO EL DOCUMENTO
        # ----------------------------------------------------

        if self.rotar_todo.get():

            self.label_pagina.config(
                text=(
                    f"Todo el documento "
                    f"({self.total_paginas} páginas)"
                )
            )

            self.label_rotacion.config(
                text=self.obtener_texto_rotacion_global()
            )

            return

        # ----------------------------------------------------
        # PÁGINA ACTUAL
        # ----------------------------------------------------

        rotacion = self.rotaciones.get(
            self.pagina_actual,
            0
        )

        self.label_pagina.config(
            text=(
                f"Página {self.pagina_actual + 1} "
                f"de {self.total_paginas}"
            )
        )

        self.label_rotacion.config(
            text=f"Rotación: {rotacion}°"
        )

    # ========================================================
    # NAVEGACIÓN
    # ========================================================

    def pagina_anterior(self):

        if self.rotar_todo.get():

            return

        if self.pagina_actual > 0:

            self.mostrar_pagina(
                self.pagina_actual - 1
            )

    def pagina_siguiente(self):

        if self.rotar_todo.get():

            return

        if (
            self.pagina_actual
            < self.total_paginas - 1
        ):

            self.mostrar_pagina(
                self.pagina_actual + 1
            )

    def actualizar_navegacion(self):

        # ----------------------------------------------------
        # TODO EL DOCUMENTO
        # ----------------------------------------------------

        if self.rotar_todo.get():

            self.boton_anterior.config(
                state=tk.DISABLED
            )

            self.boton_siguiente.config(
                state=tk.DISABLED
            )

            return

        # ----------------------------------------------------
        # PÁGINA POR PÁGINA
        # ----------------------------------------------------

        if self.pagina_actual == 0:

            self.boton_anterior.config(
                state=tk.DISABLED
            )

        else:

            self.boton_anterior.config(
                state=tk.NORMAL
            )

        if (
            self.pagina_actual
            == self.total_paginas - 1
        ):

            self.boton_siguiente.config(
                state=tk.DISABLED
            )

        else:

            self.boton_siguiente.config(
                state=tk.NORMAL
            )

    # ========================================================
    # ROTAR
    # ========================================================

    def rotar_izquierda(self):

        self.aplicar_rotacion(
            -90
        )

    def rotar_derecha(self):

        self.aplicar_rotacion(
            90
        )

    def aplicar_rotacion(
        self,
        cantidad
    ):

        # ----------------------------------------------------
        # TODO EL DOCUMENTO
        # ----------------------------------------------------

        if self.rotar_todo.get():

            indices = range(
                self.total_paginas
            )

        # ----------------------------------------------------
        # SOLO PÁGINA ACTUAL
        # ----------------------------------------------------

        else:

            indices = [
                self.pagina_actual
            ]

        # ----------------------------------------------------
        # APLICAR ROTACIÓN
        # ----------------------------------------------------

        for pagina in indices:

            actual = self.rotaciones.get(
                pagina,
                0
            )

            nuevo = (
                actual + cantidad
            ) % 360

            if nuevo == 0:

                self.rotaciones.pop(
                    pagina,
                    None
                )

            else:

                self.rotaciones[
                    pagina
                ] = nuevo

        # ----------------------------------------------------
        # ACTUALIZAR INTERFAZ
        # ----------------------------------------------------

        self.actualizar_estado()

        self.actualizar_preview()

    # ========================================================
    # GUARDAR PDF ROTADO
    # ========================================================

    def guardar(self):

        writer = None

        try:

            # -----------------------------------------------
            # ¿HAY CAMBIOS?
            # -----------------------------------------------

            if not self.rotaciones:

                messagebox.showwarning(
                    "Sin cambios",
                    "No has realizado ninguna rotación.",
                    parent=self.ventana
                )

                return

            # -----------------------------------------------
            # NOMBRE BASE
            # -----------------------------------------------

            nombre_base = os.path.splitext(
                os.path.basename(
                    self.archivo
                )
            )[0]

            # -----------------------------------------------
            # SELECCIONAR DESTINO
            # -----------------------------------------------

            archivo_salida = filedialog.asksaveasfilename(
                parent=self.ventana,
                title="Guardar PDF rotado",
                defaultextension=".pdf",
                filetypes=[
                    ("Archivo PDF", "*.pdf")
                ],
                initialfile=(
                    f"{nombre_base}_rotado.pdf"
                )
            )

            if not archivo_salida:

                return

            # -----------------------------------------------
            # EVITAR SOBREESCRIBIR ORIGINAL
            # -----------------------------------------------

            origen = os.path.normcase(
                os.path.abspath(
                    self.archivo
                )
            )

            destino = os.path.normcase(
                os.path.abspath(
                    archivo_salida
                )
            )

            if origen == destino:

                messagebox.showwarning(
                    "Archivo no válido",
                    (
                        "No puedes guardar el PDF rotado "
                        "sobre el mismo archivo original."
                    ),
                    parent=self.ventana
                )

                return

            # -----------------------------------------------
            # CREAR PDF
            # -----------------------------------------------

            writer = PdfWriter()

            for indice, page in enumerate(
                self.reader.pages
            ):

                rotacion = self.rotaciones.get(
                    indice,
                    0
                )

                if rotacion:

                    page.rotate(
                        rotacion
                    )

                writer.add_page(
                    page
                )

            # -----------------------------------------------
            # ESCRIBIR
            # -----------------------------------------------

            with open(
                archivo_salida,
                "wb"
            ) as salida:

                writer.write(
                    salida
                )

            # -----------------------------------------------
            # CERRAR PREVIEW ANTES DE CERRAR EDITOR
            # -----------------------------------------------

            self.cerrar()

            # -----------------------------------------------
            # CONFIRMACIÓN
            # -----------------------------------------------

            messagebox.showinfo(
                "Proceso terminado",
                (
                    "PDF rotado correctamente.\n\n"
                    f"{archivo_salida}"
                ),
                parent=self.parent
            )

        except Exception as e:

            messagebox.showerror(
                "Error",
                (
                    "No se pudo guardar el PDF.\n\n"
                    f"Detalle:\n{e}"
                ),
                parent=self.ventana
            )

        finally:

            if writer is not None:

                try:

                    writer.close()

                except Exception:

                    pass

    # ========================================================
    # CERRAR
    # ========================================================

    def cerrar(self):

        try:

            if self.documento_preview:

                self.documento_preview.close()

                self.documento_preview = None

        except Exception:

            pass

        self.ventana.destroy()


# ============================================================
# ABRIR EDITOR DE ROTACIÓN
# ============================================================

def rotar_pdf():

    archivos = lista.curselection()

    # --------------------------------------------------------
    # NO HAY PDF SELECCIONADO
    # --------------------------------------------------------

    if not archivos:

        messagebox.showwarning(
            "Selecciona un PDF",
            (
                "Primero selecciona un PDF en la lista "
                "y después pulsa 'Rotar PDF'."
            )
        )

        return

    # --------------------------------------------------------
    # TOMAR PDF SELECCIONADO
    # --------------------------------------------------------

    indice = archivos[0]

    archivo = lista.get(
        indice
    )

    # --------------------------------------------------------
    # ABRIR EDITOR
    # --------------------------------------------------------

    EditorRotacion(
        ventana,
        archivo
    )


# ============================================================
# DIVISIÓN DE PDF EN DOS ARCHIVOS
# ============================================================

def dividir_pdf_en_dos(archivo_origen, pagina_corte, carpeta_destino):
    """Divide el PDF después de pagina_corte (numeración desde 1).

    Conserva todas las páginas: [1, corte] y [corte + 1, total].
    No modifica el original ni sobrescribe otros PDFs existentes.
    Devuelve las rutas absolutas de los dos archivos generados.
    """
    import shutil
    import tempfile

    origen = os.path.realpath(os.path.abspath(os.fspath(archivo_origen)))
    destino = os.path.realpath(os.path.abspath(os.fspath(carpeta_destino)))

    if not os.path.isfile(origen):
        raise FileNotFoundError(f"No existe el PDF de origen:\n{origen}")
    if not os.path.isdir(destino):
        raise NotADirectoryError(f"No existe la carpeta de destino:\n{destino}")

    texto_corte = str(pagina_corte).strip()
    if not texto_corte.isascii() or not texto_corte.isdecimal():
        raise ValueError("La página de corte debe ser un número entero positivo.")
    try:
        corte = int(texto_corte)
    except ValueError as exc:
        raise ValueError("Indica un número entero de página válido.") from exc

    nombre_base = os.path.splitext(os.path.basename(origen))[0]
    temporales = []
    creados = []
    escritores = []

    try:
        # Se mantiene abierto el original hasta terminar de construir las partes.
        with open(origen, "rb") as entrada:
            reader = PdfReader(entrada)
            if reader.is_encrypted:
                try:
                    desbloqueado = reader.decrypt("")
                except Exception as exc:
                    raise ValueError(
                        "El PDF está cifrado. Primero desbloquéalo para dividirlo."
                    ) from exc
                if not desbloqueado:
                    raise ValueError(
                        "El PDF está protegido con contraseña. "
                        "Primero desbloquéalo para dividirlo."
                    )

            total = len(reader.pages)
            if total < 2:
                raise ValueError("El PDF debe tener al menos dos páginas.")
            if not 1 <= corte < total:
                raise ValueError(
                    f"El corte debe estar entre la página 1 y la {total - 1}. "
                    f"Este PDF tiene {total} páginas."
                )

            primera = PdfWriter()
            segunda = PdfWriter()
            escritores.extend((primera, segunda))

            for indice, pagina in enumerate(reader.pages):
                if indice < corte:
                    primera.add_page(pagina)
                else:
                    segunda.add_page(pagina)

            # Preparar ambos PDFs en temporales antes de publicar alguno.
            for escritor in (primera, segunda):
                fd, temporal = tempfile.mkstemp(
                    prefix=".__dividir_pdf_", suffix=".pdf", dir=destino
                )
                temporales.append(temporal)
                with os.fdopen(fd, "wb") as salida:
                    escritor.write(salida)

        # Confirmar que ambos archivos temporales son PDFs legibles y completos.
        for temporal, paginas_esperadas in zip(
            temporales, (corte, total - corte)
        ):
            comprobacion = PdfReader(temporal)
            if len(comprobacion.pages) != paginas_esperadas:
                raise RuntimeError(
                    "La comprobación de páginas falló; no se guardó ninguna parte."
                )

        # Elegir dos nombres libres que pertenezcan al mismo grupo.
        # No sobrescribe archivos anteriores aunque repitas el proceso.
        for numero in range(1, 100001):
            sufijo = "" if numero == 1 else f"_{numero}"
            salida_1 = os.path.join(
                destino, f"{nombre_base}_parte_1{sufijo}.pdf"
            )
            salida_2 = os.path.join(
                destino, f"{nombre_base}_parte_2{sufijo}.pdf"
            )
            if not os.path.exists(salida_1) and not os.path.exists(salida_2):
                break
        else:
            raise FileExistsError("No se encontró un nombre disponible para las partes.")

        # 'xb' garantiza que nunca se sobrescriba un archivo preexistente.
        # Si falla el segundo guardado, se borran las salidas creadas por
        # esta operación, sin tocar archivos anteriores ni el original.
        for temporal, salida in zip(temporales, (salida_1, salida_2)):
            with open(salida, "xb") as nuevo:
                creados.append(salida)
                with open(temporal, "rb") as preparado:
                    shutil.copyfileobj(preparado, nuevo, length=1024 * 1024)

        return salida_1, salida_2

    except Exception:
        for archivo in creados:
            try:
                os.remove(archivo)
            except OSError:
                pass
        raise
    finally:
        for escritor in escritores:
            try:
                escritor.close()
            except Exception:
                pass
        for temporal in temporales:
            try:
                os.remove(temporal)
            except OSError:
                pass


class EditorDivision:
    """Ventana para seleccionar el punto de corte y guardar las dos partes."""

    def __init__(self, parent, archivo):
        self.parent = parent
        self.archivo = archivo
        self.documento_preview = None
        self.imagenes_preview = []
        self.actualizando = False
        self.total_paginas = 0
        self.carpeta_salida = os.path.dirname(os.path.abspath(archivo))

        try:
            with open(archivo, "rb") as entrada:
                reader = PdfReader(entrada)
                if reader.is_encrypted and not reader.decrypt(""):
                    raise ValueError(
                        "El PDF está protegido con contraseña. "
                        "Primero desbloquéalo para dividirlo."
                    )
                self.total_paginas = len(reader.pages)
            if self.total_paginas < 2:
                raise ValueError("Se necesitan al menos dos páginas para dividir.")
        except Exception as exc:
            messagebox.showerror(
                "No se puede dividir", f"No se pudo abrir el PDF.\n\n{exc}",
                parent=parent
            )
            return

        self.ventana = tk.Toplevel(parent)
        self.ventana.title(f"Dividir PDF - {os.path.basename(archivo)}")
        self.ventana.geometry("850x730")
        self.ventana.minsize(720, 650)
        self.ventana.transient(parent)
        self.ventana.protocol("WM_DELETE_WINDOW", self.cerrar)

        self.pagina_corte = tk.StringVar(
            master=self.ventana, value=str(max(1, self.total_paginas // 2))
        )
        self.ruta_destino = tk.StringVar(
            master=self.ventana, value=self.carpeta_salida
        )
        self._crear_interfaz()

        if PREVIEW_DISPONIBLE:
            try:
                self.documento_preview = fitz.open(archivo)
                if self.documento_preview.needs_pass:
                    if not self.documento_preview.authenticate(""):
                        self.documento_preview.close()
                        self.documento_preview = None
            except Exception:
                self.documento_preview = None

        self.pagina_corte.trace_add("write", self._cambio_pagina)
        self._actualizar_corte()
        self.ventana.grab_set()

    def _crear_interfaz(self):
        tk.Label(
            self.ventana, text="Dividir PDF en dos partes",
            font=("Arial", 20, "bold")
        ).pack(pady=(14, 4))
        tk.Label(
            self.ventana,
            text=f"{os.path.basename(self.archivo)}  ·  "
                 f"{self.total_paginas} páginas",
            font=("Arial", 11)
        ).pack(pady=(0, 12))

        frame_corte = tk.LabelFrame(
            self.ventana, text="1. Elige después de qué página cortar",
            font=("Arial", 11, "bold"), padx=12, pady=10
        )
        frame_corte.pack(fill=tk.X, padx=20)

        fila = tk.Frame(frame_corte)
        fila.pack()
        tk.Label(
            fila, text="Cortar después de la página:", font=("Arial", 11)
        ).pack(side=tk.LEFT, padx=(0, 10))
        self.selector_pagina = tk.Spinbox(
            fila, from_=1, to=self.total_paginas - 1,
            textvariable=self.pagina_corte, width=8,
            font=("Arial", 13, "bold"), justify=tk.CENTER,
            command=self._actualizar_corte
        )
        self.selector_pagina.pack(side=tk.LEFT)
        tk.Label(
            fila, text=f"(entre 1 y {self.total_paginas - 1})",
            font=("Arial", 10)
        ).pack(side=tk.LEFT, padx=10)

        self.escala = tk.Scale(
            frame_corte, from_=1, to=self.total_paginas - 1,
            orient=tk.HORIZONTAL, showvalue=False,
            resolution=1, length=540, command=self._cambio_escala
        )
        self.escala.pack(fill=tk.X, pady=(7, 0))

        self.resumen = tk.Label(
            frame_corte, font=("Arial", 11, "bold"), justify=tk.CENTER
        )
        self.resumen.pack(pady=(8, 0))
        tk.Label(
            frame_corte,
            text="La página indicada será la última de la parte 1. "
                 "Todas las demás irán a la parte 2.",
            font=("Arial", 9)
        ).pack(pady=(5, 0))

        vista = tk.LabelFrame(
            self.ventana, text="Vista previa del punto de corte",
            font=("Arial", 11, "bold"), padx=10, pady=6
        )
        vista.pack(fill=tk.BOTH, expand=True, padx=20, pady=12)
        panel = tk.Frame(vista)
        panel.pack(fill=tk.BOTH, expand=True)
        self.previews = []
        for lado in ("Última página · Parte 1", "Primera página · Parte 2"):
            columna = tk.Frame(panel)
            columna.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
            tk.Label(
                columna, text=lado, font=("Arial", 10, "bold")
            ).pack()
            etiqueta = tk.Label(
                columna, text="Cargando...", relief=tk.GROOVE,
                font=("Arial", 10), width=32, height=12
            )
            etiqueta.pack(fill=tk.BOTH, expand=True, pady=(5, 0))
            self.previews.append(etiqueta)

        destino_frame = tk.LabelFrame(
            self.ventana, text="2. Carpeta donde se guardarán ambos PDFs",
            font=("Arial", 11, "bold"), padx=10, pady=10
        )
        destino_frame.pack(fill=tk.X, padx=20, pady=(0, 12))
        tk.Entry(
            destino_frame, textvariable=self.ruta_destino,
            font=("Arial", 10)
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Button(
            destino_frame, text="Examinar...", command=self.elegir_destino,
            cursor="hand2"
        ).pack(side=tk.RIGHT)

        botones = tk.Frame(self.ventana)
        botones.pack(pady=(0, 15))
        self.boton_guardar = tk.Button(
            botones, text="Guardar ambas partes",
            font=("Arial", 11, "bold"), width=23,
            height=2, command=self.guardar, cursor="hand2"
        )
        self.boton_guardar.pack(side=tk.LEFT, padx=7)
        tk.Button(
            botones, text="Cancelar", width=13,
            height=2, command=self.cerrar, cursor="hand2"
        ).pack(side=tk.LEFT, padx=7)

    def _cambio_escala(self, valor):
        if self.actualizando:
            return
        nuevo = str(int(float(valor)))
        if self.pagina_corte.get() != nuevo:
            self.pagina_corte.set(nuevo)

    def _cambio_pagina(self, *_):
        self._actualizar_corte()

    def _actualizar_corte(self):
        try:
            corte = int(self.pagina_corte.get())
        except (TypeError, ValueError, tk.TclError):
            self.resumen.config(text="Escribe un número de página válido.")
            return
        if not 1 <= corte < self.total_paginas:
            self.resumen.config(
                text=f"Elige una página entre 1 y {self.total_paginas - 1}."
            )
            return

        self.actualizando = True
        try:
            if int(self.escala.get()) != corte:
                self.escala.set(corte)
        finally:
            self.actualizando = False

        self.resumen.config(
            text=f"Parte 1: páginas 1–{corte} ({corte} páginas)    |    "
                 f"Parte 2: páginas {corte + 1}–{self.total_paginas} "
                 f"({self.total_paginas - corte} páginas)"
        )
        self._actualizar_previews(corte)

    def _actualizar_previews(self, corte):
        self.imagenes_preview = []
        if self.documento_preview is None:
            texto = (
                "Vista previa no disponible.\n\n"
                "Para activarla instala:\npip install pymupdf pillow"
            )
            for etiqueta in self.previews:
                etiqueta.config(image="", text=texto)
            return

        for indice, etiqueta in zip((corte - 1, corte), self.previews):
            try:
                pagina = self.documento_preview.load_page(indice)
                matriz = fitz.Matrix(0.85, 0.85)
                pix = pagina.get_pixmap(matrix=matriz, alpha=False)
                imagen = Image.frombytes(
                    "RGB", (pix.width, pix.height), pix.samples
                )
                imagen.thumbnail((315, 225), Image.LANCZOS)
                imagen_tk = ImageTk.PhotoImage(imagen)
                self.imagenes_preview.append(imagen_tk)
                etiqueta.config(image=imagen_tk, text="")
            except Exception as exc:
                etiqueta.config(
                    image="", text=f"No se pudo visualizar esta página.\n{exc}"
                )

    def elegir_destino(self):
        carpeta_actual = self.ruta_destino.get().strip()
        carpeta = filedialog.askdirectory(
            parent=self.ventana,
            title="Elige dónde guardar ambas partes",
            initialdir=(carpeta_actual if os.path.isdir(carpeta_actual)
                        else os.path.dirname(self.archivo))
        )
        if carpeta:
            self.ruta_destino.set(carpeta)

    def guardar(self):
        try:
            corte = int(self.pagina_corte.get())
        except (TypeError, ValueError, tk.TclError):
            messagebox.showwarning(
                "Página inválida", "Escribe un número de página válido.",
                parent=self.ventana
            )
            return
        if not 1 <= corte < self.total_paginas:
            messagebox.showwarning(
                "Página inválida",
                f"El corte debe estar entre 1 y {self.total_paginas - 1}.",
                parent=self.ventana
            )
            return

        carpeta = self.ruta_destino.get().strip().strip('"')
        if not os.path.isdir(carpeta):
            messagebox.showwarning(
                "Carpeta inválida", "Selecciona una carpeta que exista.",
                parent=self.ventana
            )
            return

        self.boton_guardar.config(state=tk.DISABLED)
        self.ventana.config(cursor="watch")
        self.ventana.update_idletasks()
        try:
            ruta_1, ruta_2 = dividir_pdf_en_dos(self.archivo, corte, carpeta)
        except Exception as exc:
            messagebox.showerror(
                "Error al dividir", "No se pudieron guardar ambos PDFs.\n\n"
                f"Detalle:\n{exc}", parent=self.ventana
            )
        else:
            self.cerrar()
            messagebox.showinfo(
                "División terminada",
                "Se guardaron las DOS partes del PDF correctamente:\n\n"
                f"Parte 1 ({corte} páginas):\n{ruta_1}\n\n"
                f"Parte 2 ({self.total_paginas - corte} páginas):\n{ruta_2}\n\n"
                "El PDF original no fue modificado.",
                parent=self.parent
            )
        finally:
            if self.ventana.winfo_exists():
                self.ventana.config(cursor="")
                self.boton_guardar.config(state=tk.NORMAL)

    def cerrar(self):
        if self.documento_preview is not None:
            try:
                self.documento_preview.close()
            except Exception:
                pass
            self.documento_preview = None
        self.imagenes_preview = []
        self.ventana.destroy()


def abrir_divisor_pdf():
    seleccion = lista.curselection()
    if not seleccion:
        messagebox.showwarning(
            "Selecciona un PDF",
            "Selecciona un PDF de la lista y pulsa 'Dividir PDF'.",
            parent=ventana
        )
        return
    EditorDivision(ventana, lista.get(seleccion[0]))


# ============================================================
# INTERFAZ PRINCIPAL
# ============================================================

def iniciar_aplicacion():
    global ventana, lista

    if DRAG_DROP_DISPONIBLE:

        ventana = TkinterDnD.Tk()

    else:

        ventana = tk.Tk()

    ventana.title(
        "Editor de PDFs - Unir, dividir y rotar"
    )

    ventana.geometry(
        "900x580"
    )

    ventana.minsize(
        750,
        500
    )

    ventana.resizable(
        True,
        True
    )


    # ============================================================
    # ENCABEZADO
    # ============================================================

    tk.Label(
        ventana,
        text="Unir, dividir y rotar PDFs",
        font=("Arial", 20, "bold")
    ).pack(
        pady=(15, 5)
    )

    tk.Label(
        ventana,
        text=(
            "Selecciona PDFs o arrástralos desde el Explorador. "
            "Para dividir o rotar, selecciona un PDF de la lista."
        ),
        font=("Arial", 11)
    ).pack(
        pady=5
    )


    # ============================================================
    # LISTA
    # ============================================================

    frame_lista = tk.Frame(
        ventana
    )

    frame_lista.pack(
        padx=20,
        pady=10,
        fill=tk.BOTH,
        expand=True
    )

    lista = tk.Listbox(
        frame_lista,
        width=100,
        height=15,
        selectmode=tk.SINGLE,
        font=("Arial", 10)
    )

    lista.pack(
        side=tk.LEFT,
        fill=tk.BOTH,
        expand=True
    )

    scroll_lista = tk.Scrollbar(
        frame_lista,
        orient=tk.VERTICAL,
        command=lista.yview
    )

    scroll_lista.pack(
        side=tk.RIGHT,
        fill=tk.Y
    )

    lista.config(
        yscrollcommand=scroll_lista.set
    )


    # ============================================================
    # DRAG & DROP
    # ============================================================

    if DRAG_DROP_DISPONIBLE:

        lista.drop_target_register(
            DND_FILES
        )

        lista.dnd_bind(
            "<<Drop>>",
            archivos_soltar
        )

    else:

        tk.Label(
            ventana,
            text=(
                "Para activar arrastrar y soltar instala:\n"
                "pip install tkinterdnd2"
            ),
            font=("Arial", 9)
        ).pack(
            pady=2
        )


    # ============================================================
    # BOTONES (DOS FILAS, VISIBLES INCLUSO EN VENTANAS PEQUEÑAS)
    # ============================================================

    frame_botones = tk.Frame(ventana)
    frame_botones.pack(pady=(7, 6))

    fila_principal = tk.Frame(frame_botones)
    fila_principal.pack()

    tk.Button(
        fila_principal,
        text="Seleccionar PDFs",
        command=seleccionar_pdfs,
        width=20,
        height=2,
        cursor="hand2"
    ).pack(side=tk.LEFT, padx=5)

    tk.Button(
        fila_principal,
        text="Unir y guardar",
        command=guardar_pdf,
        width=20,
        height=2,
        cursor="hand2"
    ).pack(side=tk.LEFT, padx=5)

    tk.Button(
        fila_principal,
        text="⟳  Rotar PDF",
        command=rotar_pdf,
        width=16,
        height=2,
        cursor="hand2"
    ).pack(side=tk.LEFT, padx=5)

    fila_secundaria = tk.Frame(frame_botones)
    fila_secundaria.pack(pady=(6, 0))

    tk.Button(
        fila_secundaria,
        text="✂  Dividir PDF",
        command=abrir_divisor_pdf,
        width=20,
        height=2,
        cursor="hand2"
    ).pack(side=tk.LEFT, padx=5)

    tk.Button(
        fila_secundaria,
        text="Salir",
        command=ventana.destroy,
        width=12,
        height=2,
        cursor="hand2"
    ).pack(side=tk.LEFT, padx=5)


    # ============================================================
    # PIE
    # ============================================================

    tk.Label(
        ventana,
        text=(
            "Unir: todos los PDFs de la lista  |  Dividir o rotar: PDF seleccionado"
        ),
        font=("Arial", 9)
    ).pack(
        pady=(0, 10)
    )


    # ============================================================
    # INICIAR
    # ============================================================

    ventana.mainloop()

if __name__ == "__main__":
    iniciar_aplicacion()
