# Capítulo 10: cómo obtuvimos los resultados

Esta carpeta tiene el código con el que sacamos todos los valores, tablas y figuras del capítulo 10, y el firmware del equipo que se describe en el capítulo 7.
Abajo va el hilo de lo que hicimos en cada sección, con el script que lo calcula.

**Cómo correrlo:** abrir la carpeta en VS Code y correr cada script con ▶, en orden del 01 al 08. Cada script imprime sus tablas en la terminal y guarda sus figuras en `figuras/`.

## Qué hay en la carpeta

| Archivo | Secciones | Tablas y figuras |
|---|---|---|
| `01_cono_graduado.py` | 10.1.2 | Tablas 10.1 y 10.2 |
| `02_ensayo_estatico.py` | 10.2 | Tabla 10.3, Figura 10.1 |
| `03_ensayo_dinamico.py` | 10.3.1, 10.3.2, 10.3.5, 10.3.6 | Tablas 10.4, 10.7 y 10.8 |
| `04_regresion_bland_altman.py` | 10.3.3 | Tabla 10.5, Figura 10.2 |
| `05_volumen_acumulado.py` | 10.3.4 | Tabla 10.6 |
| `06_comparacion_ecud.py` | 10.4.1 a 10.4.4 y 10.5.1 | Tablas 10.9 a 10.11, Figuras 10.4, 10.5 y 10.6 |
| `07_ruido_y_procesamiento.py` | 10.5.2 a 10.5.7 | Tablas 10.12 a 10.14, Figuras 10.7 y 10.8 |
| `08_efecto_16bits.py` | Figuras 10.4 y 10.5 con 24 y 16 bits |
| `comun.py` | — | Funciones que usan varios scripts: leer las corridas, digitalizar los gráficos de la app y del ECUD, alinear en el tiempo |
| `datos/` | — | Los datos de los ensayos (ver abajo) |
| `firmware/uroflujometro_esp32/` | Capítulo 7 | El programa del ESP32 (versión definitiva). Se abre con el IDE de Arduino. Factor de calibración 664,97 cuentas/g |
| `herramientas/` | — | Lo que usamos para registrar datos: `logger_ble.py` (guarda lo que manda el ESP32) y `marcar_video_v2.py` (marca el video cuadro a cuadro) |

Dentro de cada script, cada parte está marcada con el número de sección del capítulo.

## De dónde salen los datos

| Dato | Cómo lo obtuvimos | Dónde está |
|---|---|---|
| Pesadas del cono, ensayo estático y pesadas del recipiente en el hospital | Balanza; anotadas en la planilla de validación | Escritas dentro de `01`, `02` y `06` |
| Altura de las marcas del tubo | Medidas con regla | `datos/calibracion_tubo.xlsx` |
| Video del vaciado (IMG_4573) | Filmamos el tubo con un cronómetro al lado. Con `marcar_video_v2.py` anotamos el cuadro en que el agua pasa cada marca y las lecturas del cronómetro | `datos/IMG_4573_marcas.xlsx`, `datos/IMG_4573_reloj.csv` |
| Informes de la app de los vaciados L1 a L5 (30/10) | PDF que genera la app al terminar cada medición | `datos/app/corrida1..5_equipo.pdf` |
| Lecturas crudas del uroflujómetro en el hospital, H1 a H4 (05/11) | Registradas por BLE con `logger_ble.py` (líneas `RAW,ms,cuentas`) | `datos/corrida1..4_corrida1.txt` |
| Curvas del ECUD Ace, P1 a P4 | Imágenes exportadas por el programa del ECUD | `datos/ecud/*.bmp` |

---

## 10.1 Preparación del banco
**10.1.2 Calibración del tubo graduado** (`01_cono_graduado.py`)
- Llenamos el cono hasta cada marca tres veces y pesamos el agua. Sacamos el promedio y el desvío por marca → **Tabla 10.1**.
- Medimos la altura de cada marca sobre la salida del tubo → **Tabla 10.2**.

