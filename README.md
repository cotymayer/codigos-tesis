# Códigos de la tesis: uroflujómetro gravimétrico portátil

Este repositorio tiene el código con el que se obtuvieron los resultados del capítulo 10 (validación en banco y comparación con un uroflujómetro clínico) y el firmware definitivo del ESP32 que se describe en el capítulo 7.

- **[PASO_A_PASO.md](PASO_A_PASO.md)**: qué calcula cada script, en qué sección del capítulo 10 se usa y de dónde salen los datos.
- **`01_*.py` a `07_*.py`**: un script por bloque del capítulo, para correr en orden. Imprimen las tablas y guardan las figuras en `figuras/`.
- **`firmware/uroflujometro_esp32/`**: el programa del ESP32 (IDE de Arduino), con factor de calibración de 664,97 cuentas/g.
- **`herramientas/`**: el registro de los mensajes BLE y el marcado del video cuadro a cuadro.

Requisitos: Python 3 con NumPy, pandas, Matplotlib, openpyxl, Pillow y PyMuPDF. Las herramientas de `herramientas/` usan además OpenCV (marcado del video) y bleak (registro BLE).

La aplicación Android está en un repositorio aparte: [uroflujometro](https://github.com/cotymayer/uroflujometro).
