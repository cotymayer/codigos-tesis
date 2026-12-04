# Ensayo dinamico en banco: vaciamos el tubo por el orificio y lo filmamos con un cronometro al lado.
# Del video sacamos el caudal de referencia y lo verificamos con Torricelli.
# Secciones 10.3.1, 10.3.2, 10.3.5 y 10.3.6 - Tabla 10.4, tiempo de caida del chorro, tablas 10.7 y 10.8
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from comun import DATOS, guardar

# ---- 10.3.1 Base de tiempo del video ----
# el video tiene un tramo a velocidad normal y otro en camara lenta. Con las lecturas del
# cronometro filmado buscamos en que cuadros cambia la velocidad y cuanto dura cada cuadro.
reloj = pd.read_csv(DATOS / "IMG_4573_reloj.csv")
f, y = reloj.cuadro.values.astype(float), reloj.t_reloj_s.values
FPS_ARCHIVO, N_CUADROS = 30.0, 2600
r1 = 1 / FPS_ARCHIVO               # duracion de un cuadro a velocidad normal


def evaluar(B1, B2s):
    # ajusta t = t0 + r1*(cuadros normales) + r2*(cuadros lentos) para un B1 y varios B2
    B2 = np.atleast_1d(B2s)[:, None]
    xs = np.clip(f - B1, 0, B2 - B1)                     # cuadros lentos hasta cada lectura
    xn = np.minimum(f, B1) + np.maximum(f - B2, 0)       # cuadros normales hasta cada lectura
    z = y - r1 * xn
    xm, zm = xs.mean(1, keepdims=True), z.mean(1, keepdims=True)
    sxx = ((xs - xm) ** 2).sum(1)
    r2 = np.where(sxx > 0, ((xs - xm) * (z - zm)).sum(1) / np.where(sxx > 0, sxx, 1), r1)
    t0 = zm[:, 0] - r2 * xm[:, 0]
    res = z - t0[:, None] - r2[:, None] * xs
    return (res ** 2).sum(1), r2, t0


mejor = (np.inf, 0, N_CUADROS)
def buscar(b1s, b2_de):
    global mejor
    for B1 in b1s:
        B2 = b2_de(B1); s, _, _ = evaluar(B1, B2); k = s.argmin()
        if s[k] < mejor[0]:
            mejor = (s[k], B1, int(B2[k]))

buscar(range(0, N_CUADROS, 4), lambda B1: np.arange(B1, N_CUADROS + 1, 4))          # primero de a 4 cuadros
_, b1, b2 = mejor
buscar(range(max(0, b1 - 4), b1 + 5), lambda B1: np.arange(max(B1, b2 - 4), b2 + 5))  # despues fino, cuadro a cuadro
s, B1, B2 = mejor
_, r2, t0 = evaluar(B1, B2); r2, t0 = r2[0], t0[0]
print(f"Velocidad normal hasta el cuadro {B1}; cámara lenta hasta el {B2}")
print(f"Cuadros por segundo real en el tramo lento: {1 / r2:.1f}  (cámara lenta x{r1 / r2:.2f})")
print(f"Residuo del ajuste: {np.sqrt(s / len(f)):.3f} s")


def tiempo_real(c):
    c = np.asarray(c, float)
    return t0 + r1 * (np.minimum(c, B1) + np.maximum(c - B2, 0)) + r2 * np.clip(c - B1, 0, B2 - B1)

cc = np.arange(0, 2550)
plt.figure(figsize=(6.5, 3.2)); plt.plot(cc, tiempo_real(cc), lw=1, label="Modelo ajustado")
plt.plot(f, y, "o", ms=3, label="Lecturas del cronómetro")
plt.xlabel("Cuadro del video"); plt.ylabel("Tiempo real (s)"); plt.legend()
guardar("base_de_tiempo_video.png")

# tiempo de cada marca medido desde el destape
marcas = pd.read_excel(DATOS / "IMG_4573_marcas.xlsx", sheet_name="marcas")
CUADRO_DESTAPE = 59
marcas["t_s"] = tiempo_real(marcas.cuadro) - tiempo_real(CUADRO_DESTAPE)


# ---- 10.3.2 Caudal de referencia y Torricelli (tabla 10.4) ----
G_ACEL = 9.81
D_ORIFICIO_MM, H_CAIDA_CM = 4.0, 49.5

t, V, h = marcas.t_s.values, marcas.vol_ml.values, marcas.h_cm.values
dV, dt = -np.diff(V), np.diff(t)
Qref = dV / dt                                                  # volumen entre marcas / tiempo entre marcas
h_media = ((np.sqrt(h[:-1]) + np.sqrt(h[1:])) / 2) ** 2       # altura que da el caudal medio en Torricelli
dc = marcas.dt_cuadro_s.values                                 # cuanto dura el cuadro de cada marca
errQ = Qref * np.sqrt(dc[:-1] ** 2 + dc[1:] ** 2) / dt         # incertidumbre por no saber el instante exacto

ref = pd.DataFrame({"intervalo_ml": [f"{a}→{b}" for a, b in zip(V[:-1], V[1:])], "inicio_s": t[:-1], "fin_s": t[1:],
                    "duracion_s": dt, "h_media_cm": h_media, "Qref_mls": Qref, "incert_mls": errQ})
print("\nTabla 10.4"); print(ref.round(3).to_string(index=False))

