"""
Agente IA de AsistIA - Versión final de producción.

Correcciones incluidas:
- Modelo llama-3.3-70b-versatile (confiable con JSON).
- 3 API keys con rotación. La ejecución NUNCA se detiene:
    * Límite por minuto (TPM): espera los segundos indicados y reintenta con la misma key.
    * Límite por día (TPD): rota a la siguiente key.
- Parser de JSON robusto + reintentos (elimina los fallos de formato).
- Registro de acción normalizado: una acción por línea, numerada desde 1.
- Prompt refinado: usa el ajuste deseado del estudiante; síntesis detallada en
  casos combinados y de revisión manual.
"""

import os
import json
import re
import time
from typing import TypedDict
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END

from catalogo import CATALOGO_MATERIAS

load_dotenv()

MODELO = "llama-3.3-70b-versatile"


# ============================================================
# ROTACIÓN ROBUSTA DE API KEYS
# ============================================================
def cargar_keys():
    keys = []
    if os.getenv("GROQ_API_KEY"):
        keys.append(os.getenv("GROQ_API_KEY"))
    i = 1
    while os.getenv(f"GROQ_API_KEY_{i}"):
        keys.append(os.getenv(f"GROQ_API_KEY_{i}"))
        i += 1
    vistas, unicas = set(), []
    for k in keys:
        if k and k not in vistas:
            vistas.add(k)
            unicas.append(k)
    return unicas


KEYS = cargar_keys()
if not KEYS:
    raise RuntimeError("No se encontró ninguna API key. Define GROQ_API_KEY_1, _2 y _3 en el .env")

_estado = {"idx": 0, "llm": None}


def _crear_llm(idx):
    return ChatGroq(model=MODELO, temperature=0.0, api_key=KEYS[idx])


_estado["llm"] = _crear_llm(0)


def _es_rate_limit(error_str):
    t = error_str.lower()
    return "429" in t or "rate_limit" in t or "rate limit" in t


def _tipo_rate_limit(error_str):
    t = error_str.lower()
    if "per day" in t or "tokens per day" in t:
        return "dia"
    if "per minute" in t or "tokens per minute" in t:
        return "minuto"
    return "otro"


def _segundos_de_espera(error_str):
    t = error_str.lower()
    m = re.search(r'try again in ([\d.]+)s', t)
    if m:
        return float(m.group(1)) + 1.0
    m = re.search(r'try again in ([\d.]+)m([\d.]+)', t)
    if m:
        return float(m.group(1)) * 60 + float(m.group(2)) + 1.0
    return 5.0


def invocar_con_rotacion(prompt, max_reintentos=10):
    """
    Invoca el LLM de forma robusta. Nunca se detiene de golpe:
    - Límite por minuto: espera y reintenta con la misma key.
    - Límite por día: rota a la siguiente key.
    - Otros errores: espera breve y reintenta.
    """
    intentos = 0
    while intentos < max_reintentos:
        try:
            return _estado["llm"].invoke(prompt)
        except Exception as e:
            intentos += 1
            error_str = str(e)

            if not _es_rate_limit(error_str):
                if intentos < max_reintentos:
                    time.sleep(2)
                    continue
                raise

            tipo = _tipo_rate_limit(error_str)
            if tipo == "minuto":
                espera = _segundos_de_espera(error_str)
                print(f"  [~] Límite por minuto. Esperando {espera:.0f}s y reintentando con la misma key...")
                time.sleep(espera)
                continue
            else:
                # Límite por día (u otro): rotar si hay más keys
                if _estado["idx"] < len(KEYS) - 1:
                    _estado["idx"] += 1
                    _estado["llm"] = _crear_llm(_estado["idx"])
                    print(f"  [!] Key agotada por día. Cambiando a la key {_estado['idx'] + 1} de {len(KEYS)}...")
                    continue
                else:
                    print(f"  [~] Todas las keys con límite. Esperando 30s antes de reintentar...")
                    time.sleep(30)
                    continue
    raise RuntimeError("No se pudo procesar la solicitud tras varios reintentos.")


# ============================================================
# PARSER JSON ROBUSTO
# ============================================================
def extraer_json(contenido):
    """Extrae un objeto JSON aunque venga con texto o markdown alrededor."""
    if not contenido:
        return None
    texto = str(contenido).strip()
    texto = re.sub(r'^```(?:json)?\s*', '', texto)
    texto = re.sub(r'\s*```$', '', texto)
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        pass
    inicio = texto.find('{')
    fin = texto.rfind('}')
    if inicio != -1 and fin != -1 and fin > inicio:
        try:
            return json.loads(texto[inicio:fin + 1])
        except json.JSONDecodeError:
            pass
    return None


# ============================================================
# NORMALIZACIÓN DEL REGISTRO DE ACCIÓN
# Garantiza: una acción por línea, numeradas desde 1.
# ============================================================
def normalizar_registro(registro_crudo):
    if not registro_crudo or not str(registro_crudo).strip():
        return ""
    texto = str(registro_crudo).strip()
    lineas = texto.split("\n")
    acciones = []
    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue
        partes = re.split(r',\s*(?=\d+[\.\)])', linea)
        for parte in partes:
            parte = parte.strip()
            if parte:
                acciones.append(parte)
    limpias = []
    for a in acciones:
        a_limpia = re.sub(r'^\d+[\.\)]\s*', '', a).strip()
        if a_limpia:
            limpias.append(a_limpia)
    return "\n".join(f"{i}. {a}" for i, a in enumerate(limpias, 1))


