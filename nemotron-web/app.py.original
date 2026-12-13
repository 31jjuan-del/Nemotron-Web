import os
import re
import time
import shutil
from pathlib import Path
from flask import Flask, request, jsonify, render_template_string
import requests

app = Flask(__name__)

API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL_NAME = "nvidia/nemotron-3-ultra-550b-a55b:free"
APP_FILE = Path(__file__).resolve()


def parse_uploaded_file(file_obj, user_prompt):
    if not file_obj or not file_obj.filename:
        return ""
    filename = file_obj.filename
    raw_bytes = file_obj.read()
    try:
        text_preview = raw_bytes.decode("utf-8", errors="replace")[:4000]
    except Exception:
        text_preview = "[Archivo binario]"
    return f"\n[Archivo adjunto: {filename} | Instruccion: {user_prompt}]\n{text_preview}\n"


HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Nemotron 3 Ultra</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, sans-serif;
      background: #0d1117;
      color: #e6edf3;
      display: flex;
      flex-direction: column;
      height: 100vh;
    }
    header {
      padding: 12px 16px;
      background: #161b22;
      border-bottom: 1px solid #30363d;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .title {
      font-weight: 700;
      color: #58a6ff;
    }
    .controls {
      display: flex;
      gap: 8px;
      align-items: center;
    }
    select, button {
      background: #21262d;
      color: #e6edf3;
      border: 1px solid #30363d;
      border-radius: 8px;
      padding: 6px 10px;
      font-size: 14px;
    }
    #sendBtn {
      background: #7cc000;
      color: #0d1117;
      font-weight: 700;
      border: none;
      padding: 10px 16px;
    }
    #chat {
      flex: 1;
      overflow-y: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .msg {
      max-width: 88%;
      padding: 12px 14px;
      border-radius: 12px;
      white-space: pre-wrap;
      line-height: 1.45;
      word-break: break-word;
    }
    .user {
      align-self: flex-end;
      background: #1f6feb;
      color: #ffffff;
    }
    .assistant {
      align-self: flex-start;
      background: #161b22;
      border: 1px solid #30363d;
    }
    footer {
      padding: 10px 12px;
      background: #161b22;
      border-top: 1px solid #30363d;
      display: flex;
      gap: 8px;
      align-items: center;
    }
    #promptInput {
      flex: 1;
      background: #0d1117;
      color: #e6edf3;
      border: 1px solid #30363d;
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 15px;
    }
  </style>
</head>
<body>
  <header>
    <div class="title">Nemotron 3 Ultra</div>
    <div class="controls">
      <select id="reasoningSelect">
        <option value="low">Razonamiento: Low</option>
        <option value="medium">Razonamiento: Medium</option>
        <option value="high" selected>Razonamiento: High</option>
      </select>
      <button id="clearBtn" type="button">Nuevo chat</button>
    </div>
  </header>

  <main id="chat">
    <div class="msg assistant">¡Hola! ¿En qué puedo ayudarte hoy? Usa <b>/editar &lt;cambio&gt;</b> para pedir una edición controlada de <code>app.py</code>.</div>
  </main>

  <footer>
    <input id="promptInput" type="text" placeholder="Pide código, analiza o genera archivos..." autocomplete="off" />
    <button id="sendBtn" type="button">Enviar</button>
  </footer>

  <script>
    const chatEl = document.getElementById("chat");
    const inputEl = document.getElementById("promptInput");
    const sendBtn = document.getElementById("sendBtn");
    const clearBtn = document.getElementById("clearBtn");
    const reasoningEl = document.getElementById("reasoningSelect");
    let history = [];

    function appendMsg(role, text) {
      const div = document.createElement("div");
      div.className = "msg " + role;
      div.textContent = text;
      chatEl.appendChild(div);
      chatEl.scrollTop = chatEl.scrollHeight;
      return div;
    }

    async function sendMessage() {
      const text = inputEl.value.trim();
      if (!text) return;
      inputEl.value = "";
      appendMsg("user", text);
      const pending = appendMsg("assistant", "Pensando...");

      try {
        if (text.toLowerCase().startsWith("/editar ")) {
          const instruction = text.slice(8).trim();
          const res = await fetch("/self-edit", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ instruction })
          });
          const data = await res.json();
          pending.textContent = data.ok
            ? (data.message || "app.py actualizado. Reinicia Flask (CTRL+C y vuelve a ejecutar app.py) y recarga.")
            : ("No se aplico el cambio: " + (data.error || "error desconocido"));
          return;
        }

        history.push({ role: "user", content: text });
        const res = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            messages: history,
            reasoning_effort: reasoningEl.value
          })
        });
        const data = await res.json();
        const reply = data.reply || data.error || "Sin respuesta";
        pending.textContent = reply;
        history.push({ role: "assistant", content: reply });
      } catch (err) {
        pending.textContent = "Error de red: " + err;
      }
    }

    sendBtn.addEventListener("click", sendMessage);
    inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendMessage();
    });
    clearBtn.addEventListener("click", () => {
      history = [];
      chatEl.innerHTML = '<div class="msg assistant">¡Hola! ¿En qué puedo ayudarte hoy?</div>';
    });
  </script>

  <script>
  /* === SELF_EDIT_CHAT_HOOK === */
  (function() {
    if (window.__selfEditHookInstalled) return;
    window.__selfEditHookInstalled = true;

    const origFetch = window.fetch.bind(window);
    window.fetch = async function(input, init = {}) {
      const url = typeof input === "string" ? input : (input && input.url) || "";
      if (url.includes("/chat") && init && typeof init.body === "string") {
        try {
          const parsed = JSON.parse(init.body);
          const lastUserMsg = Array.isArray(parsed.messages)
            ? [...parsed.messages].reverse().find((m) => m && m.role === "user")
            : null;
          const rawText = (
            parsed.message ||
            parsed.prompt ||
            parsed.text ||
            (lastUserMsg && lastUserMsg.content) ||
            ""
          ).trim();

          if (rawText.toLowerCase().startsWith("/editar ")) {
            const instruction = rawText.slice(8).trim();
            const res = await origFetch("/self-edit", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ instruction })
            });
            const data = await res.json().catch(() => ({}));
            const replyText = data.ok
              ? (data.message || "Cambio aplicado. Reinicia Flask (CTRL+C y vuelve a ejecutar app.py) y recarga.")
              : ("No se aplico el cambio: " + (data.error || "error desconocido"));
            return new Response(JSON.stringify({
              reply: replyText,
              response: replyText,
              message: replyText
            }), {
              status: 200,
              headers: { "Content-Type": "application/json" }
            });
          }
        } catch (_) {}
      }
      return origFetch(input, init);
    };
  })();
  </script>
