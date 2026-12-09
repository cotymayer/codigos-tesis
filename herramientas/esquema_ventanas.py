# Esquemas de las ventanas del firmware (seccion 7.6), con una lectura cada 0,1 s.
# Figura 7.3: promedio recortado de 5 lecturas -> W1. Figura 7.4: pendiente de 9 masas -> Q1.
# Los valores de masa son ilustrativos (una rampa con algo de ruido).
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1]))
import numpy as np
import matplotlib.pyplot as plt
from comun import guardar

T, VERDE, GRIS, NAR = 0.1, "#0f8f80", "#9aa5b8", "#d9730d"
t = np.arange(13) * T
m = 10 + 30 * t + np.array([0, .6, -.5, .4, -.3, .5, -.4, .3, -.5, .4, -.2, .5, -.3])
w = np.array([np.sort(m[i - 4:i + 1])[1:-1].mean() for i in range(4, 13)])     # W1..W9, en t de m3..m11


def ejes(ax, n):
    ax.grid(False); ax.set_yticks([]); ax.set_ylabel("Masa")
    ax.set_xticks(t[:n], [f"m$_{{{i + 1}}}$\n{v:.1f}".replace(".", ",") for i, v in enumerate(t[:n])])
    ax.set_xlabel("Lectura y tiempo (s)"); ax.set_ylim(0, 52); ax.set_xlim(-0.08, t[n - 1] + 0.06)


def retardo(ax, x0, x1, y, txt):
    ax.annotate("", xy=(x0, y), xytext=(x1, y), arrowprops=dict(arrowstyle="<->", color=NAR, lw=1.3))
    ax.text((x0 + x1) / 2, y + 1.2, txt, ha="center", color=NAR, fontsize=9)


# ---- Figura 7.3: promedio recortado ----
fig, ax = plt.subplots(figsize=(6.5, 3.6))
ax.axvspan(-0.05, 0.45, color=VERDE, alpha=.1)
ax.text(0.2, 49, "Ventana de 5 lecturas", ha="center", color=VERDE, fontsize=9)
ax.stem(t[:5], m[:5], linefmt=VERDE, markerfmt="o", basefmt=" ").markerline.set_color(VERDE)
ax.stem(t[5:8], m[5:8], linefmt=GRIS, markerfmt="o", basefmt=" ").markerline.set_color(GRIS)
ax.plot(t[2], w[0], "D", color=NAR, ms=8, zorder=5)
ax.annotate("W$_1$: promedio de las 3 centrales\nrepresenta a m$_3$", (t[2], w[0]), (0.02, 33),
            color=NAR, fontsize=9, arrowprops=dict(arrowstyle="->", color=NAR))
ax.annotate("Al llegar m$_5$\nse obtiene W$_1$", (t[4], m[4]), (0.5, 34), color=VERDE, fontsize=9,
            arrowprops=dict(arrowstyle="->", color=VERDE))
retardo(ax, t[2], t[4], 4, "retardo 0,2 s")
ejes(ax, 8)
guardar("esquema_promedio_recortado.png")

# ---- Figura 7.4: pendiente de 9 masas ----
fig, ax = plt.subplots(figsize=(6.5, 3.6))
tw = t[2:11]
a, b = np.polyfit(tw, w, 1)
ax.axvspan(0.15, 1.05, color=VERDE, alpha=.1)
ax.text(0.6, 49, "Ventana de 9 valores de masa", ha="center", color=VERDE, fontsize=9)
ax.stem(tw, w, linefmt=VERDE, markerfmt="o", basefmt=" ").markerline.set_color(VERDE)
for k in range(9):
    ax.text(tw[k], w[k] + 1.5, f"W$_{{{k + 1}}}$", ha="center", color=VERDE, fontsize=8)
ax.plot([0.15, 1.05], a * np.array([0.15, 1.05]) + b, color=NAR, lw=1.2, ls="--")
ax.plot(t[6], a * t[6] + b, "D", color=NAR, ms=8, zorder=5)
ax.annotate("Q$_1$: pendiente de la recta\nrepresenta a m$_7$", (t[6], a * t[6] + b), (0.02, 38),
            color=NAR, fontsize=9, arrowprops=dict(arrowstyle="->", color=NAR))
ax.annotate("Al llegar m$_{13}$\nse obtiene Q$_1$", (t[12], 6), (1.16, 20), color="0.35", fontsize=9, ha="center",
            arrowprops=dict(arrowstyle="->", color="0.35"))
retardo(ax, t[6], t[12], 4, "retardo 0,6 s")
ejes(ax, 13)
guardar("esquema_pendiente.png")
