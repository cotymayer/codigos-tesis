# Comparacion con el uroflujometro clinico ECUD Ace (ensayo en el hospital)
# Secciones 10.4.2 a 10.4.5 (y 10.5.1) - Tablas 10.9 a 10.12, figuras 10.4, 10.5 y 10.6
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from comun import IMG, PANTALLA, FS, G, curva_ecud, cargar_ecud, leer_corrida, alinear, pendiente_malla, guardar

# ---- 10.4.2 ECUD: chequeamos la digitalizacion contra lo que muestra su pantalla (tabla 10.9) ----
filas = []
for k, f_img in IMG.items():
    tg, qg, vol, v_am = curva_ecud(f_img)
    con = np.where(qg > 0.2)[0]                 # muestras con flujo
    filas.append({"prueba": k, "vol_integrado": vol[-1], "vol_curva_amarilla": v_am, "vol_pantalla": PANTALLA[k][0],
                  "pico_digit": qg.max(), "pico_pantalla": PANTALLA[k][1],
                  "t_Qmax_digit": (np.argmax(qg) - con[0]) / FS, "t_Qmax_pantalla": PANTALLA[k][3],
                  "t_flujo_digit": (con[-1] - con[0]) / FS, "t_flujo_pantalla": PANTALLA[k][4]})
print("Tabla 10.9: digitalizado frente a la pantalla del ECUD")
print(pd.DataFrame(filas).round(1).to_string(index=False))

ECUD_T, ECUD_Q, ECUD_V = cargar_ecud()

# ---- 10.5.1 nuestro equipo: lecturas crudas de H1 a H4 (y si se perdio alguna por BLE) ----
URO = {f"H{i}": leer_corrida(i) for i in range(1, 5)}
print()
for k, (tt, m) in URO.items():
    d_ms = np.diff(tt) * 1000
    print(f"{k}: {len(tt)} lecturas en {tt[-1] - tt[0]:.1f} s | intervalo {d_ms.min():.0f} a {d_ms.max():.0f} ms"
          f" (medio {d_ms.mean():.1f}) | {1000 / d_ms.mean():.2f} lecturas/s | intervalos > 150 ms: {(d_ms > 150).sum()}")

# ---- 10.4.1 y 10.4.3 alineamos los dos equipos en el inicio del flujo y calculamos el caudal igual para ambos ----
Ev = np.array([alinear(ECUD_T[k], ECUD_V[k]) for k in IMG])
Uv = np.array([alinear(tt, m) for (tt, m) in URO.values()])
Eq = np.array([pendiente_malla(x) for x in Ev])
Uq = np.array([pendiente_malla(x) for x in Uv])


def tramo(vol, a, b):
    sel = (G >= a) & (G <= b)
    return np.polyfit(G[sel], vol[sel], 1)[0]


# ---- 10.4.3 tramo estable: caudal y volumen entre 2 y 12 s (tabla 10.10) ----
print("\nTabla 10.10 (media de cuatro ensayos por equipo)")
for nom, fn in [("Caudal 2-4 s", lambda x: tramo(x, 2, 4)), ("Caudal 5-10 s", lambda x: tramo(x, 5, 10)),
                ("Caudal 10-12 s", lambda x: tramo(x, 10, 12)), ("Volumen a 10 s", lambda x: np.interp(10, G, x)),
                ("Volumen a 12 s", lambda x: np.interp(12, G, x))]:
    u = np.array([fn(x) for x in Uv]); e = np.array([fn(x) for x in Ev])
    tol = max(0.03 * e.mean(), 1 if "Caudal" in nom else 2)
    print(f"  {nom:15s} uroflujómetro {u.mean():7.2f} (DE {u.std(ddof=1):.2f}) | ECUD {e.mean():7.2f} (DE {e.std(ddof=1):.2f})"
          f" | diferencia {u.mean() - e.mean():+.2f} ({100 * (u.mean() - e.mean()) / e.mean():+.1f} %) | tolerancia ±{tol:.1f}")

# ---- 10.4.4 caudal en la meseta, a los 2 y a los 12 s (tabla 10.11) ----
print("\nTabla 10.11 (caudal en la meseta)")
for ti in (2, 12):
    u, e = np.interp(ti, G, Uq.mean(0)), np.interp(ti, G, Eq.mean(0))
    print(f"  a los {ti} s: uroflujómetro {u:.2f} ml/s | ECUD {e:.2f} ml/s | diferencia {u - e:+.2f} ml/s")


# ---- 10.4.3 Figura 10.4: curvas de los dos equipos ----
AZ, GRIS, COL = "#3b82c4", "#555555", ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"]

fig, ax = plt.subplots(2, 1, figsize=(6.6, 6.2), sharex=True)
for a in ax:
    a.axvspan(2, 12, color="#e8f3e6", lw=0)       # tramo que comparamos
for j in range(4):
    ax[0].plot(G, Eq[j], color=GRIS, lw=1.6, label="ECUD Ace" if j == 0 else None); ax[1].plot(G, Ev[j], color=GRIS, lw=1.6)
    ax[0].plot(G, Uq[j], color=AZ, lw=1, label="Uroflujómetro" if j == 0 else None); ax[1].plot(G, Uv[j], color=AZ, lw=1)
