# Nemotron Web

Preparación de la primera versión funcional de la aplicación Flask basada en la variante `app.py.bak`. `app.py.bak` y `app.py.clean` se conservan intactos. El archivo `app.py` extraído previamente se conserva byte por byte como `app.py.original`; `app.py` es la nueva copia de trabajo.

## Cambios de esta preparación

- Se mantiene el chat con OpenRouter, el historial, el selector de razonamiento, los adjuntos, la lectura de archivos comprimidos, la generación de archivos y sus descargas.
- Se limita la petición HTTP a 6 MiB, el adjunto a 4 MiB y el contenido de archivos de ZIP a 100 entradas, 128 KiB por archivo y 512 KiB en total. También se limita la respuesta de OpenRouter a 2 MiB y los archivos generados a 512 KiB cada uno.
- Se validan JSON, historial, Base64 y estructura de la respuesta del proveedor. Los errores del proveedor y del almacenamiento se manejan sin devolver detalles sensibles al navegador.
- El HTML de Markdown se sanea con DOMPurify; si esa biblioteca no carga, el contenido se muestra como texto. Se fijaron las versiones de las bibliotecas CDN.
- La autoedición no está expuesta desde la aplicación. El endpoint `/self-edit` no existe en esta copia; `app.py` no permite que el modelo se escriba a sí mismo.
- El script independiente `self_improve.py` queda bloqueado por defecto para impedir que el modelo reemplace código automáticamente.
- Se agregaron dependencias fijadas, ejemplo de entorno, reglas de exclusión y configuración declarativa de Render. La configuración de Render tiene `autoDeploy: false`; no se ha creado ni desplegado un servicio.
- Los archivos creados por la aplicación se guardan bajo `generated_files/`. En Render ese almacenamiento es efímero; los enlaces pueden dejar de funcionar tras reinicios o entre instancias.

## Ejecución local

Desde esta carpeta (`nemotron-web/`):

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edita `.env` y sustituye el valor de `OPENROUTER_API_KEY` por una clave propia de OpenRouter. No la añadas a Git. Arranca la aplicación con:

```bash
python app.py
```

Abre <http://127.0.0.1:5000>. Alternativamente, configura `OPENROUTER_API_KEY` en el entorno sin crear `.env`.

## Pruebas

```bash
pip install -r requirements-dev.txt
pytest -q
```

## Render (sin desplegar)

`../render.yaml` configura el directorio raíz del servicio, la instalación de dependencias y Gunicorn. Al crear un servicio manualmente, configura `OPENROUTER_API_KEY` como variable secreta en Render. El archivo declara `autoDeploy: false`; no subas la clave al repositorio.

Antes de ofrecerlo públicamente faltan, como mínimo, controles de abuso/coste y almacenamiento persistente para descargas. No se debe habilitar la autoedición automática sin un flujo de revisión explícita.