# ============================================================
# ESTADO
# ============================================================
class SolicitudState(TypedDict):
    nombre: str
    texto: str
    tipo_ajuste: str
    registro_accion: str
    sintesis: str
    requiere_revision: bool
    motivo_revision: str


# ============================================================
# PROMPT REFINADO
# ============================================================
PROMPT_PROCESADOR = """Eres un asistente del programa de Ingeniería de Sistemas que procesa solicitudes de ajuste de horario para apoyar a los docentes. Clasificas y sintetizas; NO tomas decisiones académicas.

El estudiante YA indica en su solicitud qué ajuste desea (adicionar, cambiar horario o eliminar). Usa esa información: no tienes que adivinar el tipo, solo reflejarlo con precisión. Tu trabajo principal es producir una SÍNTESIS clara y un REGISTRO DE ACCIÓN bien formateado.

CATÁLOGO DE MATERIAS (usa estos nombres exactos al normalizar):
{catalogo}

TIPOS DE AJUSTE:
- "ADICIONAR ASIGNATURA": el estudiante quiere agregar/inscribir una materia.
- "CAMBIO DE HORARIO": cambiar de grupo, franja u horario de una materia ya inscrita.
- "ELIMINAR ASIGNATURA": retirar/cancelar una materia.

REGISTRO DE ACCIÓN — REGLAS DE FORMATO (MUY IMPORTANTE):
- UNA acción por línea, separadas por saltos de línea reales.
- Numera SIEMPRE empezando desde 1 (la primera acción es 1., la segunda 2., etc.).
- Si hay UNA sola acción, debe ser "1." (nunca otro número).
- Cada línea: el verbo de acción seguido de la materia normalizada.
  Verbos: "ADICION MATERIA", "CAMBIO GRUPO", "ELIMINAR MATERIA".
- NO juntes las acciones en una sola línea con comas. Cada acción en su propia línea.
- Ejemplo correcto de dos acciones (nota el salto de línea):
1. ELIMINAR MATERIA CALCULO DIFERENCIAL
2. CAMBIO GRUPO ALGEBRA LINEAL

SINTESIS:
- Resumen claro y útil de lo que pide el estudiante y por qué.
- En casos normales: 1 o 2 líneas.
- En casos combinados (varios mensajes) o de revisión manual: la síntesis debe ser MÁS DETALLADA, explicando la situación completa del estudiante y todas sus solicitudes.

CLASIFICACIÓN DE ESTADO:
La GRAN MAYORÍA de solicitudes son CASOS NORMALES: marca requiere_revision=false. Son normales: adicionar/eliminar/cambiar materias, no haber cupo, que la plataforma no deje inscribir, cruces de horario, gestiones con Registro y Control (es el flujo normal).

SOLO marca requiere_revision=true si el TEXTO menciona EXPLÍCITAMENTE:
1. Un intersemestral u homologación pendiente de validar.
2. Una PREGUNTA o DUDA en vez de una acción concreta ("¿debo inscribir...?").
3. Una CONTRADICCIÓN explícita.
4. Repitencia por TERCERA vez, sobrepaso de créditos, o prerrequisito no cumplido.

En "motivo_revision": si requiere_revision=true, una frase corta. Si es false, "".

RESPONDE SOLO JSON (sin markdown, sin texto adicional). Usa \\n para separar las líneas del registro:
{{"tipo_ajuste":"...","registro_accion":"1. ...\\n2. ...","sintesis":"...","requiere_revision":false,"motivo_revision":""}}

SOLICITUD (nombre: {nombre}):
{texto}"""


def agente_procesador(state: SolicitudState) -> dict:
    prompt = PROMPT_PROCESADOR.format(
        catalogo=CATALOGO_MATERIAS,
        nombre=state["nombre"],
        texto=state["texto"]
    )

    # Hasta 3 intentos de obtener un JSON válido (cada invoke ya es robusto ante rate limit)
    datos = None
    for _ in range(3):
        respuesta = invocar_con_rotacion(prompt)
        datos = extraer_json(respuesta.content)
        if datos is not None:
            break

    if datos is None:
        return {
            "tipo_ajuste": "ADICIONAR ASIGNATURA",
            "registro_accion": "",
            "sintesis": "No se pudo interpretar automáticamente la solicitud. Conviene revisión.",
            "requiere_revision": True,
            "motivo_revision": "Respuesta del modelo no interpretable."
        }

    return {
        "tipo_ajuste": datos.get("tipo_ajuste", "ADICIONAR ASIGNATURA"),
        "registro_accion": normalizar_registro(datos.get("registro_accion", "")),
        "sintesis": datos.get("sintesis", ""),
        "requiere_revision": bool(datos.get("requiere_revision", False)),
        "motivo_revision": datos.get("motivo_revision", "")
    }


# ============================================================
# GRAFO
# ============================================================
def construir_grafo():
    workflow = StateGraph(SolicitudState)
    workflow.add_node("procesador", agente_procesador)
    workflow.add_edge(START, "procesador")
    workflow.add_edge("procesador", END)
    return workflow.compile()


_app = construir_grafo()


def procesar_texto(nombre: str, texto: str) -> dict:
    state_inicial = {
        "nombre": nombre, "texto": texto,
        "tipo_ajuste": "", "registro_accion": "", "sintesis": "",
        "requiere_revision": False, "motivo_revision": ""
    }
    return _app.invoke(state_inicial)