## 10.2 Ensayo estático (`02_ensayo_estatico.py`)
- Pusimos masas conocidas de 150 a 500 g y anotamos tres lecturas del equipo para cada una.
- Calculamos el error (lectura − masa) y lo comparamos con la tolerancia de la ICS (3 % o 2 ml, la mayor) → **Tabla 10.3** y **Figura 10.1**.

## 10.3 Ensayo dinámico
**10.3.1 Base de tiempo del video** (`03_ensayo_dinamico.py`)
- El video tiene un tramo a velocidad normal y otro en cámara lenta.
- Con las lecturas del cronómetro filmado buscamos en qué cuadros cambia la velocidad y cuánto dura cada cuadro, con un ajuste por mínimos cuadrados.
- Con eso sabemos el tiempo real de cada cuadro y, por lo tanto, el instante en que el agua pasa cada marca.

**10.3.2 Caudal de referencia y verificación con Torricelli** (`03_ensayo_dinamico.py`)
- **Caudal de referencia:** volumen entre dos marcas dividido el tiempo entre esas dos marcas → **Tabla 10.4**. La incertidumbre sale de la duración del cuadro.
- **Verificación:** ajustamos Q = K·√h sin el primer intervalo. De K sacamos el coeficiente de descarga, Cd = 0,65. Chequeamos que la diferencia entre el caudal medido y el del ajuste quede dentro de la incertidumbre del volumen.
- **Tiempo de caída del chorro**, desde la salida del tubo hasta el recipiente: 0,16 s. Lo usamos para alinear la referencia con el equipo.

**10.3.3 Caudal del equipo frente a la referencia** (`04_regresion_bland_altman.py`)
1. Digitalizamos la curva de caudal del informe PDF de L1: tomamos los píxeles azules de la curva y los pasamos a tiempo y caudal con la escala de los ejes.
2. Alineamos los tiempos. La curva de la app arranca cuando llega el agua, así que el destape fue un tiempo de caída antes.
3. Para cada intervalo entre marcas, calculamos el caudal medio del equipo y le restamos el de referencia. El primer intervalo (el destape) queda afuera: calculamos cuánta agua está en el aire durante la caída y cuánto baja eso el caudal medio de ese intervalo → **Tabla 10.5**.
4. Con esas diferencias:
   - **Regresión:** muestra si el equipo sigue a la referencia en todo el rango. Da pendiente 0,984.
   - **Bland-Altman:** muestra cuánto se equivoca en promedio y entre qué valores caen las diferencias. Da sesgo +0,22 ml/s y límites de concordancia de −0,66 a +1,10 ml/s → **Figura 10.2**.

**10.3.4 Volumen acumulado durante el vaciado** (`05_volumen_acumulado.py`)
- Digitalizamos la curva de volumen del mismo PDF.
- Cuando el agua pasa una marca, ya salieron (400 − marca) ml. Lo comparamos con el volumen que mostraba la app en ese instante, corrido por el tiempo de caída → **Tabla 10.6**.

**10.3.5 Parámetros clínicos frente a la referencia** (`03_ensayo_dinamico.py`)
- Comparamos el Vvoid, Qmax y Qave que informó la app en L1 con la referencia:
  - el volumen cargado;
  - el caudal de Torricelli al destape y el del primer intervalo;
  - 400 ml dividido el tiempo de flujo del video.
- → **Tabla 10.7**.

**10.3.6 Volumen evacuado y repetibilidad** (`03_ensayo_dinamico.py`)
- Leemos los parámetros de los cinco informes PDF (L1 a L5) y calculamos media y desvío → **Tabla 10.8**.

## 10.4 Comparación con un uroflujómetro clínico
**10.4.1 Método** (`06_comparacion_ecud.py` y `comun.py`)
- **Nuestro equipo:** pasamos las cuentas crudas a gramos. Usamos el factor de 664,97 cuentas/g y, como tara, la mediana de las 10 primeras lecturas con el recipiente vacío.
- **ECUD:** digitalizamos sus imágenes. La curva roja es el caudal y la amarilla el volumen.
- **Alineación:** ponemos t = 0 cuando el volumen pasa los 5 ml.
- **Caudal:** lo calculamos igual para los dos equipos, con la pendiente de 11 muestras cada 0,1 s.

