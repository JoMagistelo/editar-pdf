import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf
from pypdf import PdfReader, PdfWriter

from editor_union import (
    HistorialPaginas, cargar_paginas, exportar_union, renderizar_pagina,
)


class UnionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.a = self.root / "uno.pdf"
        self.b = self.root / "dos.pdf"
        self._crear(self.a, ["A1", "A2", "A3"], rotacion=90)
        self._crear(self.b, ["B1", "B2"])
        self.paginas, self.firmas = cargar_paginas([self.a, self.b])
        self.modelo = HistorialPaginas(self.paginas)
        self.originales = {p: p.read_bytes() for p in (self.a, self.b)}

    def _crear(self, ruta, textos, rotacion=0):
        with pymupdf.open() as doc:
            for i, texto in enumerate(textos):
                pagina = doc.new_page(width=300, height=500)
                pagina.insert_text((30, 50), texto)
                if i == 0:
                    pagina.set_rotation(rotacion)
            doc.save(ruta)

    def _verificar_originales(self):
        for archivo, contenido in self.originales.items():
            self.assertEqual(archivo.read_bytes(), contenido)

    def test_union_sin_editar_conserva_orden_y_rotacion_original(self):
        salida = self.root / "unido.pdf"
        exportar_union(self.paginas, self.firmas, salida)
        lector = PdfReader(salida)
        self.assertEqual([p.extract_text().strip() for p in lector.pages],
                         ["A1", "A2", "A3", "B1", "B2"])
        self.assertEqual([p.rotation for p in lector.pages], [90, 0, 0, 0, 0])
        self._verificar_originales()

    def test_eliminar_rotar_reordenar_exporta_texto_y_giros(self):
        m = self.modelo
        m.seleccionar(1)
        m.quitar()
        m.seleccionar(0)
        m.rotar(90)
        m.mover(3)
        m.seleccionar(1)
        m.rotar(-90)
        salida = self.root / "editado.pdf"
        exportar_union(m.paginas, self.firmas, salida)
        lector = PdfReader(salida)
        self.assertEqual([p.extract_text().strip() for p in lector.pages],
                         ["A3", "B1", "B2", "A1"])
        self.assertEqual([p.rotation for p in lector.pages], [0, 270, 0, 180])
        self._verificar_originales()

    def test_historial_multiple_conserva_seleccion(self):
        m = self.modelo
        m.seleccionar(1)
        m.rotar(-90)
        estado_giro = m.paginas
        m.quitar()
        estado_borrado = m.paginas
        m.mover(0)
        estado_movido = m.paginas
        m.deshacer()
        self.assertEqual(m.paginas, estado_borrado)
        m.deshacer()
        self.assertEqual(m.paginas, estado_giro)
        self.assertEqual(m.indice, 1)
        m.deshacer()
        self.assertEqual(m.paginas, tuple(self.paginas))
        m.rehacer()
        m.rehacer()
        m.rehacer()
        self.assertEqual(m.paginas, estado_movido)
        m.deshacer()
        m.rotar(90)
        self.assertFalse(m.posteriores)

    def test_quitar_todas_y_recuperar(self):
        m = self.modelo
        for _ in self.paginas:
            m.quitar()
        self.assertEqual(m.indice, -1)
        self.assertFalse(m.paginas)
        with self.assertRaises(ValueError):
            exportar_union(m.paginas, self.firmas, self.root / "vacio.pdf")
        for _ in self.paginas:
            m.deshacer()
        self.assertEqual(m.paginas, tuple(self.paginas))

    def test_protege_original_incluso_excluido(self):
        solo_b = [p for p in self.paginas if p.archivo == str(self.b.resolve())]
        with self.assertRaises(ValueError):
            exportar_union(solo_b, self.firmas, self.a)
        self._verificar_originales()

    def test_protege_enlace_duro(self):
        alias = self.root / "alias.pdf"
        try:
            os.link(self.a, alias)
        except OSError:
            self.skipTest("El sistema no admite enlaces duros.")
        with self.assertRaises(ValueError):
            exportar_union(self.paginas, self.firmas, alias)
        self._verificar_originales()

    def test_error_no_destruye_destino_preexistente(self):
        salida = self.root / "existente.pdf"
        salida.write_bytes(b"contenido anterior")
        with patch.object(PdfWriter, "write", side_effect=OSError("fallo simulado")):
            with self.assertRaises(OSError):
                exportar_union(self.paginas, self.firmas, salida)
        self.assertEqual(salida.read_bytes(), b"contenido anterior")
        self.assertFalse(list(self.root.glob(".__union_*")))
        self._verificar_originales()

    def test_detecta_original_modificado(self):
        self.a.write_bytes(b"archivo sustituido")
        with self.assertRaises(ValueError):
            exportar_union(self.paginas, self.firmas, self.root / "nuevo.pdf")

    def test_preview_rotacion_coincide_con_pdf_exportado(self):
        self.modelo.rotar(90)
        pagina = self.modelo.paginas[0]
        vista = renderizar_pagina(pagina, 400, 400)
        salida = self.root / "rotado.pdf"
        exportar_union([pagina], self.firmas, salida)
        paginas, _ = cargar_paginas([salida])
        vista_final = renderizar_pagina(paginas[0], 400, 400)
        self.assertEqual(vista.size, vista_final.size)
        # Comparar orientación/contenido, tolerando redondeo de rasterización.
        from PIL import ImageChops, ImageStat
        diferencia = ImageChops.difference(vista, vista_final)
        self.assertLess(max(ImageStat.Stat(diferencia).mean), 1.0)

    def test_pdf_protegido_falla_claramente(self):
        salida = self.root / "protegido.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.encrypt("secreto")
        with salida.open("wb") as archivo:
            writer.write(archivo)
        writer.close()
        with self.assertRaisesRegex(ValueError, "contraseña"):
            cargar_paginas([salida])

    def test_archivo_duplicado_no_duplica_paginas(self):
        paginas, _ = cargar_paginas([self.a, self.a, self.b])
        self.assertEqual(len(paginas), 5)

    @unittest.skipUnless(os.environ.get("RUN_GUI_TESTS"), "Prueba gráfica opcional.")
    def test_interfaz_y_controles(self):
        import tkinter as tk
        from editor_union import EditorUnion
        import editar_pdfs as app

        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app.ventana = root
        app.lista = tk.Listbox(root, exportselection=False)
        app.agregar_archivos([str(self.a), str(self.b), str(self.a)])
        self.assertEqual(app.lista.size(), 2)
        app.lista.selection_set(0)
        app.quitar_pdf_cargado()
        self.assertEqual(app.lista.get(0), str(self.b))
        app.limpiar_pdfs_cargados()
        self.assertEqual(app.lista.size(), 0)

        editor = EditorUnion(root, [self.a, self.b])
        root.update()
        self.assertIsNotNone(editor.imagen)
        editor.b_der.invoke()
        self.assertEqual(editor.modelo.paginas[0].giro, 90)
        editor.b_quitar.invoke()
        self.assertEqual(len(editor.modelo.paginas), 4)
        editor.b_deshacer.invoke()
        self.assertEqual(len(editor.modelo.paginas), 5)
        self.assertEqual(editor.modelo.paginas[0].giro, 90)
        editor.b_rehacer.invoke()
        self.assertEqual(len(editor.modelo.paginas), 4)
        editor.b_siguiente.invoke()
        self.assertEqual(editor.modelo.indice, 1)
        salida = self.root / "desde_interfaz.pdf"
        with patch("editor_union.filedialog.asksaveasfilename", return_value=str(salida)), \
             patch("editor_union.messagebox.showinfo"):
            editor.b_guardar.invoke()
        self.assertEqual(len(PdfReader(salida).pages), 4)
        editor.cerrar()
        self._verificar_originales()


if __name__ == "__main__":
    unittest.main()
