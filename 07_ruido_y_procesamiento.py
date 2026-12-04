# Ruido de la señal cruda y eleccion del procesamiento del caudal
# Secciones 10.5.2 a 10.5.7 - Tablas 10.12, 10.13 y 10.14, figuras 10.7 y 10.8
# Probamos varias formas de sacar el caudal de la masa y comparamos ruido, retardo y respuesta
# en frecuencia. Nos quedamos con promedio recortado de 5 + pendiente de 9 (lo que hace el firmware).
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

# Figura 10.7: caudal de H4 sin procesar
tt, m = URO["H4"]
plt.figure(figsize=(6.5, 3)); plt.plot(tt - t_inicio(tt, m), caudal_crudo(tt, m), lw=.8)
plt.xlabel("Tiempo desde el inicio del flujo (s)"); plt.ylabel("Caudal (ml/s)"); plt.title("Figura 10.7 (H4, sin procesar)")
guardar("figura_10_7.png")


# ---- 10.5.4 opciones de procesamiento (tabla 10.13) ----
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
    bz, az = butter2(1.25, fs); bc, ac = butter2(1.0, fs)
    t_rec = tt - 2 / fs                     # el promedio de las 5 ultimas cae 2 lecturas atras
    return {"Diferencia entre lecturas": dq,
            "Media móvil de 1 s": np.convolve(dq, np.ones(11) / 11, "same"),
            "Pendiente de 9 lecturas": pend_t(tt, m),
            "Promedio recortado + pendiente": np.interp(tt, t_rec, pend_t(t_rec, recortado(m))),
            "Butterworth 1,25 Hz sin desfase": lfilter(bz, az, lfilter(bz, az, dq)[::-1])[::-1],
            "Butterworth 1 Hz causal": lfilter(bc, ac, dq)}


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

# retardo de cada opcion
fs_u = 1 / 0.0948                           # lecturas por segundo medidas (seccion 7.2)
b1, a1 = butter2(1.0, fs_u); f0 = 0.05; ts = np.arange(0, 400, 1 / fs_u)
y = lfilter(b1, a1, np.sin(2 * np.pi * f0 * ts)); w = ts > 100
cc = np.linalg.lstsq(np.column_stack([np.sin(2 * np.pi * f0 * ts[w]), np.cos(2 * np.pi * f0 * ts[w])]), y[w], rcond=None)[0]
gd = -np.arctan2(cc[1], cc[0]) / (2 * np.pi * f0)
print("\nRetardo en tiempo real")
print(f"  Diferencia entre lecturas: medio intervalo = {0.5 / fs_u:.2f} s")
print(f"  Media móvil de 11 lecturas: 5,5 intervalos = {5.5 / fs_u:.2f} s")
print(f"  Pendiente de 9 lecturas: 4 intervalos = {4 / fs_u:.2f} s")
print(f"  Promedio recortado de 5 + pendiente de 9: 6 intervalos = {6 / fs_u:.2f} s")
print(f"  Butterworth 1 Hz causal: retardo de grupo + medio intervalo = {gd + 0.5 / fs_u:.2f} s")


# ---- 10.5.4 respuesta en frecuencia (figura 10.8) ----
# a cada opcion le damos una masa cuyo caudal es una senoide y medimos cuanta amplitud conserva
FSs = 10.5
bz, az = butter2(1.25, FSs); bc, ac = butter2(1.0, FSs)
dif_s = lambda mm: np.diff(mm, prepend=mm[0]) * FSs
def pend_s(mm, N=9):
    k = np.arange(N) - N // 2
    return np.convolve(mm, k[::-1] / (k * k).sum() * FSs, "same")

PROC = {"Media móvil de 1 s": lambda mm: np.convolve(dif_s(mm), np.ones(11) / 11, "same"),
        "Pendiente de 9 lecturas": pend_s,
        "Promedio recortado + pendiente": lambda mm: pend_s(recortado(mm)),
        "Butterworth 1,25 Hz sin desfase": lambda mm: lfilter(bz, az, lfilter(bz, az, dif_s(mm))[::-1])[::-1],
        "Butterworth 1 Hz causal": lambda mm: lfilter(bc, ac, dif_s(mm))}
