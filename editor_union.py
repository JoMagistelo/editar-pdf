"""Edición no destructiva y exportación de una unión de PDFs."""
from contextlib import ExitStack
from dataclasses import dataclass, replace
from itertools import groupby
from pathlib import Path
import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pypdf import PdfReader, PdfWriter

try:
    import pymupdf
    from PIL import Image, ImageTk
except ImportError:
    pymupdf = None


@dataclass(frozen=True)
class Pagina:
    archivo: str
    indice: int
    giro: int = 0


class HistorialPaginas:
    """Cada modificación conserva orden, giros y selección anterior."""

    def __init__(self, paginas):
        self.paginas = tuple(paginas)
        self.indice = 0 if self.paginas else -1
        self.anteriores = []
        self.posteriores = []

    def seleccionar(self, indice):
        if 0 <= indice < len(self.paginas):
            self.indice = indice

    def _cambiar(self, paginas, indice):
        paginas = tuple(paginas)
        if paginas == self.paginas:
            return
        self.anteriores.append((self.paginas, self.indice))
        self.posteriores.clear()
        self.paginas, self.indice = paginas, indice

    def quitar(self):
        if self.indice < 0:
            return
        paginas = list(self.paginas)
        paginas.pop(self.indice)
        self._cambiar(paginas, min(self.indice, len(paginas) - 1))

    def rotar(self, grados):
        if grados % 90:
            raise ValueError("El giro debe ser múltiplo de 90 grados.")
        if self.indice < 0:
            return
        paginas = list(self.paginas)
        pagina = paginas[self.indice]
        paginas[self.indice] = replace(pagina, giro=(pagina.giro + grados) % 360)
        self._cambiar(paginas, self.indice)

    def mover(self, destino):
        if self.indice < 0 or not 0 <= destino < len(self.paginas):
            return
        paginas = list(self.paginas)
        pagina = paginas.pop(self.indice)
        paginas.insert(destino, pagina)
        self._cambiar(paginas, destino)

    def deshacer(self):
        if self.anteriores:
            self.posteriores.append((self.paginas, self.indice))
            self.paginas, self.indice = self.anteriores.pop()

    def rehacer(self):
        if self.posteriores:
            self.anteriores.append((self.paginas, self.indice))
            self.paginas, self.indice = self.posteriores.pop()


def _firma(archivo):
    estado = os.stat(archivo)
    return estado.st_size, estado.st_mtime_ns, estado.st_ino


def _lector(entrada):
    lector = PdfReader(entrada)
    if lector.is_encrypted and not lector.decrypt(""):
        raise ValueError("El PDF está protegido con contraseña. Desbloquéalo primero.")
    return lector


def cargar_paginas(archivos):
    """Validar todos los originales antes de abrir la sesión de edición."""
    paginas, firmas = [], {}
    for archivo in archivos:
        archivo = str(Path(archivo).resolve())
        if archivo in firmas:
            continue
        firma = _firma(archivo)
        try:
            with open(archivo, "rb") as entrada:
                lector = _lector(entrada)
                total = len(lector.pages)
                if not total:
                    raise ValueError("No contiene páginas.")
        except Exception as exc:
            raise ValueError(f"{Path(archivo).name}: {exc}") from exc
        if _firma(archivo) != firma:
            raise ValueError(f"El archivo cambió durante la lectura: {archivo}")
        firmas[archivo] = firma
        paginas.extend(Pagina(archivo, i) for i in range(total))
    return paginas, firmas


def _validar_originales(firmas):
    for archivo, firma in firmas.items():
        if _firma(archivo) != firma:
            raise ValueError(f"El PDF de origen cambió: {archivo}. Vuelve a cargarlo.")


def _validar_destino(destino, originales):
    destino_real = os.path.normcase(os.path.realpath(destino))
    for archivo in originales:
        if destino_real == os.path.normcase(os.path.realpath(archivo)):
            raise ValueError("No puedes guardar encima de un PDF original.")
        if os.path.exists(destino) and os.path.samefile(destino, archivo):
            raise ValueError("El destino corresponde a un PDF original.")


