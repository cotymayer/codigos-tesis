# Cono graduado: cuanto pesa el agua en cada marca y a que altura esta cada marca
# Seccion 10.1.2 - Tablas 10.1 y 10.2
import pandas as pd
from comun import DATOS

# masas pesadas en balanza (g), tres llenados por marca (planilla de validacion)
cono = pd.DataFrame({"marca_ml": [100, 80, 60, 30, 10],
                     "llenado1_g": [99.02, 76.30, 59.87, 30.63, 9.29],
                     "llenado2_g": [98.81, 77.34, 59.66, 30.39, 9.09],
                     "llenado3_g": [98.53, 77.15, 59.50, 30.06, 8.99]})
ll = cono[["llenado1_g", "llenado2_g", "llenado3_g"]]
cono["media_g"] = ll.mean(axis=1)
cono["diferencia_ml"] = cono.media_g - cono.marca_ml
cono["desvio_g"] = ll.std(axis=1, ddof=1)
print("Tabla 10.1"); print(cono.round(2).to_string(index=False))

# alturas de las marcas del tubo
alturas = pd.read_excel(DATOS / "calibracion_tubo.xlsx", sheet_name="Toricelli")
print("\nTabla 10.2"); print(alturas.to_string(index=False))
