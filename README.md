# PO Translator Mac

App de escritorio para macOS que traduce archivos `.po` (gettext) a cualquier idioma, hecha con Python y PyObjC.

## Características

- Elige un archivo `.po` y el idioma destino desde una interfaz nativa de macOS.
- Traduce todas las cadenas con Google Translate (sin necesidad de API key).
- Traduce en paralelo (varias peticiones a la vez) para ir rápido incluso con archivos grandes.
- Deduplica textos repetidos (incluyendo variantes con espacios de más) para no traducir la misma cadena dos veces.
- Conserva comentarios, flags (`fuzzy`, etc.) y formas plurales del `.po` original.
- Guarda el resultado junto al archivo original como `nombre.<código_idioma>.po`.

## Requisitos

- Python 3.9+
- [PyObjC](https://pyobjc.readthedocs.io/)
- [polib](https://polib.readthedocs.io/)
- [deep-translator](https://github.com/nidhaloff/deep-translator)

## Ejecutar desde código fuente

```bash
python3 -m venv venv
source venv/bin/activate
pip install pyobjc-framework-Cocoa polib deep-translator
python3 po_translator.py
```

## Generar la app de macOS (.app)

```bash
source venv/bin/activate
pip install py2app
python3 setup.py py2app
```

La app resultante estará en `dist/Traductor PO.app`.

> Nota: al no estar firmada con una cuenta de Apple Developer, macOS puede
> mostrar un aviso de seguridad al abrirla. Haz clic derecho → "Abrir" la
> primera vez, o ve a Ajustes del Sistema → Privacidad y Seguridad → "Abrir
> de todas formas".
