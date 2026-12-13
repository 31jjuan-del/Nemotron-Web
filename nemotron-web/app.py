import base64
import binascii
import io
import json
import os
import re
import uuid
import zipfile
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template_string, request, send_from_directory
from werkzeug.exceptions import RequestEntityTooLarge

load_dotenv()
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024

API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
MODEL = os.getenv("OPENROUTER_MODEL", "").strip() or "nvidia/nemotron-3-ultra-550b-a55b:free"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
FILES_DIR = Path(os.getenv("GENERATED_FILES_DIR", Path(__file__).parent / "generated_files")).expanduser()
FILES_DIR.mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_PROMPT_CHARS = 12_000
MAX_HISTORY_MESSAGES = 8
MAX_HISTORY_MESSAGE_CHARS = 16_000
MAX_ZIP_ENTRIES = 100
MAX_ZIP_TEXT_BYTES_PER_FILE = 128 * 1024
MAX_ZIP_TEXT_BYTES_TOTAL = 512 * 1024
MAX_PROVIDER_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_GENERATED_FILES = 10
MAX_GENERATED_FILE_BYTES = 512 * 1024
ALLOWED_REASONING_EFFORTS = {"none", "low", "medium", "high"}

TEXT_EXTS = (
    ".json", ".js", ".ts", ".mcfunction", ".lang", ".txt", ".md",
    ".py", ".html", ".css", ".molang", ".kt", ".java", ".lua", ".sh", ".yml", ".yaml"
)

SYSTEM_PROMPT = """Eres un asistente técnico avanzado, claro y directo.
Responde en español salvo que te pidan otro idioma.

Cuando el usuario te pida crear, generar, modificar o entregar un archivo (código, script, config, JSON, texto, etc.), incluye el archivo usando EXACTAMENTE este formato:

[[FILE:nombre_del_archivo.ext]]
contenido completo del archivo
[[/FILE]]

Puedes generar varios archivos en una misma respuesta usando varios bloques [[FILE:...]].
Fuera de los bloques [[FILE:...]], explica brevemente lo que hiciste o cómo usarlo."""

