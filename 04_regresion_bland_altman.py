# Caudal del equipo frente a la referencia del tubo (ensayo dinamico, vaciado L1)
# Seccion 10.3.3 - Tabla 10.5 y figura 10.2
# 1) digitalizamos la curva de caudal del informe PDF de la app
# 2) para cada intervalo entre marcas sacamos el caudal medio del equipo y lo comparamos con el de referencia
# 3) regresion: si el equipo sigue a la referencia en todo el rango (pendiente cerca de 1)
#    Bland-Altman: cuanto se equivoca en promedio (sesgo) y entre que valores caen las diferencias (limites)
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from comun import DATOS, curva_app, guardar

# caudal de referencia de cada intervalo (sale del video, ver 03_ensayo_dinamico.py)
marcas = pd.read_excel(DATOS / "IMG_4573_marcas.xlsx", sheet_name="marcas")
t_ref, vol = marcas.t_s.values, marcas.vol_ml.values           # tiempo desde el destape en que el agua pasa cada marca
Qref = np.round(-np.diff(vol) / np.diff(t_ref), 3)

# curva de caudal de la app
t, q = curva_app("Q")
pd.DataFrame({"t_s": t, "Q_mls": q}).round(3).to_csv(DATOS / "app_caudal_digitalizado.csv", index=False)

# alineacion: el agua tarda en caer del tubo al recipiente (49,5 cm, con la velocidad de salida al destape,
# igual que en 03_ensayo_dinamico.py). La curva de la app arranca (pasa 2 ml/s) cuando llega el agua,
# asi que el destape fue ese tiempo antes.
G_ACEL, H_CAIDA = 9.81, 0.495
v0 = np.sqrt(2 * G_ACEL * marcas.h_cm.values[0] / 100)
T_CAIDA = (-v0 + np.sqrt(v0 ** 2 + 2 * G_ACEL * H_CAIDA)) / G_ACEL
print(f"Tiempo de caída al destape: {T_CAIDA:.3f} s")
i0 = np.argmax(q > 2)
destape = t[i0] - T_CAIDA
print(f"La curva de la app pasa 2 ml/s en t = {t[i0]:.2f} s -> destape en t = {destape:.2f} s del eje de la app")

Qequipo = []
for a, b in zip(t_ref[:-1], t_ref[1:]):
    m = (t >= a + destape + T_CAIDA) & (t <= b + destape + T_CAIDA)     # mismo intervalo, en el eje de la app
    Qequipo.append(np.trapezoid(q[m], t[m]) / (t[m][-1] - t[m][0]))   # caudal medio = area / duracion
Qequipo = np.array(Qequipo)
dif_todos = np.round(Qequipo - Qref, 2)      # diferencia con el valor sin redondear
Qequipo = np.round(Qequipo, 2)

intervalos = [f"{a}→{b}" for a, b in zip(vol[:-1], vol[1:])]
print(f"\nPrimer intervalo ({intervalos[0]}, destape): equipo {Qequipo[0]} | referencia {Qref[0]:.2f} -> queda afuera")
# agua en el aire durante la caida y cuanto baja el caudal medio del primer intervalo
en_aire = Qref[0] * T_CAIDA
print(f"Agua en el aire: {en_aire:.1f} ml -> en los {t_ref[1]:.2f} s del primer intervalo baja el caudal medio {en_aire / t_ref[1]:.1f} ml/s")
print(f"Pico de la curva de la app (impacto del chorro, sin promediar): {q.max():.1f} ml/s")

# sin el primer intervalo (destape)
qr, qe, dif = Qref[1:], Qequipo[1:], dif_todos[1:]
tabla105 = pd.DataFrame({"intervalo_ml": intervalos[1:], "equipo_mls": qe, "referencia_mls": np.round(qr, 2),
                         "diferencia_mls": dif, "dentro_de_1": np.where(np.abs(dif) <= 1, "Sí", "No")})
print("\nTabla 10.5"); print(tabla105.to_string(index=False))

# regresion lineal
pend, ord_ = np.polyfit(qr, qe, 1)
print(f"\nRegresión: Qequipo = {pend:.3f}·Qref {ord_:+.2f}")
print(f"Máxima distancia de la recta a la identidad entre 14 y 19 ml/s: "
      f"{max(abs((pend - 1) * x + ord_) for x in (14, 19)):.2f} ml/s")

# Bland-Altman: sesgo = promedio de las diferencias; limites = sesgo ± 1,96 desvios
sesgo, de = dif.mean(), dif.std(ddof=1)
print(f"Bland-Altman: sesgo {sesgo:+.2f} ml/s, desvío {de:.2f} ml/s, "
      f"límites de concordancia {sesgo - 1.96 * de:+.2f} a {sesgo + 1.96 * de:+.2f} ml/s")

# Figura 10.2
fig, ax = plt.subplots(1, 2, figsize=(10, 4))
g = np.array([13.5, 20])
ax[0].fill_between(g, g - 1, g + 1, color="0.9", lw=0, label="Tolerancia ±1 ml/s")
ax[0].plot(g, g, color="0.3", lw=.8, label="Identidad")
ax[0].plot(g, pend * g + ord_, "--", color="#1f5fa8", lw=1, label=f"Regresión (pendiente {pend:.2f})")
ax[0].scatter(qr, qe, color="#1f5fa8", s=30, zorder=3, label="Intervalos")
ax[0].set(xlabel="Caudal de referencia (ml/s)", ylabel="Caudal del equipo (ml/s)", xlim=g, ylim=g, title="(a) Regresión")
ax[0].legend(loc="upper left", fontsize=8)

prom = (qe + qr) / 2
ax[1].axhspan(-1, 1, color="0.9", lw=0, label="Tolerancia ±1 ml/s")
ax[1].axhline(sesgo, color="#1f5fa8", lw=1.2, label=f"Sesgo {sesgo:+.2f}")
for lim in (sesgo - 1.96 * de, sesgo + 1.96 * de):
    ax[1].axhline(lim, color="#1f5fa8", lw=1, ls="--")
ax[1].plot([], [], color="#1f5fa8", ls="--", label="Límites de concordancia 95 %")
ax[1].scatter(prom, dif, color="#1f5fa8", s=30, zorder=3)
ax[1].set(xlabel="Promedio equipo y referencia (ml/s)", ylabel="Equipo − referencia (ml/s)", ylim=(-1.6, 1.6),
          title="(b) Bland-Altman")
ax[1].legend(loc="lower right", fontsize=8)
plt.suptitle("Figura 10.2")
guardar("figura_10_2.png")
