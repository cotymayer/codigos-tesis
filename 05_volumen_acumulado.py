# Volumen acumulado del equipo frente a la referencia del tubo (ensayo dinamico, vaciado L1)
# Seccion 10.3.4 - Tabla 10.6
# Cuando el agua pasa una marca del tubo, ya salieron (400 - marca) ml. Comparamos eso con el volumen
# que mostraba la app en ese momento (curva V(t) del informe PDF, digitalizada).
import numpy as np
import pandas as pd
from comun import DATOS, curva_app

DENSIDAD = 0.998           # g/ml, agua a temperatura ambiente
V_CARGADO = 400
G_ACEL, H_CAIDA = 9.81, 0.5
DESTAPE = -0.08            # destape en el eje de la app (sale de 04_regresion_bland_altman.py)

marcas = pd.read_excel(DATOS / "IMG_4573_marcas.xlsx", sheet_name="marcas")
t_ref, vol, h = marcas.t_s.values, marcas.vol_ml.values, marcas.h_cm.values / 100

# curva de volumen de la app
t, V = curva_app("V")
pd.DataFrame({"t_s": t, "V_ml": V}).round(2).to_csv(DATOS / "app_volumen_digitalizado.csv", index=False)

# tiempo de caida del agua desde la salida hasta el recipiente, para la altura de agua de cada marca
v0 = np.sqrt(2 * G_ACEL * h)
t_caida = (-v0 + np.sqrt(v0 ** 2 + 2 * G_ACEL * H_CAIDA)) / G_ACEL

t_app = t_ref + DESTAPE + t_caida                   # instante en que esa agua llega al recipiente, en el eje de la app
V_ref = (V_CARGADO - vol) / DENSIDAD                # volumen que ya salio del tubo (en ml de la balanza)
V_equipo = np.interp(t_app, t, V)

tabla = pd.DataFrame({"tiempo_s": np.round(t_app, 1), "equipo_ml": np.round(V_equipo, 1), "referencia_ml": np.round(V_ref, 0),
                      "diferencia_ml": np.round(V_equipo - V_ref, 1), "tolerancia_ml": np.round(np.maximum(0.03 * V_ref, 2), 1)})
tabla = tabla.iloc[1:]                              # la primera fila es el destape (0 ml)
print("Tabla 10.6"); print(tabla.to_string(index=False))
print(f"Final: equipo {V[-30:].mean():.0f} ml | referencia {V_CARGADO} ml | tolerancia ±{0.03 * V_CARGADO:.1f} ml")