fr = np.linspace(0.02, 5.2, 400); ts = np.arange(0, 40, 1 / FSs); sel = (ts > 8) & (ts < 32)
print()
plt.figure(figsize=(6.8, 3.6))
for nom, fn in PROC.items():
    amp = []
    for fq in fr:
        mm = -np.cos(2 * np.pi * fq * ts) / (2 * np.pi * fq)          # masa cuyo caudal es sen(2·pi·f·t)
        yy = fn(mm)
        X = np.column_stack([np.sin(2 * np.pi * fq * ts[sel]), np.cos(2 * np.pi * fq * ts[sel]), np.ones(sel.sum())])
        c3 = np.linalg.lstsq(X, yy[sel], rcond=None)[0]; amp.append(np.hypot(c3[0], c3[1]))
    amp = np.array(amp)
    i = np.argmax(amp < 0.7071)
    corte = fr[i - 1] + (amp[i - 1] - 0.7071) / (amp[i - 1] - amp[i]) * (fr[i] - fr[i - 1])
    print(f"{nom:32s} corte a −3 dB: {corte:.2f} Hz")
    plt.plot(fr, amp, lw=1.5, label=nom)
plt.axhline(0.7071, color="0.2", lw=1, ls=":", label="−3 dB")

# corte de la diferencia entre lecturas (va en la tabla 10.13; no se incluye en la figura 10.8)
amp = []
for fq in fr:
    mm = -np.cos(2 * np.pi * fq * ts) / (2 * np.pi * fq)
    X = np.column_stack([np.sin(2 * np.pi * fq * ts[sel]), np.cos(2 * np.pi * fq * ts[sel]), np.ones(sel.sum())])
    c3 = np.linalg.lstsq(X, dif_s(mm)[sel], rcond=None)[0]; amp.append(np.hypot(c3[0], c3[1]))
amp = np.array(amp); i = np.argmax(amp < 0.7071)
print(f"{'Diferencia entre lecturas':32s} corte a −3 dB: {fr[i - 1] + (amp[i - 1] - 0.7071) / (amp[i - 1] - amp[i]) * (fr[i] - fr[i - 1]):.2f} Hz")
plt.xlabel("Frecuencia de la variación del caudal (Hz)"); plt.ylabel("Amplitud conservada")
plt.xlim(0, 5.2); plt.ylim(0, 1.12); plt.legend(fontsize=8); plt.title("Figura 10.8")
guardar("figura_10_8.png")


# ---- 10.5.7 Qmax con promedio de 2 s (tabla 10.14) ----
_, ECUD_Q, _ = cargar_ecud()
qmax_ecud = np.mean([np.convolve(ECUD_Q[k], np.ones(20) / 20, "same").max() for k in IMG])   # 2 s = 20 muestras
print("\nTabla 10.14")
for nom in ["Promedio recortado + pendiente", "Butterworth 1,25 Hz sin desfase"]:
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
    print(f"  {k}: {np.mean(op['Promedio recortado + pendiente'][sel] - op['Butterworth 1,25 Hz sin desfase'][sel]):+.3f} ml/s")

# Qmax con y sin el promedio de 2 s, segun el procesamiento (ultimo parrafo de 10.5.7)
print("\nQmax.raw (sin promediar) y Qmax (promedio de 2 s), media de los cuatro ensayos")
raw, prom = {}, {}
for tt, m in URO.values():
    r = tt - t_inicio(tt, m); sel = (r > -1) & (r < 12)
    for nom, q in opciones(tt, m).items():
        if nom == "Diferencia entre lecturas":
            continue
        q = np.where(np.isfinite(q), q, 0)
        raw.setdefault(nom, []).append(q[sel].max())
        prom.setdefault(nom, []).append(np.convolve(q, np.ones(21) / 21, "same")[sel].max())
for nom in raw:
    print(f"  {nom:32s} Qmax.raw {np.mean(raw[nom]):5.1f} ml/s | Qmax {np.mean(prom[nom]):5.1f} ml/s")
r_ = [np.mean(v) for v in raw.values()]; p_ = [np.mean(v) for v in prom.values()]
print(f"  Variación entre procesamientos: Qmax.raw {max(r_) - min(r_):.1f} ml/s | Qmax {max(p_) - min(p_):.1f} ml/s")
