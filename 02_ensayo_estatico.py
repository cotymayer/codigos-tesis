# Ensayo estatico: ponemos masas conocidas y comparamos con lo que lee el equipo
# Seccion 10.2 - Tabla 10.3 y figura 10.1
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from comun import guardar

# lecturas del equipo (ml) para cada masa pesada en balanza (g)
ESTATICO = {150: [151.4, 151.2, 151.2], 200: [200.8, 200.7, 200.6], 300: [300.0, 301.1, 301.2],
            400: [401.5, 401.1, 401.1], 500: [502.0, 501.6, 501.4]}

filas = []
for masa, lect in ESTATICO.items():
    l = np.array(lect)
    filas.append({"masa_g": masa, "lectura1": l[0], "lectura2": l[1], "lectura3": l[2],
                  "media_ml": l.mean(), "error_medio_ml": l.mean() - masa,
                  "desvio_ml": l.std(ddof=1), "tolerancia_ml": max(0.03 * masa, 2)})   # ICS: 3 % o 2 ml
est = pd.DataFrame(filas)
print("Tabla 10.3"); print(est.round(2).to_string(index=False))

todos = np.concatenate([np.array(l) - m for m, l in ESTATICO.items()])
print(f"\nError medio de los 15 puntos: {todos.mean():+.1f} ml | mayor error: {todos.max():+.1f} ml")

# Figura 10.1: error de cada lectura con la banda de tolerancia
fig, ax = plt.subplots(figsize=(7, 3.5))
x = np.linspace(100, 540, 200)
ax.fill_between(x, -np.maximum(.03 * x, 2), np.maximum(.03 * x, 2), color="0.9", lw=0, label="Tolerancia ICS")
for j, (m, l) in enumerate(ESTATICO.items()):
    ax.scatter([m] * 3, np.array(l) - m, color="#1f5fa8", s=26, zorder=3, label="Medición del equipo" if j == 0 else None)
ax.axhline(0, color="0.3", lw=.8)
ax.set(xlabel="Masa en balanza (g)", ylabel="Error de volumen (ml)", xlim=(120, 530), ylim=(-17, 17), xticks=list(ESTATICO))
ax.legend(loc="lower left", ncol=2); ax.set_title("Figura 10.1")
guardar("figura_10_1.png")