</body>
</html>
'''


@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/download/<file_id>/<filename>")
def download_file(file_id, filename):
    return jsonify({"error": "Descarga no configurada", "file_id": file_id, "filename": filename}), 404


@app.route("/chat", methods=["POST"])
def chat():
    if not API_KEY:
        return jsonify({"error": "No se detectó OPENROUTER_API_KEY en el entorno de Termux."}), 400

    data = request.get_json(silent=True) or {}
    messages = data.get("messages") or []
    effort = data.get("reasoning_effort", "medium")

    try:
        resp = requests.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL_NAME,
                "messages": messages,
                "reasoning": {"effort": effort, "exclude": False},
            },
            timeout=(20, 180),
        )
        resp.raise_for_status()
        payload = resp.json()
        reply = ((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return jsonify({"reply": reply})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# === SELF_EDIT_ROUTE ===
@app.route("/self-edit", methods=["POST"])
def self_edit():
    data = request.get_json(silent=True) or {}
    instruction = (data.get("instruction") or "").strip()
    if not instruction:
        return jsonify({"ok": False, "error": "Escribe algo despues de /editar."})
    if not API_KEY:
        return jsonify({"ok": False, "error": "No se detecto OPENROUTER_API_KEY."})

    current_code = APP_FILE.read_text(encoding="utf-8")
    prompt = (
        f"Modifica app.py segun esta orden: {instruction}\n"
        "Devuelve el archivo completo dentro de [[FILE:app.py]] y [[/FILE]].\n"
        f"--- CODIGO ACTUAL ---\n{current_code}"
    )

    last_err = None
    content = ""
    for _ in range(2):
        try:
            resp = requests.post(
                OPENROUTER_URL,
                headers={
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json",
                    "Connection": "close",
                },
                json={
                    "model": MODEL_NAME,
                    "messages": [
                        {"role": "system", "content": "Devuelve Python valido completo dentro de [[FILE:app.py]]...[[/FILE]]."},
                        {"role": "user", "content": prompt},
                    ],
                    "reasoning": {"effort": "none", "exclude": True},
                },
                timeout=(20, 240),
            )
            resp.raise_for_status()
            payload = resp.json()
            if "error" in payload:
                err_obj = payload["error"]
                last_err = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
                time.sleep(2)
                continue
            content = ((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            if content:
                break
        except Exception as e:
            last_err = str(e)
            time.sleep(2)

    if not content:
        return jsonify({"ok": False, "error": last_err or "Sin respuesta de OpenRouter."})

    match = re.search(r"\[\[FILE:app\.py\]\]\s*(.*?)\s*\[\[/FILE\]\]", content, re.DOTALL)
    if not match:
        return jsonify({"ok": False, "error": "El modelo no devolvio el bloque [[FILE:app.py]]."})

    new_code = match.group(1).strip() + "\n"
    try:
        compile(new_code, str(APP_FILE), "exec")
    except SyntaxError as se:
        return jsonify({"ok": False, "error": f"SyntaxError bloqueado: {se}"})

    shutil.copy2(APP_FILE, APP_FILE.with_suffix(".py.bak"))
    APP_FILE.write_text(new_code, encoding="utf-8")
    return jsonify({
        "ok": True,
        "message": "app.py actualizado. Deten Flask (CTRL+C), vuelve a ejecutar python ~/nemotron-web/app.py y recarga la pagina."
    })
# === END_SELF_EDIT_ROUTE ===


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
