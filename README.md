# AsistIA

**Sistema Multiagente de Inteligencia Artificial para el Procesamiento de Solicitudes de Ajuste de Horario**

Proyecto final del curso CT10159 — Descubrimiento de Problemas y Diseño de Soluciones con IA.
Universidad Católica de Colombia · Ingeniería de Sistemas y Computación.

## ¿Qué hace?

Cada periodo académico, los docentes deben leer e interpretar manualmente cientos de solicitudes de ajuste de horario redactadas en texto libre. AsistIA automatiza ese trabajo: el docente sube el archivo Excel exportado del formulario institucional y el sistema devuelve un Excel limpio con, por cada estudiante:

- **Síntesis**: resumen claro de lo que solicita y por qué.
- **Registro de acción**: las acciones concretas, una por línea, con las materias normalizadas contra el catálogo oficial.
- **Estado**: `PROCESADO CORRECTAMENTE` (caso claro, listo para decidir) o `REQUIERE REVISIÓN MANUAL` (caso complejo, resaltado en rojo).

**Principio rector:** la IA sintetiza y clasifica; el docente toma todas las decisiones académicas.

## Resultados

Validado con 276 solicitudes reales (145 estudiantes): el 88 % de los casos se procesó automáticamente sin errores técnicos, con una exactitud del 97 % en la clasificación del tipo de ajuste en condiciones de producción.

## Arquitectura y tecnologías

| Componente | Tecnología |
|---|---|
| Modelo de lenguaje | Llama 3.3 70B (vía Groq) |
| Orquestación de agentes | LangGraph + LangChain |
| Backend | FastAPI (Python) |
| Frontend | HTML, CSS y JavaScript (barra de progreso en tiempo real vía SSE) |
| Despliegue | AWS EC2 |

Incluye rotación automática de múltiples API keys, manejo diferenciado de límites de uso (por minuto y por día), parser tolerante a errores con reintentos y fusión automática de las solicitudes de un mismo estudiante.

## Estructura del proyecto

```
AsistIA/
├── backend/
│   ├── main.py          # Servidor FastAPI (endpoints y streaming de progreso)
│   ├── agentes.py       # Agente IA: prompt, rotación de keys, parser robusto
│   ├── procesador.py    # Lectura del Excel, fusión por estudiante, Excel de salida
│   └── catalogo.py      # Catálogo oficial de materias del programa
├── frontend/
│   ├── index.html
│   ├── styles.css
│   └── script.js
├── requirements.txt
└── .env.example         # Plantilla de variables de entorno
```

## Instalación y ejecución

Requisitos: Python 3.12 o superior.

```bash
# 1. Clonar el repositorio
git clone https://github.com/TU_USUARIO/AsistIA.git
cd AsistIA

# 2. Crear y activar el entorno virtual
python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux / Mac:
source venv/bin/activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar las API keys
# Copiar .env.example como .env y completar con keys propias de Groq
# (gratuitas en https://console.groq.com/keys)

# 5. Ejecutar
cd backend
uvicorn main:app --reload
```

Abrir en el navegador: `http://localhost:8000`

## Privacidad y datos

Este repositorio contiene **únicamente el código fuente**. No incluye datos de estudiantes ni archivos de solicitudes, en cumplimiento de la Ley 1581 de 2012 (Habeas Data) y del análisis ético del proyecto.

## Equipo

Rodolfo Gilart