usar = np.arange(len(Qref)) > 0                                # el primer intervalo queda afuera del ajuste
x = np.sqrt(h_media[usar] / 100)
K = np.sum(x * Qref[usar]) / np.sum(x * x)                     # recta por el origen: Q = K*raiz(h)
area = np.pi * (D_ORIFICIO_MM / 1000) ** 2 / 4
Cd = K * 1e-6 / (area * np.sqrt(2 * G_ACEL))
print(f"\nTorricelli: Q = {K:.1f}·sqrt(h [m])")
print(f"Coeficiente de descarga Cd = {Cd:.2f}")
print(f"Caudal predicho al destape (h = {h[0]} cm): {K * np.sqrt(h[0] / 100):.1f} ml/s")

# diferencia entre el caudal medido y el que predice Torricelli, frente a la incertidumbre del volumen (±2 ml por intervalo)
Qpred = K * np.sqrt(h_media / 100)
inc_vol = 2 / dt
for i in range(len(Qref)):
    print(f"  {ref.intervalo_ml[i]:>10s}: medido {Qref[i]:.2f} | Torricelli {Qpred[i]:.2f} | diferencia {Qref[i] - Qpred[i]:+.2f} | incertidumbre por volumen ±{inc_vol[i]:.2f} ml/s")
print("Todas dentro de la incertidumbre del volumen:", bool(np.all(np.abs(Qref - Qpred) <= inc_vol)))

xs = np.linspace(0, np.sqrt(h.max() / 100), 50)
plt.figure(figsize=(5, 3.4))
plt.plot(np.sqrt(h_media[usar] / 100), Qref[usar], "o", label="Referencia")
plt.plot(np.sqrt(h_media[~usar] / 100), Qref[~usar], "o", mfc="none", color="C0", label="Primer intervalo (fuera del ajuste)")
plt.plot(xs, K * xs, "k--", lw=1, label=f"Torricelli, Cd = {Cd:.2f}")
plt.xlabel("√h (√m)"); plt.ylabel("Caudal (ml/s)"); plt.legend(fontsize=8)
guardar("torricelli.png")


# ---- 10.3.2 Tiempo de caida del chorro ----
# el agua tarda en caer del orificio al recipiente, asi que corremos el tiempo del equipo
v0 = np.sqrt(2 * G_ACEL * h[0] / 100)          # velocidad de salida al destape (m/s)
H = H_CAIDA_CM / 100
t_caida = (-v0 + np.sqrt(v0 ** 2 + 2 * G_ACEL * H)) / G_ACEL
print(f"\nTiempo de caída del chorro: {t_caida:.2f} s")


# ---- 10.3.5 y 10.3.6 Parametros clinicos y repetibilidad (tablas 10.7 y 10.8) ----
V_CARGADO = 400
T_FLUJO_REF = 24.6        # del video: desde el destape (cuadro 59) hasta que se corta el chorro (cuadro ~2490)
Qmax_torr, Qmax_int1 = K * np.sqrt(h[0] / 100), Qref[0]
print("\nTabla 10.7 (vaciado L1)")
print(f"  Vvoid: equipo 400 ml | referencia {V_CARGADO} ml | diferencia 0 ml | tolerancia ±{0.03 * V_CARGADO:.0f} ml")
print(f"  Qmax:  equipo 20,4 ml/s | referencia {Qmax_torr:.1f} (Torricelli) a {Qmax_int1:.1f} ml/s (1.er intervalo)"
      f" | diferencia {20.4 - Qmax_int1:+.1f} a {20.4 - Qmax_torr:+.1f} ml/s")
print(f"  Qave:  equipo 16,0 ml/s | referencia {V_CARGADO / T_FLUJO_REF:.1f} ml/s | diferencia {16.0 - V_CARGADO / T_FLUJO_REF:+.1f} ml/s")

# lo que informo la app en los cinco vaciados: lo leemos del texto de cada informe PDF (datos/app/corridaN_equipo.pdf)
import re
import pymupdf


def leer_informe(i):
    texto = pymupdf.open(DATOS / "app" / f"corrida{i}_equipo.pdf")[0].get_text()
    qave, qmax = [float(x) for x in re.findall(r"^([\d.]+) ml/s$", texto, re.M)[:2]]
    t_qmax, t_flujo = [float(x) for x in re.findall(r"^([\d.]+) s$", texto, re.M)[:2]]
    vol = float(re.findall(r"^([\d.]+) ml$", texto, re.M)[0])
    return vol, qmax, qave, t_qmax, t_flujo


filas = [leer_informe(i) for i in range(1, 6)]
L = pd.DataFrame(filas, columns=["Vvoid_ml", "Qmax_mls", "Qave_mls", "t_Qmax_s", "t_flujo_s"])
L.insert(0, "vaciado", ["L1", "L2", "L3", "L4", "L5"])
L["error_Vvoid_ml"] = L.Vvoid_ml - V_CARGADO
print("\nTabla 10.8"); print(L.to_string(index=False))
for col, tol in [("Vvoid_ml", 12), ("Qmax_mls", 1), ("Qave_mls", 1)]:
    print(f"  {col}: media {L[col].mean():.2f}, desvío {L[col].std(ddof=1):.2f} ({100 * L[col].std(ddof=1) / tol:.0f} % de la tolerancia)")
print(f"  Mayor diferencia de Qmax y Qave frente a la referencia: "
      f"{max(abs(L.Qmax_mls - Qmax_torr).max(), abs(L.Qmax_mls - Qmax_int1).max(), abs(L.Qave_mls - V_CARGADO / T_FLUJO_REF).max()):.1f} ml/s")