ax[0].set(ylabel="Caudal (ml/s)", ylim=(-20, 40), title="Figura 10.4 (a)"); ax[0].legend(loc="upper right")
ax[1].set(ylabel="Volumen (ml)", xlabel="Tiempo desde el inicio del flujo (s)", xlim=(-1, 30), ylim=(-10, 430), title="(b)")
guardar("figura_10_4.png")

# ---- 10.4.3 Figura 10.5: diferencia de cada ensayo nuestro contra la media del ECUD ----
fig, ax = plt.subplots(2, 1, figsize=(6.6, 5.6), sharex=True)
ax[0].fill_between(G, -1, 1, color="0.85", lw=0, label="±1 ml/s")
tv = np.maximum(.03 * Ev.mean(0), 2); ax[1].fill_between(G, -tv, tv, color="0.85", lw=0)
for j, k in enumerate(URO):
    ax[0].plot(G, Uq[j] - Eq.mean(0), color=COL[j], lw=1, label=k); ax[1].plot(G, Uv[j] - Ev.mean(0), color=COL[j], lw=1)
for a in ax:
    a.axhline(0, color="0.3", lw=.8); a.axvline(2, color="0.3", lw=.8, ls=":"); a.axvline(12, color="0.3", lw=.8, ls=":")
ax[0].set(ylabel="ΔQ respecto del ECUD (ml/s)", ylim=(-32, 30), title="Figura 10.5 (a)"); ax[0].legend(loc="lower left", ncol=5, fontsize=8)
ax[1].set(ylabel="ΔV respecto del ECUD (ml)", xlabel="Tiempo desde el inicio del flujo (s)", xlim=(-1, 30), ylim=(-50, 15), title="(b)")
guardar("figura_10_5.png")

# ---- 10.4.5 Tramo final: volumen a los 12 s, inicio de la oscilacion y volumen final (tabla 10.12) ----
# pesadas del recipiente lleno del 05/11 (planilla de validacion): recipiente vacio 84 g, 3 pesadas para 4 corridas
URO_PESADO, RECIPIENTE_VACIO = [484, 482, 483], 84
pesada = np.mean(URO_PESADO) - RECIPIENTE_VACIO
e12 = np.array([np.interp(12, G, x) for x in Ev]); me12 = e12.mean()
u12 = np.array([np.interp(12, G, x) for x in Uv])
dq = Uq - Eq.mean(0)
INICIO, VFIN = {}, {}
print(f"\nTabla 10.12 (media del ECUD a los 12 s: {me12:.1f} ml; agua recogida segun pesada: {pesada:.0f} g)")
for j, (k, (tt, m)) in enumerate(URO.items()):
    INICIO[k] = G[np.where((G > 2) & (np.abs(dq[j]) > 1))[0][0]]     # primer instante despues de 2 s en que |ΔQ| pasa 1 ml/s
    VFIN[k] = m[-20:].mean()                                         # promedio de las ultimas 20 lecturas
    print(f"  {k}: V12 {u12[j]:.1f} ml ({100 * (u12[j] - me12) / me12:+.1f} % vs ECUD) | inicio oscilación {INICIO[k]:.1f} s"
          f" | V final {VFIN[k]:.1f} ml ({100 * (VFIN[k] - pesada) / pesada:+.1f} % vs pesada)")

# ---- 10.4.5 Figura 10.6 ----
fig, ax = plt.subplots(1, 2, figsize=(8.5, 3.5))
ax[0].axhspan(me12 * .97, me12 * 1.03, color="0.88", lw=0, label="Media del ECUD ± 3 %"); ax[0].axhline(me12, color="0.3", lw=.8)
ax[0].scatter(range(4), u12, color=AZ, s=34, zorder=3, label="Uroflujómetro")
ax[0].scatter(range(5, 9), e12, color="#ff7f0e", marker="s", s=34, zorder=3, label="ECUD Ace")
ax[0].set_xticks(list(range(4)) + list(range(5, 9))); ax[0].set_xticklabels(list(URO) + list(IMG))
ax[0].set(ylabel="Volumen a los 12 s (ml)", ylim=(232, 262), title="Figura 10.6 (a)"); ax[0].legend(loc="lower left", fontsize=8)
ax[0].grid(axis="x", visible=False)
ax[1].axhspan(pesada * .97, pesada * 1.03, color="0.88", lw=0, label="Agua recogida ± 3 %"); ax[1].axhline(pesada, color="0.3", lw=.8)
for k in URO:
    ax[1].scatter(INICIO[k], VFIN[k], color=AZ, s=34, zorder=3)
    ax[1].annotate(k, (INICIO[k], VFIN[k]), xytext=(5, 2), textcoords="offset points", fontsize=9)
ax[1].set(xlabel="Inicio de la oscilación (s)", ylabel="Volumen final (ml)", xlim=(11.5, 17.5), ylim=(360, 412), title="(b)")
ax[1].legend(loc="lower right", fontsize=8)
guardar("figura_10_6.png")
