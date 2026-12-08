# Ruido de la señal cruda y eleccion del procesamiento del caudal
# Secciones 10.5.2 a 10.5.5 - Tablas 10.12, 10.13 y 10.14, figura 10.5
# Probamos varias formas de sacar el caudal de la masa y comparamos su ruido. Nos quedamos con
# promedio recortado de 5 + pendiente de 9 (lo que hace el firmware, seccion 7.6).
import numpy as np
import matplotlib.pyplot as plt
from comun import IMG, leer_corrida, cargar_ecud, t_inicio, guardar

URO = {f"H{i}": leer_corrida(i) for i in range(1, 5)}


def caudal_crudo(tt, m):
    # diferencia entre lecturas seguidas, sin ningun filtro
    return np.concatenate([[0], np.diff(m) / np.diff(tt)])


# ---- 10.5.2 ruido en reposo (antes de empezar) y durante el vaciado, entre 2 y 12 s (tabla 10.12) ----
print("Tabla 10.12")
for k, (tt, m) in URO.items():
    r = tt - t_inicio(tt, m)
    rep, vac = r < -1.5, (r >= 2) & (r <= 12)
    dq = caudal_crudo(tt, m)
    s_m_rep = m[rep].std(ddof=1)
    s_m_vac = (m[vac] - np.polyval(np.polyfit(r[vac], m[vac], 3), r[vac])).std(ddof=1)     # le sacamos la tendencia
    s_q_rep = dq[rep].std(ddof=1)
    s_q_vac = (dq[vac] - np.polyval(np.polyfit(r[vac], dq[vac], 2), r[vac])).std(ddof=1)
    print(f"  {k}: masa en reposo {s_m_rep:.2f} g, en vaciado {s_m_vac:.2f} g | caudal en reposo {s_q_rep:.2f} ml/s, en vaciado {s_q_vac:.2f} ml/s")

# Figura 10.5: caudal de H4 sin procesar
tt, m = URO["H4"]
plt.figure(figsize=(6.5, 3)); plt.plot(tt - t_inicio(tt, m), caudal_crudo(tt, m), lw=.8)
plt.xlabel("Tiempo desde el inicio del flujo (s)"); plt.ylabel("Caudal (ml/s)"); plt.title("Figura 10.5 (H4, sin procesar)")
guardar("figura_10_5.png")


# ---- 10.5.3 comparacion de procesamientos (tabla 10.13) ----
def butter2(fc, fs):
    # Butterworth pasabajos de orden 2 (transformacion bilineal)
    Kb = np.tan(np.pi * fc / fs); n = 1 / (1 + np.sqrt(2) * Kb + Kb * Kb); b0 = Kb * Kb * n
    return np.array([b0, 2 * b0, b0]), np.array([1, 2 * (Kb * Kb - 1) * n, (1 - np.sqrt(2) * Kb + Kb * Kb) * n])


def lfilter(b, a, x):
    y = np.zeros_like(x)
    for i in range(len(x)):
        y[i] = sum(b[j] * x[i - j] for j in range(3) if i - j >= 0) - sum(a[j] * y[i - j] for j in (1, 2) if i - j >= 0)
    return y


def recortado(m, n=5):
    # promedio de las ultimas 5 lecturas sin la mayor ni la menor
    out = m.copy()
    for i in range(n - 1, len(m)):
        w = np.sort(m[i - n + 1:i + 1]); out[i] = w[1:-1].mean()
    return out


def pend_t(tt, m, N=9):
    # pendiente de minimos cuadrados de 9 lecturas con sus tiempos reales, en la lectura del medio
    q = np.full(len(m), np.nan); hh = N // 2
    for i in range(hh, len(m) - hh):
        q[i] = np.polyfit(tt[i - hh:i + hh + 1], m[i - hh:i + hh + 1], 1)[0]
    return q