**10.4.2 Volumen recogido e informe del equipo clínico**
- Comparamos lo digitalizado con lo que muestra la pantalla del ECUD → **Tabla 10.9**.
- Imprimimos las pesadas del recipiente de cada ensayo.
- La **Figura 10.3** es una captura de su programa, no sale de código.

**10.4.3 Tramo analizado**
- Calculamos el inicio de la oscilación: el primer instante después de 2 s en que la diferencia de caudal pasa 1 ml/s. Por eso analizamos entre 2 y 12 s.
- Comparamos caudal y volumen de los dos equipos entre 2 y 12 s → **Tabla 10.10**.
- Las curvas superpuestas son la **Figura 10.4**, y la diferencia de cada ensayo contra la media del ECUD es la **Figura 10.5**.
- El volumen de cada ensayo a los 12 s, antes de la oscilación, es la **Figura 10.6**.

**10.4.4 Caudal máximo**
- Comparamos el caudal en la meseta, a los 2 y a los 12 s → **Tabla 10.11**.
- También imprimimos el pico de nuestro equipo en los primeros 2 s.

## 10.5 Análisis de la señal y definición del procesamiento del caudal
**10.5.1 Lecturas crudas e integridad de la transmisión** (`06_comparacion_ecud.py`)
- Contamos las lecturas de cada ensayo y el intervalo entre ellas, para ver si se perdió alguna por BLE.

**10.5.2 Ruido de la señal** (`07_ruido_y_procesamiento.py`)
- Medimos el desvío de la masa y del caudal sin procesar en reposo y durante el vaciado, entre 2 y 12 s, sacando la tendencia → **Tabla 10.12**.
- La **Figura 10.7** es el caudal de H4 sin procesar.

**10.5.3 y 10.5.4 Criterios y opciones de procesamiento** (`07_ruido_y_procesamiento.py`)
- Probamos seis formas de sacar el caudal de la masa:
  - diferencia entre lecturas;
  - media móvil de 1 s;
  - pendiente de 9 lecturas;
  - promedio recortado de 5 + pendiente de 9;
  - Butterworth de 1,25 Hz sin desfase;
  - Butterworth de 1 Hz causal.
- Comparamos ruido y retardo → **Tabla 10.13**.
- **Respuesta en frecuencia:** a cada opción le damos una masa cuyo caudal es una senoide y medimos cuánta amplitud conserva → **Figura 10.8**. El corte del procesamiento adoptado es 0,61 Hz. El de la diferencia entre lecturas (4,65 Hz) va en la tabla pero no en la figura.

**10.5.5 y 10.5.6 Butterworth en el equipo y procesamiento adoptado**
- Las **Figuras 10.9 y 10.10** son capturas de informes de la app, no salen de código.

**10.5.7 Efecto sobre los parámetros clínicos** (`07_ruido_y_procesamiento.py`)
- Calculamos el Qmax según la ICS (promedio de 2 s) con el procesamiento adoptado y con Butterworth, y lo comparamos con el ECUD → **Tabla 10.14**.
- También comparamos cuánto cambia el Qmax entre opciones si se toma el pico sin promediar y si se toma el promedio de 2 s.

## Adicional: efecto de usar 16 bits (`08_efecto_16bits.py`)
- Corrimos el mismo código de las Figuras 10.4 y 10.5 dos veces: con las lecturas de 24 bits (lo de la tesis) y borrando los 8 bits menos significativos (bits 17 a 24) → `figuras/figura_10_4_24bits.png`, `figura_10_4_16bits.png`, `figura_10_5_24bits.png` y `figura_10_5_16bits.png`.
- **Resultado:** las figuras dan iguales.
- **Por qué:** un paso de 16 bits equivale a 0,38 g y la oscilación del tramo final es de decenas de gramos, así que la oscilación no viene de esos bits.
