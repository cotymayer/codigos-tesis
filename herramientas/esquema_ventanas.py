# Esquema de las ventanas del firmware (seccion 7.6): que lectura representa cada valor y cuando se calcula.
# Promedio recortado de 5 lecturas y pendiente de 9 masas, con una lectura cada 0,1 s.
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parents[1]))
import matplotlib.pyplot as plt
from comun import guardar

T = 0.1
fig, ax = plt.subplots(figsize=(7.5, 3.4))
ax.grid(False); ax.spines["left"].set_visible(False); ax.set_yticks([])
filas = {"Lecturas de\nla celda": 2, "Masa W\n(promedio\nrecortado)": 1, "Caudal Q\n(pendiente)": 0}
for nom, y in filas.items():
    ax.text(-0.17, y, nom, ha="right", va="center", fontsize=9)
    ax.axhline(y, color="0.85", lw=.8, zorder=0)

# lecturas m1..m13
for i in range(13):
    ax.plot(i * T, 2, "o", color="gray", ms=6)
    ax.text(i * T, 2.22, f"m$_{{{i + 1}}}$", ha="center", fontsize=8)

# ventana de 5 lecturas -> W1 en m3, calculado al llegar m5
ax.add_patch(plt.Rectangle((-0.04, 1.85), 0.48, 0.3, fill=False, ec="C0", lw=1.2))
for i in range(9):
    ax.plot((i + 2) * T, 1, "o", color="C0", ms=6, alpha=1 if i == 0 else .35)
    ax.text((i + 2) * T, 0.72, f"W$_{{{i + 1}}}$", ha="center", fontsize=8, color="C0")
ax.annotate("", xy=(0.2, 1.1), xytext=(0.2, 1.85), arrowprops=dict(arrowstyle="->", color="C0"))

# ventana de 9 masas -> Q1 en m7, calculado al llegar m13
ax.add_patch(plt.Rectangle((0.16, 0.85), 0.88, 0.3, fill=False, ec="C1", lw=1.2))
ax.plot(0.6, 0, "o", color="C1", ms=7)
ax.text(0.6, -0.28, "Q$_1$", ha="center", fontsize=8, color="C1")
ax.annotate("", xy=(0.6, 0.1), xytext=(0.6, 0.62), arrowprops=dict(arrowstyle="->", color="C1"))

# lectura con la que se obtiene cada valor
ax.plot(0.4, 2, "o", mfc="none", mec="C0", ms=11, mew=1.5)
ax.plot(1.2, 2, "o", mfc="none", mec="C1", ms=11, mew=1.5)
ax.text(0.47, 1.62, "W$_1$ se obtiene al llegar m$_5$\ny representa a m$_3$", fontsize=8, color="C0")
ax.text(0.68, 0.05, "Q$_1$ se obtiene al llegar m$_{13}$\ny representa a m$_7$", fontsize=8, color="C1")
ax.set_xlim(-0.1, 1.3); ax.set_ylim(-0.5, 2.45)
ax.set_xticks([i * T for i in range(13)], [f"{i * T:.1f}".replace(".", ",") for i in range(13)], fontsize=8)
ax.set_xlabel("Tiempo (s)")
guardar("esquema_ventanas.png")
