/* Sistema Multiagente AsistIA - Lógica del frontend */

const themeToggle = document.getElementById("theme-toggle");
const viewUpload = document.getElementById("view-upload");
const viewProgress = document.getElementById("view-progress");
const viewResult = document.getElementById("view-result");
const viewError = document.getElementById("view-error");
const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("file-input");
const fileInfo = document.getElementById("file-info");
const fileNameEl = document.getElementById("file-name");
const fileSizeEl = document.getElementById("file-size");
const fileRemove = document.getElementById("file-remove");
const btnProcess = document.getElementById("btn-process");
const progressCount = document.getElementById("progress-count");
const progressPercent = document.getElementById("progress-percent");
const progressBarFill = document.getElementById("progress-bar-fill");
const progressCurrent = document.getElementById("progress-current");
const statTotal = document.getElementById("stat-total");
const statOk = document.getElementById("stat-ok");
const statRev = document.getElementById("stat-rev");
const btnDownload = document.getElementById("btn-download");
const btnRestart = document.getElementById("btn-restart");
const errorMessage = document.getElementById("error-message");
const btnErrorRestart = document.getElementById("btn-error-restart");

let archivoSeleccionado = null;

// ---------- TEMA ----------
function aplicarTema(tema) {
    if (tema === "dark") document.documentElement.setAttribute("data-theme", "dark");
    else document.documentElement.removeAttribute("data-theme");
}
function inicializarTema() {
    let guardado = null;
    try { guardado = localStorage.getItem("asistia-tema"); } catch (e) { guardado = null; }
    aplicarTema(guardado || "light");
}
themeToggle.addEventListener("click", () => {
    const esOscuro = document.documentElement.getAttribute("data-theme") === "dark";
    const nuevo = esOscuro ? "light" : "dark";
    aplicarTema(nuevo);
    try { localStorage.setItem("asistia-tema", nuevo); } catch (e) {}
});
inicializarTema();

// ---------- SELECCIÓN DE ARCHIVO ----------
function formatearTamano(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}
function validarYasignar(archivo) {
    if (!archivo) return;
    if (!archivo.name.toLowerCase().endsWith(".xlsx")) {
        mostrarError("El archivo debe tener formato .xlsx. Por favor selecciona un archivo de Excel válido.");
        return;
    }
    archivoSeleccionado = archivo;
    fileNameEl.textContent = archivo.name;
    fileSizeEl.textContent = formatearTamano(archivo.size);
    fileInfo.classList.remove("hidden");
    btnProcess.disabled = false;
}
dropzone.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files.length > 0) validarYasignar(e.target.files[0]);
});
dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) validarYasignar(e.dataTransfer.files[0]);
});
fileRemove.addEventListener("click", (e) => { e.stopPropagation(); limpiarArchivo(); });
function limpiarArchivo() {
    archivoSeleccionado = null;
    fileInput.value = "";
    fileInfo.classList.add("hidden");
    btnProcess.disabled = true;
}

// ---------- VISTAS ----------
function mostrarVista(vista) {
    [viewUpload, viewProgress, viewResult, viewError].forEach(v => v.classList.add("hidden"));
    vista.classList.remove("hidden");
}
function mostrarError(mensaje) {
    errorMessage.textContent = mensaje;
    mostrarVista(viewError);
}

// ---------- PROCESAMIENTO ----------
btnProcess.addEventListener("click", procesarArchivo);

async function procesarArchivo() {
    if (!archivoSeleccionado) return;
    actualizarProgreso(0, 0, "");
    progressBarFill.style.width = "0%";
    progressCurrent.textContent = "";
    mostrarVista(viewProgress);

    const formData = new FormData();
    formData.append("archivo", archivoSeleccionado);

    try {
        const respuesta = await fetch("/procesar", { method: "POST", body: formData });
        if (!respuesta.ok) throw new Error("El servidor respondió con un error (código " + respuesta.status + ").");

        const reader = respuesta.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            let idx;
            while ((idx = buffer.indexOf("\n\n")) !== -1) {
                const bloque = buffer.slice(0, idx).trim();
                buffer = buffer.slice(idx + 2);
                if (bloque.startsWith("data:")) {
                    const jsonStr = bloque.slice(5).trim();
                    if (jsonStr) manejarEvento(JSON.parse(jsonStr));
                }
            }
        }
    } catch (err) {
        mostrarError("No se pudo completar el procesamiento. " + err.message);
    }
}

function manejarEvento(evento) {
    switch (evento.tipo) {
        case "inicio": actualizarProgreso(0, evento.total, ""); break;
        case "progreso": actualizarProgreso(evento.actual, evento.total, evento.nombre); break;
        case "fin": mostrarResultado(evento); break;
        case "error": mostrarError(evento.mensaje || "Ocurrió un error durante el procesamiento."); break;
    }
}

function actualizarProgreso(actual, total, nombre) {
    const pct = total > 0 ? Math.round((actual / total) * 100) : 0;
    progressCount.textContent = actual + " de " + total;
    progressPercent.textContent = pct + "%";
    progressBarFill.style.width = pct + "%";
    if (nombre) progressCurrent.textContent = "Último procesado: " + nombre;
}

function mostrarResultado(evento) {
    statTotal.textContent = evento.total;
    statOk.textContent = evento.ok;
    statRev.textContent = evento.revision;
    btnDownload.href = "/descargar/" + evento.sesion_id;
    mostrarVista(viewResult);
}

// ---------- REINICIAR ----------
function reiniciar() {
    limpiarArchivo();
    mostrarVista(viewUpload);
}
btnRestart.addEventListener("click", reiniciar);
btnErrorRestart.addEventListener("click", reiniciar);