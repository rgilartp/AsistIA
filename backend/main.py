"""
Servidor FastAPI de AsistIA - Versión final.
Sirve el frontend y expone los endpoints de procesamiento.
"""

import json
import uuid
import tempfile
from pathlib import Path

from fastapi import FastAPI, UploadFile, File
from fastapi.responses import StreamingResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from procesador import procesar_excel_stream, generar_excel_resultado

app = FastAPI(title="Sistema Multiagente AsistIA")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
TEMP_DIR = Path(tempfile.gettempdir()) / "asistia"
TEMP_DIR.mkdir(exist_ok=True)

resultados_sesion = {}


@app.get("/", response_class=HTMLResponse)
def index():
    index_path = FRONTEND_DIR / "index.html"
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.post("/procesar")
async def procesar(archivo: UploadFile = File(...)):
    sesion_id = str(uuid.uuid4())
    ruta_entrada = TEMP_DIR / f"{sesion_id}_entrada.xlsx"
    contenido = await archivo.read()
    ruta_entrada.write_bytes(contenido)

    def event_stream():
        try:
            for evento in procesar_excel_stream(str(ruta_entrada), pausa=2):
                if evento["tipo"] == "fin":
                    ruta_salida = TEMP_DIR / f"{sesion_id}_resultado.xlsx"
                    generar_excel_resultado(evento["resultados"], str(ruta_salida))
                    resultados_sesion[sesion_id] = str(ruta_salida)
                    total = len(evento["resultados"])
                    ok = sum(1 for r in evento["resultados"] if r["estado"] == "PROCESADO CORRECTAMENTE")
                    rev = total - ok
                    payload = {"tipo": "fin", "sesion_id": sesion_id, "total": total, "ok": ok, "revision": rev}
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                else:
                    yield f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'tipo': 'error', 'mensaje': str(e)}, ensure_ascii=False)}\n\n"
        finally:
            if ruta_entrada.exists():
                ruta_entrada.unlink()

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/descargar/{sesion_id}")
def descargar(sesion_id: str):
    ruta = resultados_sesion.get(sesion_id)
    if ruta and Path(ruta).exists():
        return FileResponse(
            ruta,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="AsistIA_resultados.xlsx"
        )
    return {"error": "Resultado no encontrado"}


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")