def exportar_union(paginas, firmas, destino):
    """Guardar exclusivamente las páginas seleccionadas, sin rasterizarlas.

    Se escribe y verifica un temporal vecino al destino antes de publicarlo.
    También se protege a los originales excluidos por el usuario.
    """
    if not paginas:
        raise ValueError("No quedan páginas para guardar.")
    destino = os.path.abspath(destino)
    _validar_destino(destino, firmas)
    _validar_originales(firmas)
    temporal = None
    escritor = PdfWriter()
    try:
        with ExitStack() as pila:
            lectores = {}
            # Abrir sólo los documentos que aportan páginas.
            for archivo, grupo in groupby(paginas, key=lambda p: p.archivo):
                lote = list(grupo)
                if archivo not in firmas:
                    raise ValueError("La página no pertenece a esta sesión.")
                if archivo not in lectores:
                    entrada = pila.enter_context(open(archivo, "rb"))
                    lectores[archivo] = _lector(entrada)
                lector = lectores[archivo]
                inicio = len(escritor.pages)
                # append conserva las páginas PDF, anotaciones y marcadores
                # importables (no se usan las imágenes de la vista previa).
                escritor.append(lector, pages=[p.indice for p in lote])
                for desplazamiento, pagina in enumerate(lote):
                    if pagina.giro:
                        escritor.pages[inicio + desplazamiento].rotate(pagina.giro)

            fd, temporal = tempfile.mkstemp(
                prefix=".__union_", suffix=".pdf", dir=os.path.dirname(destino)
            )
            with os.fdopen(fd, "wb") as salida:
                escritor.write(salida)

        with open(temporal, "rb") as entrada:
            if len(PdfReader(entrada).pages) != len(paginas):
                raise RuntimeError("La comprobación del PDF unido falló.")
        _validar_originales(firmas)
        _validar_destino(destino, firmas)
        os.replace(temporal, destino)
        temporal = None
    finally:
        try:
            escritor.close()
        finally:
            if temporal is not None:
                try:
                    os.remove(temporal)
                except OSError:
                    pass