HTML = """
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <title>Nemotron 3 Ultra Studio</title>
  <script src="https://cdn.jsdelivr.net/npm/marked@15.0.7/marked.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/dompurify@3.2.6/dist/purify.min.js"></script>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, sans-serif; }
    body { background: #0b0f14; color: #e6edf3; display: flex; flex-direction: column; height: 100dvh; }
    header { padding: 10px 14px; background: #131922; border-bottom: 1px solid #26303d; display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
    .brand { display: flex; align-items: center; gap: 8px; }
    .brand h1 { font-size: 15px; color: #76b900; font-weight: 700; }
    .hdr-actions { display: flex; gap: 6px; align-items: center; }
    select { background: #1d2530; color: #e6edf3; border: 1px solid #303c4d; padding: 6px 8px; border-radius: 8px; font-size: 12px; outline: none; }
    header button { background: #1d2530; color: #d0d7de; border: 1px solid #303c4d; padding: 6px 10px; border-radius: 8px; font-size: 12px; cursor: pointer; }
    #chat { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 14px; }
    .msg { max-width: 92%; padding: 12px 14px; border-radius: 14px; line-height: 1.5; font-size: 15px; word-wrap: break-word; }
    .user { align-self: flex-end; background: #1f6feb; color: #fff; border-bottom-right-radius: 4px; white-space: pre-wrap; }
    .bot { align-self: flex-start; background: #131922; border: 1px solid #26303d; border-bottom-left-radius: 4px; }
    .file-badge { display: inline-block; background: rgba(255,255,255,0.14); padding: 4px 8px; border-radius: 6px; font-size: 12px; margin-bottom: 8px; }
    details.reasoning-box { margin-bottom: 10px; font-size: 12px; color: #9da7b3; background: #0b0f14; padding: 8px 10px; border-radius: 10px; border: 1px solid #232c38; }
    details.reasoning-box summary { cursor: pointer; font-weight: 600; color: #76b900; user-select: none; }
    .reasoning-text { margin-top: 8px; white-space: pre-wrap; line-height: 1.45; }
    .md-body p { margin-bottom: 8px; }
    .md-body p:last-child { margin-bottom: 0; }
    .md-body ul, .md-body ol { padding-left: 20px; margin-bottom: 8px; }
    .md-body code { background: #1d2530; padding: 2px 5px; border-radius: 5px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; }
    .code-wrap { position: relative; margin: 10px 0; border-radius: 10px; overflow: hidden; border: 1px solid #2b3646; background: #090c10; }
    .code-header { display: flex; justify-content: space-between; align-items: center; background: #18202c; padding: 6px 10px; font-size: 11px; color: #9da7b3; }
    .copy-btn { background: #263244; color: #e6edf3; border: none; padding: 3px 8px; border-radius: 6px; font-size: 11px; cursor: pointer; }
    .code-wrap pre { padding: 10px; overflow-x: auto; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; line-height: 1.45; }
    .download-card { display: flex; align-items: center; justify-content: space-between; gap: 10px; background: #0c1509; border: 1px solid #76b900; padding: 10px 12px; border-radius: 10px; margin-top: 10px; }
    .download-meta { display: flex; flex-direction: column; min-width: 0; }
    .download-name { font-size: 13px; font-weight: 700; color: #e6edf3; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .download-sub { font-size: 11px; color: #8db646; }
    .download-btn { background: #76b900; color: #0b0f14; text-decoration: none; padding: 7px 12px; border-radius: 8px; font-size: 12px; font-weight: 700; white-space: nowrap; }
    #attachment-bar { display: none; padding: 8px 12px; background: #131922; border-top: 1px solid #26303d; font-size: 13px; color: #9be82a; justify-content: space-between; align-items: center; }
    #attachment-bar button { background: none; border: none; color: #ff6b6b; font-weight: bold; font-size: 15px; cursor: pointer; }
    form { display: flex; gap: 8px; padding: 10px; background: #131922; border-top: 1px solid #26303d; align-items: flex-end; }
    .attach-btn { background: #1d2530; color: #e6edf3; border: 1px solid #303c4d; border-radius: 12px; padding: 10px 12px; font-size: 16px; cursor: pointer; }
    textarea { flex: 1; background: #0b0f14; color: #e6edf3; border: 1px solid #303c4d; border-radius: 12px; padding: 10px 12px; font-size: 15px; resize: none; max-height: 130px; outline: none; line-height: 1.4; }
    button[type="submit"] { background: #76b900; color: #0b0f14; border: none; border-radius: 12px; padding: 10px 15px; font-weight: 700; font-size: 14px; cursor: pointer; }
    button:disabled { opacity: 0.5; cursor: not-allowed; }
    .status-dots::after { content: ""; animation: dots 1.4s steps(4, end) infinite; }
    @keyframes dots { 0%, 20% { content: ""; } 40% { content: "."; } 60% { content: ".."; } 80%, 100% { content: "..."; } }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>Nemotron 3 Ultra</h1>
    </div>
    <div class="hdr-actions">
      <select id="effort" title="Nivel de razonamiento">
        <option value="high" selected>Razonamiento: High</option>
        <option value="medium">Razonamiento: Medium</option>
        <option value="low">Razonamiento: Low</option>
        <option value="none">Razonamiento: None</option>
      </select>
      <button onclick="clearChat()">Nuevo chat</button>
    </div>
  </header>

  <div id="chat"></div>

  <div id="attachment-bar">
    <span id="attachment-name">📎 archivo</span>
    <button type="button" onclick="removeAttachment()">✕</button>
  </div>

  <form id="form">
    <input type="file" id="file-input" style="display:none" />
    <button type="button" class="attach-btn" title="Adjuntar archivo" onclick="document.getElementById('file-input').click()">📎</button>
    <textarea id="input" rows="1" placeholder="Pide código, analiza o genera archivos..."></textarea>
    <button type="submit" id="send">Enviar</button>
  </form>

  <script>
    const chat = document.getElementById("chat");
    const form = document.getElementById("form");
    const input = document.getElementById("input");
    const sendBtn = document.getElementById("send");
    const effortSelect = document.getElementById("effort");
    const fileInput = document.getElementById("file-input");
    const attachmentBar = document.getElementById("attachment-bar");
    const attachmentName = document.getElementById("attachment-name");

    let history = [];
    let attachedFile = null;

    input.addEventListener("input", () => {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 130) + "px";
    });

    fileInput.addEventListener("change", () => {
      const file = fileInput.files[0];
      if (!file) return;
      if (file.size > 4 * 1024 * 1024) {
        removeAttachment();
        addBotMessage({ text: "El archivo supera el límite de 4 MB." });
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        const base64 = (reader.result || "").split(",")[1] || "";
        attachedFile = { name: file.name, base64: base64 };
        attachmentName.textContent = `📎 ${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB)`;
        attachmentBar.style.display = "flex";
      };
      reader.readAsDataURL(file);
    });

    function removeAttachment() {
      attachedFile = null;
      fileInput.value = "";
      attachmentBar.style.display = "none";
    }

    function enhanceMarkdown(container, markdownText) {
      if (window.marked && window.DOMPurify) {
        container.innerHTML = DOMPurify.sanitize(marked.parse(markdownText || ""));
      } else {
        container.textContent = markdownText || "";
      }

      container.querySelectorAll("pre").forEach((pre) => {
        const codeEl = pre.querySelector("code");
        const langMatch = codeEl && codeEl.className ? codeEl.className.match(/language-([\\w-]+)/) : null;
        const lang = langMatch ? langMatch[1] : "code";
        const rawCode = codeEl ? codeEl.textContent : pre.textContent;

        const wrap = document.createElement("div");
        wrap.className = "code-wrap";

        const header = document.createElement("div");
        header.className = "code-header";

        const langSpan = document.createElement("span");
        langSpan.textContent = lang;

        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "copy-btn";
        copyBtn.textContent = "Copiar";
        copyBtn.onclick = async () => {
          try {
            await navigator.clipboard.writeText(rawCode);
            copyBtn.textContent = "¡Copiado!";
            setTimeout(() => (copyBtn.textContent = "Copiar"), 1400);
          } catch (_) {
            copyBtn.textContent = "Error";
          }
        };

        header.appendChild(langSpan);
        header.appendChild(copyBtn);

        const newPre = document.createElement("pre");
        const newCode = document.createElement("code");
        newCode.textContent = rawCode;
        newPre.appendChild(newCode);

        wrap.appendChild(header);
        wrap.appendChild(newPre);
        pre.replaceWith(wrap);
      });
    }

    function addUserMessage(text, fileName) {
      const div = document.createElement("div");
      div.className = "msg user";
      if (fileName) {
        const badge = document.createElement("div");
        badge.className = "file-badge";
        badge.textContent = "📎 " + fileName;
        div.appendChild(badge);
      }
      const p = document.createElement("div");
      p.textContent = text || "Archivo adjunto";
      div.appendChild(p);
      chat.appendChild(div);
      chat.scrollTop = chat.scrollHeight;
      return div;
    }

    function addBotMessage({ text = "", reasoning = "", effortUsed = "", files = [], isThinking = false }) {
      const div = document.createElement("div");
      div.className = "msg bot";

      if (isThinking) {
        div.innerHTML = `<span class="status-dots">Razonando y respondiendo</span>`;
        chat.appendChild(div);
        chat.scrollTop = chat.scrollHeight;
        return div;
      }

      if (reasoning) {
        const det = document.createElement("details");
        det.className = "reasoning-box";
        const sum = document.createElement("summary");
        sum.textContent = `🧠 Razonamiento (${effortUsed || "default"})`;
        const rBody = document.createElement("div");
        rBody.className = "reasoning-text";
        rBody.textContent = reasoning;
        det.appendChild(sum);
        det.appendChild(rBody);
        div.appendChild(det);
      }

      const mdDiv = document.createElement("div");
      mdDiv.className = "md-body";
      enhanceMarkdown(mdDiv, text);
      div.appendChild(mdDiv);

      files.forEach((f) => {
        const card = document.createElement("div");
        card.className = "download-card";

        const meta = document.createElement("div");
        meta.className = "download-meta";

        const name = document.createElement("span");
        name.className = "download-name";
        name.textContent = "📦 " + f.name;

        const sub = document.createElement("span");
        sub.className = "download-sub";
        sub.textContent = `${f.size_kb || 1} KB · Listo para descargar`;

        meta.appendChild(name);
        meta.appendChild(sub);

        const link = document.createElement("a");
        link.className = "download-btn";
        link.href = f.url;
        link.download = f.name;
        link.textContent = "Descargar";

        card.appendChild(meta);
        card.appendChild(link);
        div.appendChild(card);
      });

      chat.appendChild(div);
      chat.scrollTop = chat.scrollHeight;
      return div;
    }

    function clearChat() {
      history = [];
      chat.innerHTML = "";
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (!text && !attachedFile) return;

      const currentFile = attachedFile;
      const currentEffort = effortSelect.value;
      addUserMessage(text, currentFile ? currentFile.name : "");

      input.value = "";
      input.style.height = "auto";
      removeAttachment();
      sendBtn.disabled = true;

      const thinkingEl = addBotMessage({ isThinking: true });

      try {
        const res = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            messages: history,
            prompt: text,
            file: currentFile,
            effort: currentEffort
          })
        });
        const data = await res.json();
        thinkingEl.remove();

        if (data.error) {
          addBotMessage({ text: `**Error:** ${data.error}` });
        } else {
          addBotMessage({
            text: data.reply,
            reasoning: data.reasoning || "",
            effortUsed: currentEffort,
            files: data.files || []
          });
          history.push({ role: "user", content: data.sent_user_content || text });
          history.push({ role: "assistant", content: data.raw_reply || data.reply });
        }
      } catch (err) {
        thinkingEl.remove();
        addBotMessage({ text: `**Error de conexión:** ${err.message}` });
      } finally {
        sendBtn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""

class UploadValidationError(ValueError):
    pass


class OpenRouterError(Exception):
    pass


class ProviderResponseTooLarge(OpenRouterError):
    pass


def parse_uploaded_file(file_obj, user_prompt):
    if not isinstance(file_obj, dict):
        raise UploadValidationError("El adjunto no tiene un formato válido.")

    original_name = file_obj.get("name", "archivo")
    encoded = file_obj.get("base64", "")
    if not isinstance(original_name, str) or not isinstance(encoded, str):
        raise UploadValidationError("El adjunto no tiene un formato válido.")
    if len(original_name) > 255 or len(encoded) > ((MAX_UPLOAD_BYTES + 2) // 3) * 4 + 8:
        raise UploadValidationError("El archivo supera el límite de 4 MB.")

    filename = original_name.replace("\\", "/").rsplit("/", 1)[-1] or "archivo"
    try:
        raw_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise UploadValidationError("No se pudo leer el archivo adjunto.") from exc
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise UploadValidationError("El archivo supera el límite de 4 MB.")

    if filename.lower().endswith((".mcaddon", ".mcpack", ".zip")):
        lines = []
        total_bytes = 0
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_ZIP_ENTRIES:
                    raise UploadValidationError(
                        f"El comprimido supera el límite de {MAX_ZIP_ENTRIES} entradas."
                    )
                lines.append(f"Archivo comprimido: {filename} ({len(entries)} entradas)")
                lines.append("Estructura:\n" + "\n".join(info.filename[:200] for info in entries))

                for info in entries:
                    if not info.filename.lower().endswith(TEXT_EXTS):
                        continue
                    if info.flag_bits & 0x1:
                        continue
                    if info.file_size > MAX_ZIP_TEXT_BYTES_PER_FILE:
                        lines.append(f"\n[Omitido por tamaño: {info.filename[:200]}]")
                        continue
                    if info.file_size > max(info.compress_size, 1) * 100:
                        lines.append(f"\n[Omitido por ratio de compresión: {info.filename[:200]}]")
                        continue
                    if total_bytes + info.file_size > MAX_ZIP_TEXT_BYTES_TOTAL:
                        lines.append("\n[Contenido adicional omitido por el límite total de lectura.]")
                        break

                    with archive.open(info) as member:
                        content_bytes = member.read(MAX_ZIP_TEXT_BYTES_PER_FILE + 1)
                    if len(content_bytes) > MAX_ZIP_TEXT_BYTES_PER_FILE:
                        lines.append(f"\n[Omitido por tamaño real: {info.filename[:200]}]")
                        continue
                    total_bytes += len(content_bytes)
                    content = content_bytes.decode("utf-8", errors="replace")
                    lines.append(f"\n--- {info.filename[:200]} ---\n{content[:2200]}")
        except UploadValidationError:
            raise
        except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, RuntimeError, ValueError) as exc:
            raise UploadValidationError("El archivo comprimido está dañado o no se puede analizar.") from exc
        block = "\n".join(lines)
    else:
        text_data = raw_bytes.decode("utf-8", errors="replace")[:MAX_UPLOAD_BYTES]
        block = f"--- ARCHIVO: {filename} ---\n{text_data}"

    instruction = user_prompt or (
        "Analiza este archivo y dime qué contiene, qué errores o mejoras ves, "
        "y qué archivos útiles podemos generar o corregir."
    )
    return f"{instruction}\n\n{block}"


def _read_limited_response(response):
    content_length = response.headers.get("Content-Length", "")
    if content_length.isdigit() and int(content_length) > MAX_PROVIDER_RESPONSE_BYTES:
        raise ProviderResponseTooLarge("La respuesta del proveedor supera el límite permitido.")

    chunks = []
    total_size = 0
    for chunk in response.iter_content(chunk_size=64 * 1024):
        if not chunk:
            continue
        total_size += len(chunk)
        if total_size > MAX_PROVIDER_RESPONSE_BYTES:
            raise ProviderResponseTooLarge("La respuesta del proveedor supera el límite permitido.")
        chunks.append(chunk)

    try:
        payload = json.loads(b"".join(chunks))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenRouterError("OpenRouter devolvió una respuesta no válida.") from exc
    if not isinstance(payload, dict):
        raise OpenRouterError("OpenRouter devolvió una respuesta no válida.")
    if "error" in payload:
        raise OpenRouterError("OpenRouter no pudo completar la solicitud.")

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise OpenRouterError("OpenRouter devolvió una respuesta incompleta.")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise OpenRouterError("OpenRouter devolvió una respuesta incompleta.")

    content = message.get("content", "")
    reasoning = message.get("reasoning", "")
    if content is None:
        content = ""
    if reasoning is None:
        reasoning = ""
    if not isinstance(content, str) or not isinstance(reasoning, str):
        raise OpenRouterError("OpenRouter devolvió contenido con un formato no válido.")
    return content, reasoning


def _save_generated_files(raw_reply):
    pattern = re.compile(r"\[\[FILE:(.*?)\]\]\n?(.*?)\n?\[\[/FILE\]\]", re.DOTALL)
    matches = list(pattern.finditer(raw_reply))
    if len(matches) > MAX_GENERATED_FILES:
        raise OpenRouterError("La respuesta contiene demasiados archivos generados.")

    validated_matches = []
    for match in matches:
        raw_name = match.group(1).strip().replace("\\", "/").rsplit("/", 1)[-1]
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name).strip("._")[:128] or "archivo.txt"
        encoded_content = match.group(2).encode("utf-8")
        if len(encoded_content) > MAX_GENERATED_FILE_BYTES:
            raise OpenRouterError("Uno de los archivos generados supera el límite permitido.")
        validated_matches.append((safe_name, encoded_content))

    generated_files = []
    for safe_name, encoded_content in validated_matches:
        file_id = uuid.uuid4().hex
        folder = FILES_DIR / file_id
        folder.mkdir(parents=True, exist_ok=False)
        (folder / safe_name).write_bytes(encoded_content)
        generated_files.append({
            "name": safe_name,
            "size_kb": max(1, round(len(encoded_content) / 1024)),
            "url": f"/download/{file_id}/{safe_name}",
        })

    clean_reply = pattern.sub("", raw_reply).strip()
    if not clean_reply and generated_files:
        clean_reply = "Generé los siguientes archivos listos para descargar:"
    return clean_reply, generated_files


@app.errorhandler(RequestEntityTooLarge)
def handle_request_too_large(_error):
    return jsonify({"error": "La solicitud supera el tamaño máximo permitido."}), 413


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/download/<file_id>/<filename>")
def download_file(file_id, filename):
    if not re.fullmatch(r"[a-f0-9]{32}", file_id):
        return jsonify({"error": "El archivo solicitado no existe."}), 404
    safe_name = os.path.basename(filename.replace("\\", "/"))
    if safe_name != filename or safe_name in {"", ".", ".."}:
        return jsonify({"error": "El archivo solicitado no existe."}), 404
    return send_from_directory(FILES_DIR / file_id, safe_name, as_attachment=True)


@app.route("/chat", methods=["POST"])
def chat():
    if not API_KEY:
        return jsonify({"error": "Falta configurar OPENROUTER_API_KEY."}), 503

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "El cuerpo de la solicitud debe ser JSON válido."}), 400

    user_prompt = payload.get("prompt", "")
    if not isinstance(user_prompt, str):
        return jsonify({"error": "El mensaje debe ser texto."}), 400
    user_prompt = user_prompt.strip()
    if len(user_prompt) > MAX_PROMPT_CHARS:
        return jsonify({"error": "El mensaje supera el límite permitido."}), 400

    uploaded = payload.get("file")
    if not user_prompt and uploaded is None:
        return jsonify({"error": "Escribe un mensaje o adjunta un archivo."}), 400

    history = payload.get("messages", [])
    if not isinstance(history, list):
        return jsonify({"error": "El historial de conversación no es válido."}), 400
    safe_history = []
    for message in history[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(message, dict) or message.get("role") not in {"user", "assistant"}:
            return jsonify({"error": "El historial de conversación no es válido."}), 400
        content = message.get("content")
        if not isinstance(content, str) or len(content) > MAX_HISTORY_MESSAGE_CHARS:
            return jsonify({"error": "El historial de conversación supera los límites permitidos."}), 400
        safe_history.append({"role": message["role"], "content": content})

    effort = payload.get("effort", "high")
    if not isinstance(effort, str) or effort not in ALLOWED_REASONING_EFFORTS:
        effort = "high"

    try:
        sent_user_content = parse_uploaded_file(uploaded, user_prompt) if uploaded is not None else user_prompt
    except UploadValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *safe_history]
    messages.append({"role": "user", "content": sent_user_content})
    body = {
        "model": MODEL,
        "messages": messages,
        "reasoning": {"effort": effort, "exclude": False},
    }

    try:
        with requests.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=(15, 150),
            stream=True,
        ) as response:
            response.raise_for_status()
            raw_reply, reasoning = _read_limited_response(response)
        clean_reply, generated_files = _save_generated_files(raw_reply)
    except ProviderResponseTooLarge:
        return jsonify({"error": "La respuesta del proveedor supera el límite permitido."}), 502
    except OpenRouterError as exc:
        return jsonify({"error": str(exc)}), 502
    except requests.Timeout:
        app.logger.warning("OpenRouter request timed out")
        return jsonify({"error": "OpenRouter tardó demasiado en responder. Inténtalo de nuevo."}), 504
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        app.logger.warning("OpenRouter request failed (status=%s)", status)
        return jsonify({"error": "No se pudo completar la solicitud con OpenRouter."}), 502
    except OSError:
        app.logger.exception("Could not save generated output")
        return jsonify({"error": "No se pudieron guardar los archivos generados."}), 500

    return jsonify({
        "reply": clean_reply,
        "raw_reply": raw_reply,
        "reasoning": reasoning,
        "files": generated_files,
        "sent_user_content": sent_user_content,
    })

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False)
