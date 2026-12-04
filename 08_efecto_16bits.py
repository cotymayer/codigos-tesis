# Que pasa si nos quedamos con 16 bits del HX711 en vez de 24 (pedido de la directora)
# Corremos exactamente el mismo calculo y los mismos graficos de las figuras 10.4 y 10.5,
# una vez con las lecturas de 24 bits (lo que esta en la tesis) y otra borrando los bits 17 a 24.
# Salen 4 figuras: figura_10_4_24bits, figura_10_4_16bits, figura_10_5_24bits, figura_10_5_16bits
import numpy as np
import matplotlib.pyplot as plt
from comun import F_CAL, G, IMG, cargar_ecud, leer_corrida, alinear, pendiente_malla, guardar

AZ, GRIS, COL = "#3b82c4", "#555555", ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"]

# ECUD (no cambia)
ECUD_T, _, ECUD_V = cargar_ecud()
Ev = np.array([alinear(ECUD_T[k], ECUD_V[k]) for k in IMG])
Eq = np.array([pendiente_malla(x) for x in Ev])

print(f"1 paso de 16 bits = 256 cuentas de 24 bits = {256 / F_CAL:.2f} g\n")

for bits in (24, 16):
    URO = {f"H{i}": leer_corrida(i, bits) for i in range(1, 5)}       # con bits=16 se borran los 8 bits menos significativos
    Uv = np.array([alinear(tt, m) for (tt, m) in URO.values()])
    Uq = np.array([pendiente_malla(x) for x in Uv])

    fin = (G >= 12) & (G <= 25)                                       # tramo final, donde esta la oscilacion
    dq = Uq[:, fin] - Eq.mean(0)[fin]
    print(f"{bits} bits | tramo 12-25 s: |ΔQ| máximo {abs(dq).max():.1f} ml/s, desvío de ΔQ {dq.std():.1f} ml/s")

    # Figura 10.4 (mismo grafico que en 06_comparacion_ecud.py)
    fig, ax = plt.subplots(2, 1, figsize=(6.6, 6.2), sharex=True)
    for a in ax:
        a.axvspan(2, 12, color="#e8f3e6", lw=0)
    for j in range(4):
        ax[0].plot(G, Eq[j], color=GRIS, lw=1.6, label="ECUD Ace" if j == 0 else None); ax[1].plot(G, Ev[j], color=GRIS, lw=1.6)
        ax[0].plot(G, Uq[j], color=AZ, lw=1, label="Uroflujómetro" if j == 0 else None); ax[1].plot(G, Uv[j], color=AZ, lw=1)
    ax[0].set(ylabel="Caudal (ml/s)", ylim=(-20, 40), title=f"Figura 10.4 (a) - {bits} bits"); ax[0].legend(loc="upper right")
    ax[1].set(ylabel="Volumen (ml)", xlabel="Tiempo desde el inicio del flujo (s)", xlim=(-1, 30), ylim=(-10, 430), title="(b)")
    guardar(f"figura_10_4_{bits}bits.png")

    # Figura 10.5 (mismo grafico que en 06_comparacion_ecud.py)
    fig, ax = plt.subplots(2, 1, figsize=(6.6, 5.6), sharex=True)
    ax[0].fill_between(G, -1, 1, color="0.85", lw=0, label="±1 ml/s")
    tv = np.maximum(.03 * Ev.mean(0), 2); ax[1].fill_between(G, -tv, tv, color="0.85", lw=0)
    for j, k in enumerate(URO):
        ax[0].plot(G, Uq[j] - Eq.mean(0), color=COL[j], lw=1, label=k); ax[1].plot(G, Uv[j] - Ev.mean(0), color=COL[j], lw=1)
    for a in ax:
        a.axhline(0, color="0.3", lw=.8); a.axvline(2, color="0.3", lw=.8, ls=":"); a.axvline(12, color="0.3", lw=.8, ls=":")
    ax[0].set(ylabel="ΔQ respecto del ECUD (ml/s)", ylim=(-32, 30), title=f"Figura 10.5 (a) - {bits} bits"); ax[0].legend(loc="lower left", ncol=5, fontsize=8)
    ax[1].set(ylabel="ΔV respecto del ECUD (ml)", xlabel="Tiempo desde el inicio del flujo (s)", xlim=(-1, 30), ylim=(-50, 15), title="(b)")
    guardar(f"figura_10_5_{bits}bits.png")

# cuanto cambia la masa al borrar los 8 bits
print()
for i in range(1, 5):
    _, m24 = leer_corrida(i, 24); _, m16 = leer_corrida(i, 16)
    print(f"H{i}: diferencia de masa entre 16 y 24 bits: máximo {abs(m16 - m24).max():.2f} g")
