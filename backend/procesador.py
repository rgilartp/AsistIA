"""
Lectura del Excel institucional, fusión por estudiante y generación
del Excel de resultado (4 columnas). Versión final de producción.
"""

import time
from collections import OrderedDict
from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from agentes import procesar_texto


def _norm(texto):
    return str(texto).strip().lower() if texto is not None else ""


def detectar_columnas(ws):
    """Detector robusto: funciona con el Excel institucional y con archivos simplificados."""
    headers = {}
    asig_orden, grupo_orden, coment_orden = [], [], []
    for col in range(1, ws.max_column + 1):
        h = _norm(ws.cell(row=1, column=col).value)
        if not h:
            continue
        es_codigo = ("código" in h or "codigo" in h)
        if "nombre" in h and "asignatura" not in h:
            if "nombre" not in headers:
                headers["nombre"] = col
        elif "dificultad" in h:
            if "dificultad" not in headers:
                headers["dificultad"] = col
        elif "ajuste que de" in h or h.startswith("¿cuál es el ajuste"):
            if "ajuste" not in headers:
                headers["ajuste"] = col
        elif "asignatura" in h and not es_codigo:
            asig_orden.append(col)
        elif h == "grupo" or (h.startswith("grupo") and len(h) <= 7):
            grupo_orden.append(col)
        elif "comentario" in h or "desea realizar algún com" in h:
            coment_orden.append(col)
    for i, col in enumerate(asig_orden[:3], 1):
        headers[f"asig{i}"] = col
    for i, col in enumerate(grupo_orden[:2], 1):
        headers[f"grupo{i}"] = col
    if coment_orden:
        headers["coment1"] = coment_orden[0]
    return headers


def construir_texto_solicitud(ws, fila, cols):
    partes = []
    if "dificultad" in cols:
        d = ws.cell(row=fila, column=cols["dificultad"]).value
        if d and str(d).strip():
            partes.append(f"Dificultad en ALBUS: {str(d).strip()}")
    if "ajuste" in cols:
        a = ws.cell(row=fila, column=cols["ajuste"]).value
        if a and str(a).strip():
            partes.append(f"Ajuste que el estudiante indica querer: {str(a).strip()}")
    asigs = []
    for ka, kg, kc in [("asig1", "grupo1", "coment1"), ("asig2", "grupo2", None), ("asig3", None, None)]:
        if ka in cols:
            a = ws.cell(row=fila, column=cols[ka]).value
            if a and str(a).strip():
                s = str(a).strip()
                if kg and kg in cols:
                    g = ws.cell(row=fila, column=cols[kg]).value
                    if g and str(g).strip():
                        s += f" (grupo/franja: {str(g).strip()})"
                if kc and kc in cols:
                    cm = ws.cell(row=fila, column=cols[kc]).value
                    if cm and str(cm).strip():
                        s += f" - comentario: {str(cm).strip()}"
                asigs.append(s)
    if asigs:
        partes.append("Asignaturas mencionadas: " + " | ".join(asigs))
    return ". ".join(partes)


def leer_y_agrupar(ruta_excel):
    wb = load_workbook(ruta_excel, data_only=True)
    ws = wb.active
    cols = detectar_columnas(ws)
    if "nombre" not in cols:
        raise ValueError("No se encontró una columna de 'Nombre' en el Excel.")
    estudiantes = OrderedDict()
    for fila in range(2, ws.max_row + 1):
        nombre = ws.cell(row=fila, column=cols["nombre"]).value
        if not nombre or not str(nombre).strip():
            continue
        nombre = str(nombre).strip().upper()
        texto = construir_texto_solicitud(ws, fila, cols)
        if texto:
            estudiantes.setdefault(nombre, []).append(texto)
    wb.close()
    return estudiantes


def procesar_excel_stream(ruta_excel, pausa=2):
    """Generador que procesa el Excel y entrega el progreso (para la barra en vivo)."""
    estudiantes = leer_y_agrupar(ruta_excel)
    total = len(estudiantes)
    yield {"tipo": "inicio", "total": total}

    resultados = []
    for i, (nombre, mensajes) in enumerate(estudiantes.items(), 1):
        combina = len(mensajes) > 1
        if combina:
            texto = " || ".join(f"[Mensaje {idx}] {m}" for idx, m in enumerate(mensajes, 1))
        else:
            texto = mensajes[0]

        try:
            r = procesar_texto(nombre, texto)
        except Exception as e:
            r = {
                "tipo_ajuste": "ADICIONAR ASIGNATURA",
                "registro_accion": "",
                "sintesis": f"No se pudo procesar automáticamente: {e}",
                "requiere_revision": True,
                "motivo_revision": "Error de procesamiento."
            }

        estado = "REQUIERE REVISIÓN MANUAL" if r["requiere_revision"] else "PROCESADO CORRECTAMENTE"
        sintesis = r["sintesis"]
        if combina:
            sintesis = f"[Combina {len(mensajes)} mensajes del estudiante] {sintesis}"

        resultados.append({
            "nombre": nombre,
            "sintesis": sintesis,
            "registro_accion": r["registro_accion"],
            "estado": estado,
        })

        yield {"tipo": "progreso", "actual": i, "total": total, "nombre": nombre, "estado": estado}

        if i < total:
            time.sleep(pausa)

    yield {"tipo": "fin", "resultados": resultados}


def generar_excel_resultado(resultados, ruta_salida):
    wb = Workbook()
    ws = wb.active
    ws.title = "Resultados"

    HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
    HEADER_FILL = PatternFill(start_color="1A3C6E", end_color="1A3C6E", fill_type="solid")
    HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
    CELL_ALIGN = Alignment(vertical="top", wrap_text=True)
    BORDER = Border(left=Side(style="thin"), right=Side(style="thin"),
                    top=Side(style="thin"), bottom=Side(style="thin"))
    FILL_OK = PatternFill(start_color="E8F5E9", end_color="E8F5E9", fill_type="solid")
    FILL_REV = PatternFill(start_color="FFCDD2", end_color="FFCDD2", fill_type="solid")

    headers = ["Nombre del estudiante", "Síntesis", "Registro de acción", "Estado"]
    widths = [30, 60, 38, 26]
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font = HEADER_FONT
        c.fill = HEADER_FILL
        c.alignment = HEADER_ALIGN
        c.border = BORDER
    for col, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + col)].width = w
    ws.freeze_panes = "A2"

    for i, r in enumerate(resultados, 2):
        valores = [r["nombre"], r["sintesis"], r["registro_accion"], r["estado"]]
        fill = FILL_REV if r["estado"] == "REQUIERE REVISIÓN MANUAL" else FILL_OK
        for col, v in enumerate(valores, 1):
            c = ws.cell(row=i, column=col, value=v)
            c.alignment = CELL_ALIGN
            c.border = BORDER
            c.fill = fill

    wb.save(ruta_salida)