def opciones(tt, m):
    fs = 1 / np.median(np.diff(tt))
    dq = caudal_crudo(tt, m)
    # Butterworth sin desfasaje: se aplica hacia adelante y hacia atras sobre el registro completo.
    # Se diseña a 1,25 Hz porque las dos pasadas atenuan mas que una sola.
    bz, az = butter2(1.25, fs)
    t_rec = tt - 2 / fs                     # el promedio de las 5 ultimas cae 2 lecturas atras
    return {"Diferencia entre lecturas": dq,
            "Media móvil de 1 s": np.convolve(dq, np.ones(11) / 11, "same"),
            "Pendiente de 9 lecturas": pend_t(tt, m),
            "Promedio recortado + pendiente": np.interp(tt, t_rec, pend_t(t_rec, recortado(m))),
            "Butterworth sin desfasaje": lfilter(bz, az, lfilter(bz, az, dq)[::-1])[::-1]}


ruido = {}
for k, (tt, m) in URO.items():
    r = tt - t_inicio(tt, m)
    rep, vac = r < -1.5, (r >= 2) & (r <= 12)
    for nom, q in opciones(tt, m).items():
        ok = vac & np.isfinite(q)
        s_vac = (q[ok] - np.polyval(np.polyfit(r[ok], q[ok], 2), r[ok])).std(ddof=1)
        s_rep = q[rep & np.isfinite(q)].std(ddof=1)
        ruido.setdefault(nom, []).append((s_vac, s_rep))
print("\nTabla 10.13: ruido de cada procesamiento (rango de los cuatro ensayos)")
for nom, x in ruido.items():
    x = np.array(x)
    print(f"  {nom:32s} vaciado {x[:, 0].min():.2f}-{x[:, 0].max():.2f} ml/s | reposo {x[:, 1].min():.2f}-{x[:, 1].max():.2f} ml/s")

# ---- 10.5.5 Qmax con promedio de 2 s (tabla 10.14) ----
_, ECUD_Q, _ = cargar_ecud()
qmax_ecud = np.mean([np.convolve(ECUD_Q[k], np.ones(20) / 20, "same").max() for k in IMG])   # 2 s = 20 muestras
print("\nTabla 10.14")
for nom in ["Promedio recortado + pendiente", "Butterworth sin desfasaje"]:
    vals = []
    for tt, m in URO.values():
        r = tt - t_inicio(tt, m)
        q = opciones(tt, m)[nom]; q = np.where(np.isfinite(q), q, 0)
        q2 = np.convolve(q, np.ones(21) / 21, "same")                    # 2 s = 21 lecturas
        vals.append(q2[(r > -1) & (r < 12)].max())
    print(f"  {nom:32s} uroflujómetro {np.mean(vals):.1f} ml/s | ECUD {qmax_ecud:.1f} ml/s | diferencia {np.mean(vals) - qmax_ecud:+.1f} ml/s")

print("\nDiferencia media entre el procesamiento elegido y el Butterworth (2 a 12 s)")
for k, (tt, m) in URO.items():
    r = tt - t_inicio(tt, m); op = opciones(tt, m)
    sel = (r >= 2) & (r <= 12) & np.isfinite(op["Promedio recortado + pendiente"])
    print(f"  {k}: {np.mean(op['Promedio recortado + pendiente'][sel] - op['Butterworth sin desfasaje'][sel]):+.3f} ml/s")

# ---- W(t) sin filtrar vs promedio movil de 5 y promedio recortado de 5 (H4) ----
tt, m = URO["H4"]
r = tt - t_inicio(tt, m); dt = 2 / (1 / np.median(np.diff(tt)))       # el promedio de las 5 ultimas cae 2 lecturas atras
movil = np.convolve(m, np.ones(5) / 5)[:len(m)]
fig, ax = plt.subplots(1, 2, figsize=(10, 3.5))
for a in ax:
    a.plot(r, m, ".-", lw=.6, ms=2.5, color="gray", label="W(t) sin filtrar")
    a.plot(r[4:] - dt, movil[4:], label="Promedio móvil de 5")
    a.plot(r[4:] - dt, recortado(m)[4:], "--", label="Promedio recortado de 5")
    a.set_xlabel("Tiempo desde el inicio del flujo (s)"); a.set_ylabel("Masa (g)")
ax[0].legend(); ax[1].set_xlim(-0.5, 2.5); ax[1].set_ylim(-5, 65)
guardar("w_t_promedios.png")