def renderizar_pagina(pagina, ancho, alto):
    """Render acotado en memoria, respetando la rotación original y adicional."""
    if pymupdf is None:
        raise RuntimeError("Instala pymupdf y pillow para ver las páginas.")
    with pymupdf.open(pagina.archivo) as documento:
        if documento.needs_pass and not documento.authenticate(""):
            raise ValueError("PDF protegido con contraseña.")
        hoja = documento.load_page(pagina.indice)
        rect = hoja.rect
        w, h = rect.width, rect.height
        if pagina.giro % 180:
            w, h = h, w
        escala = min(ancho / max(w, 1), alto / max(h, 1), 3.0)
        matriz = pymupdf.Matrix(escala, escala).prerotate(pagina.giro)
        pix = hoja.get_pixmap(matrix=matriz, colorspace=pymupdf.csRGB, alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


class EditorUnion:
    MINIATURAS = 5

    def __init__(self, parent, archivos):
        self.parent = parent
        try:
            paginas, self.firmas = cargar_paginas(archivos)
            if not paginas:
                raise ValueError("No hay páginas para unir.")
        except Exception as exc:
            messagebox.showerror("No se puede unir", str(exc), parent=parent)
            return
        self.modelo = HistorialPaginas(paginas)
        self.total_original = len(paginas)
        self.ventana = tk.Toplevel(parent)
        self.ventana.title("Unir PDF · Editor de páginas")
        self.ventana.geometry("1050x780")
        self.ventana.minsize(800, 620)
        self.ventana.transient(parent)
        self.ventana.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.imagen = None
        self.miniaturas = []
        self._bloque_miniaturas = None
        self._arrastre = None
        self._resize_job = None
        self._crear_interfaz()
        self._actualizar()
        self.ventana.grab_set()

    def _boton(self, padre, texto, accion):
        boton = ttk.Button(padre, text=texto, command=accion)
        boton.pack(side=tk.LEFT, padx=3, pady=3)
        return boton

    def _crear_interfaz(self):
        cabecera = ttk.Frame(self.ventana, padding=(12, 8))
        cabecera.pack(fill=tk.X)
        ttk.Label(cabecera, text="Unir y editar páginas",
                  font=("Arial", 19, "bold")).pack(anchor=tk.W)
        self.resumen = ttk.Label(cabecera)
        self.resumen.pack(anchor=tk.W)
        barra = ttk.Frame(self.ventana, padding=(8, 0))
        barra.pack(fill=tk.X)
        self.b_deshacer = self._boton(barra, "↶ Deshacer", self.deshacer)
        self.b_rehacer = self._boton(barra, "↷ Rehacer", self.rehacer)
        self.b_izq = self._boton(barra, "⟲ Girar 90°", lambda: self.rotar(-90))
        self.b_der = self._boton(barra, "⟳ Girar 90°", lambda: self.rotar(90))
        self.b_quitar = self._boton(barra, "Eliminar página", self.quitar)
        self.b_arriba = self._boton(barra, "↑ Subir", lambda: self.mover(-1))
        self.b_abajo = self._boton(barra, "↓ Bajar", lambda: self.mover(1))

        pie = ttk.Frame(self.ventana, padding=10)
        pie.pack(side=tk.BOTTOM, fill=tk.X)
        self.b_guardar = ttk.Button(pie, text="Guardar PDF unido", command=self.guardar)
        self.b_guardar.pack(side=tk.RIGHT, padx=5)
        ttk.Button(pie, text="Cancelar", command=self.cerrar).pack(side=tk.RIGHT)
        ttk.Label(pie, text="Ctrl+Z / Ctrl+Y · Supr elimina · Arrastra para ordenar").pack(side=tk.LEFT)

        cuerpo = ttk.Panedwindow(self.ventana, orient=tk.HORIZONTAL)
        cuerpo.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)
        panel = ttk.Frame(cuerpo, width=310)
        vista = ttk.Frame(cuerpo)
        cuerpo.add(panel, weight=1)
        cuerpo.add(vista, weight=3)
        ttk.Label(panel, text="Orden final de las páginas").pack(anchor=tk.W)
        lista_frame = ttk.Frame(panel)
        lista_frame.pack(fill=tk.BOTH, expand=True, pady=4)
        self.lista = tk.Listbox(lista_frame, exportselection=False, width=34)
        scroll = ttk.Scrollbar(lista_frame, orient=tk.VERTICAL, command=self.lista.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.lista.config(yscrollcommand=scroll.set)
        self.lista.bind("<<ListboxSelect>>", self._seleccionar_lista)
        self.lista.bind("<ButtonPress-1>", self._iniciar_arrastre)
        self.lista.bind("<ButtonRelease-1>", self._fin_arrastre)

        nav = ttk.Frame(vista)
        nav.pack(fill=tk.X)
        self.b_anterior = self._boton(nav, "◀ Anterior", lambda: self.seleccionar(self.modelo.indice - 1))
        self.b_siguiente = self._boton(nav, "Siguiente ▶", lambda: self.seleccionar(self.modelo.indice + 1))
        self.detalle = ttk.Label(vista, anchor=tk.CENTER, wraplength=560)
        self.detalle.pack(fill=tk.X, pady=3)

        tira = ttk.Frame(vista)
        tira.pack(fill=tk.X)
        self.bloques = []
        for i in range(self.MINIATURAS):
            # Un marco de tamaño fijo evita que el texto sin imagen use
            # las unidades de caracteres como dimensiones.
            marco = ttk.Frame(tira, width=94, height=118)
            marco.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
            marco.pack_propagate(False)
            boton = tk.Button(marco, compound=tk.TOP,
                              command=lambda i=i: self._seleccionar_miniatura(i))
            boton.pack(fill=tk.BOTH, expand=True)
            self.bloques.append(boton)

        self.area = tk.Frame(vista, bg="#dedede")
        self.area.pack(fill=tk.BOTH, expand=True, pady=5)
        self.area.pack_propagate(False)
        self.preview = tk.Label(self.area, bg="#dedede", justify=tk.CENTER)
        self.preview.pack(fill=tk.BOTH, expand=True)
        self.area.bind("<Configure>", self._redimensionar)
        for tecla, accion in (("<Control-z>", self.deshacer),
                              ("<Control-y>", self.rehacer),
                              ("<Control-Shift-Z>", self.rehacer),
                              ("<Delete>", self.quitar)):
            self.ventana.bind(tecla, lambda evento, a=accion: self._atajo(a))

    def _atajo(self, accion):
        accion()
        return "break"

    def _iniciar_arrastre(self, evento):
        self._arrastre = self.lista.nearest(evento.y) if self.modelo.paginas else None

    def _fin_arrastre(self, evento):
        origen, self._arrastre = self._arrastre, None
        if origen is None or not self.modelo.paginas:
            return
        destino = self.lista.nearest(evento.y)
        if origen != destino:
            self.modelo.seleccionar(origen)
            self.modelo.mover(destino)
            self._actualizar()

    def _seleccionar_lista(self, _evento):
        seleccion = self.lista.curselection()
        if seleccion and seleccion[0] != self.modelo.indice:
            self.modelo.seleccionar(seleccion[0])
            self._actualizar_seleccion()

    def seleccionar(self, indice):
        self.modelo.seleccionar(indice)
        self._actualizar_seleccion()

    def _seleccionar_miniatura(self, posicion):
        base = max(0, self.modelo.indice) // self.MINIATURAS * self.MINIATURAS
        self.seleccionar(base + posicion)

    def _actualizar(self):
        self.lista.delete(0, tk.END)
        for i, p in enumerate(self.modelo.paginas, 1):
            giro = f" · {p.giro}°" if p.giro else ""
            self.lista.insert(tk.END, f"{i:>3}  {Path(p.archivo).name} · p. {p.indice + 1}{giro}")
        self._bloque_miniaturas = None
        self._actualizar_seleccion()

    def _actualizar_seleccion(self):
        m = self.modelo
        n, i = len(m.paginas), m.indice
        self.resumen.config(text=f"{n} páginas finales · {self.total_original - n} eliminadas")
        self.lista.selection_clear(0, tk.END)
        if i >= 0:
            self.lista.selection_set(i)
            self.lista.activate(i)
            self.lista.see(i)
            p = m.paginas[i]
            self.detalle.config(text=f"Página {i + 1} de {n} · {Path(p.archivo).name} · original {p.indice + 1} · giro adicional {p.giro}°")
        else:
            self.detalle.config(text="No quedan páginas. Usa Deshacer para recuperarlas.")
        for boton, activo in (
            (self.b_deshacer, bool(m.anteriores)), (self.b_rehacer, bool(m.posteriores)),
            (self.b_izq, i >= 0), (self.b_der, i >= 0), (self.b_quitar, i >= 0),
            (self.b_arriba, i > 0), (self.b_abajo, 0 <= i < n - 1),
            (self.b_anterior, i > 0), (self.b_siguiente, 0 <= i < n - 1),
            (self.b_guardar, n > 0),
        ):
            boton.config(state=tk.NORMAL if activo else tk.DISABLED)
        self._actualizar_miniaturas()
        self._mostrar_preview()

    def _actualizar_miniaturas(self):
        m = self.modelo
        base = max(0, m.indice) // self.MINIATURAS * self.MINIATURAS
        paginas = m.paginas[base:base + self.MINIATURAS]
        clave = (base, paginas)
        if clave != self._bloque_miniaturas:
            self.miniaturas = []
            for j, boton in enumerate(self.bloques):
                if j >= len(paginas):
                    boton.config(image="", text="", state=tk.DISABLED)
                    continue
                try:
                    imagen = ImageTk.PhotoImage(renderizar_pagina(paginas[j], 77, 81),
                                                master=self.ventana) if pymupdf else None
                except Exception:
                    imagen = None
                self.miniaturas.append(imagen)
                boton.config(image=imagen or "", text=str(base + j + 1),
                             state=tk.NORMAL)
            self._bloque_miniaturas = clave
        for j, boton in enumerate(self.bloques):
            boton.config(relief=tk.SUNKEN if base + j == m.indice else tk.RAISED)

    def _redimensionar(self, _evento):
        if self._resize_job is not None:
            self.ventana.after_cancel(self._resize_job)
        self._resize_job = self.ventana.after(120, self._mostrar_preview)

    def _mostrar_preview(self):
        if self._resize_job is not None:
            self.ventana.after_cancel(self._resize_job)
            self._resize_job = None
        self.imagen = None
        if self.modelo.indice < 0:
            self.preview.config(image="", text="No hay páginas.")
            return
        if pymupdf is None:
            self.preview.config(image="", text="Vista previa no disponible.\nInstala: pip install pymupdf pillow")
            return
        try:
            pagina = self.modelo.paginas[self.modelo.indice]
            if _firma(pagina.archivo) != self.firmas[pagina.archivo]:
                raise ValueError("El archivo original cambió. Vuelve a cargarlo.")
            ancho = max(80, self.area.winfo_width() - 16)
            alto = max(80, self.area.winfo_height() - 16)
            imagen = renderizar_pagina(pagina, ancho, alto)
            self.imagen = ImageTk.PhotoImage(imagen, master=self.ventana)
            self.preview.config(image=self.imagen, text="")
        except Exception as exc:
            self.preview.config(image="", text=f"No se pudo mostrar la página.\n{exc}")

    def quitar(self):
        self.modelo.quitar()
        self._actualizar()

    def rotar(self, grados):
        self.modelo.rotar(grados)
        self._actualizar()

    def mover(self, delta):
        self.modelo.mover(self.modelo.indice + delta)
        self._actualizar()

    def deshacer(self):
        self.modelo.deshacer()
        self._actualizar()

    def rehacer(self):
        self.modelo.rehacer()
        self._actualizar()

    def guardar(self):
        if not self.modelo.paginas:
            return
        destino = filedialog.asksaveasfilename(
            parent=self.ventana, title="Guardar PDF unido", defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")], initialfile="PDF_unido.pdf"
        )
        if not destino:
            return
        self.b_guardar.config(state=tk.DISABLED)
        self.ventana.config(cursor="watch")
        self.ventana.update_idletasks()
        try:
            exportar_union(self.modelo.paginas, self.firmas, destino)
        except Exception as exc:
            messagebox.showerror("Error al guardar", str(exc), parent=self.ventana)
        else:
            messagebox.showinfo("PDF creado", f"{len(self.modelo.paginas)} páginas guardadas:\n{destino}",
                                parent=self.ventana)
        finally:
            self.ventana.config(cursor="")
            self.b_guardar.config(state=tk.NORMAL)

    def cerrar(self):
        if self._resize_job is not None:
            self.ventana.after_cancel(self._resize_job)
            self._resize_job = None
        self.ventana.destroy()
