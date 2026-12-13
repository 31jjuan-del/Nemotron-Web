raise SystemExit(
    "La autoedicion esta deshabilitada temporalmente. "
    "Revisa los cambios del modelo manualmente antes de aplicarlos."
)

import os
import re
import sys
import json
import time
import shutil
import requests

API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
APP_PATH = os.path.expanduser("~/nemotron-web/app.py")
BACKUP_PATH = os.path.expanduser("~/nemotron-web/app.py.bak")

if not API_KEY:
    raise SystemExit("Falta OPENROUTER_API_KEY en el entorno.")

instruction = " ".join(sys.argv[1:]).strip() or (
    "Mejora el diseño visual de la página web (colores, botones, espacio en móvil) "
    "manteniendo las rutas, OPENROUTER_API_KEY y el puerto 5000."
)

with open(APP_PATH, "r", encoding="utf-8") as f:
    current_code = f.read()

shutil.copy2(APP_PATH, BACKUP_PATH)

prompt = (
    f"{instruction}\n\n"
    "Devuelve el archivo completo dentro de:\n"
    "[[FILE:app.py]]\n<codigo>\n[[/FILE]]\n\n"
    f"--- CODIGO ACTUAL ---\n{current_code}"
)

print("Conectando y recibiendo en vivo...", flush=True)
start = time.time()
chunks = []
chars = 0

with requests.post(
    "https://openrouter.ai/api/v1/chat/completions",
    headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    },
    json={
        "model": MODEL,
        "stream": True,
        "messages": [
            {"role": "system", "content": "Eres un desarrollador Python/HTML. Devuelve código completo y limpio."},
            {"role": "user", "content": prompt},
        ],
        "reasoning": {"effort": "none", "exclude": True},
    },
    stream=True,
    timeout=180,
) as r:
    r.raise_for_status()
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        payload = line[6:].strip()
        if payload == "[DONE]":
            break
        try:
            obj = json.loads(payload)
        except Exception:
            continue
        delta = ((obj.get("choices") or [{}])[0].get("delta") or {})
        piece = delta.get("content") or ""
        if piece:
            chunks.append(piece)
            chars += len(piece)
            if chars % 400 < len(piece):
                print(f"... escribiendo ({chars} chars, {int(time.time() - start)}s)", flush=True)

full_text = "".join(chunks)
match = re.search(r"\[\[FILE:[^\]]+\]\]\n?(.*?)\n?\[\[/FILE\]\]", full_text, re.DOTALL)

if not match:
    print("\nNo vino el bloque [[FILE:app.py]]. Respuesta recibida:\n")
    print(full_text[-1500:])
    raise SystemExit(1)

new_code = match.group(1).strip() + "\n"
compile(new_code, APP_PATH, "exec")

with open(APP_PATH, "w", encoding="utf-8") as f:
    f.write(new_code)

print(f"\n¡Listo! app.py actualizado en {int(time.time() - start)}s (respaldo en app.py.bak).")
