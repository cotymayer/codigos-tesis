# Para el ensayo dinamico: recorremos el video cuadro a cuadro y marcamos cuando el agua pasa cada marca del tubo
# Con el cronometro filmado se calcula el tiempo real de cada cuadro (el video tiene tramo en camara lenta)
# Uso: python marcar_video_v2.py IMG_4573.MOV calibracion_tubo.xlsx --inicial 400
import argparse
import os
import re
import sys

try:
    import cv2
    import numpy as np
    import pandas as pd
except ImportError as exc:
    paquetes = {"cv2": "opencv-python", "numpy": "numpy", "pandas": "pandas", "openpyxl": "openpyxl"}
    paquete = paquetes.get(exc.name, exc.name or "desconocido")
    raise SystemExit(
        f"Falta el paquete '{paquete}'. Instala las dependencias con: "
        "python -m pip install opencv-python numpy pandas openpyxl"
    ) from exc

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("calib")
ap.add_argument("--hoja", default="0", help="solapa de la calibracion (nombre o numero, por defecto la primera)")
ap.add_argument("--inicial", type=float, help="marca hasta la que se lleno el tubo (ml), ej. 400. Por defecto la mayor de la calibracion")
ap.add_argument("--reloj",help="CSV con lecturas del cronometro (cuadro, t_reloj_s). Por defecto <video>_reloj.csv")
ap.add_argument("--fps", type=float, help="SOLO si el video no trae tiempos ni hay cronometro: fps reales de captura")
args = ap.parse_args()

# ---------------- calibracion ----------------
if args.calib.lower().endswith((".xlsx", ".xls")):
    hoja = int(args.hoja) if str(args.hoja).isdigit() else args.hoja
    cal = pd.read_excel(args.calib, sheet_name=hoja)
else:
    cal = pd.read_csv(args.calib)
cal.columns = [str(c).strip().lower() for c in cal.columns]
if "vol_ml" not in cal.columns:
    sys.exit(f"La calibracion no tiene una columna 'vol_ml'. Columnas encontradas: {list(cal.columns)}")
if "h_cm" not in cal.columns:
    cal["h_cm"] = np.nan
cal = cal.dropna(subset=["vol_ml"]).sort_values("vol_ml", ascending=False)
if args.inicial:
    if args.inicial not in set(cal.vol_ml):
        sys.exit(f"--inicial {args.inicial:g} no es una marca de la calibracion.")
    cal = cal[cal.vol_ml <= args.inicial]
cal = cal.reset_index(drop=True)
print(f"Nivel al destapar: {cal.vol_ml[0]:g} ml  (si llenaron hasta otra marca, usar --inicial)")
print("Marcas de la calibracion:", ", ".join(f"{v:g}" for v in cal.vol_ml))

# ---------------- tiempos del archivo ----------------
cap = cv2.VideoCapture(args.video)
if not cap.isOpened():
    sys.exit("No se pudo abrir el video.")
print("Leyendo el tiempo de cada cuadro (puede tardar uno o dos minutos)...")
ts_arch = []
while cap.grab():
    ts_arch.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
cap.release()
ts_arch = np.array(ts_arch)
n_tot = len(ts_arch)
if n_tot < 2:
    sys.exit("El video no tiene cuadros legibles.")
if np.any(np.diff(ts_arch) <= 0):
    if not args.fps:
        sys.exit("El video no trae tiempos validos por cuadro. Corré de nuevo con --fps <valor real>.")
    ts_arch = np.arange(n_tot) / args.fps

fps_arch = 1 / np.median(np.diff(ts_arch))
print(f"Video: {n_tot} cuadros, {ts_arch[-1] - ts_arch[0]:.2f} s segun el archivo, {fps_arch:.1f} fps")
convertido = fps_arch < 100 and not args.fps
if args.fps:
    ts_arch = np.arange(n_tot) / args.fps
    print(f"Usando fps indicado a mano: {args.fps}")
elif convertido:
    print("\n*** Este video tiene ~%.0f fps: es una version CONVERTIDA, la camara lenta esta pegada"
          " en el archivo y sus tiempos NO son reales.\n    Se va a usar el cronometro filmado (tecla c)."
          " Si tienen el original de 240 fps, mejor usar ese. ***\n" % fps_arch)


# ---------------- reloj: lecturas del cronometro filmado ----------------
def leer_tiempo(txt):
    """'2,65' / '2.65' / '00:02,65' / '1:02.3' -> segundos. None si no se entiende."""
    txt = txt.strip().replace(",", ".")
    if not re.fullmatch(r"(\d+:)?\d+(\.\d+)?", txt):
        return None
    partes = txt.split(":")
    return float(partes[-1]) + (60 * int(partes[0]) if len(partes) == 2 else 0)


def cargar_reloj(ruta):
    if not os.path.exists(ruta):
        return {}
    d = pd.read_csv(ruta)
    return {int(c): float(t) for c, t in zip(d.cuadro, d.t_reloj_s)}


def guardar_reloj(ruta, lect):
    pd.DataFrame(sorted(lect.items()), columns=["cuadro", "t_reloj_s"]).to_csv(ruta, index=False)


def _evaluar(f, y, r1, B1, B2):
    """Ajuste por minimos cuadrados de  y = t0 + r1*(cuadros normales) + r2*(cuadros lentos)
    para un B1 fijo y varios B2 a la vez. Devuelve suma de residuos^2, r2, t0."""
    B2 = np.atleast_1d(B2)[:, None]
    xs = np.clip(f - B1, 0, B2 - B1)                       # cuadros lentos hasta f
    xn = np.minimum(f, B1) + np.maximum(f - B2, 0)         # cuadros normales hasta f
    z = y - r1 * xn
    xm, zm = xs.mean(1, keepdims=True), z.mean(1, keepdims=True)
    sxx = ((xs - xm) ** 2).sum(1)
    r2 = np.where(sxx > 0, ((xs - xm) * (z - zm)).sum(1) / np.where(sxx > 0, sxx, 1), r1)
    t0 = zm[:, 0] - r2 * xm[:, 0]
    res = z - t0[:, None] - r2[:, None] * xs
    return (res ** 2).sum(1), r2, t0


def ajustar_reloj(lect):
    """Modelo normal (1/fps_arch por cuadro) -> lento (r2) -> normal, con los cuadros de cambio
    B1, B2 y r2 elegidos para ajustar las lecturas. Devuelve (ts, info) o (None, motivo)."""
    if len(lect) < 4:
        return None, f"faltan lecturas del cronometro ({len(lect)} de al menos 4)"
    f, y = np.array(sorted(lect.items()), float).T
    r1 = 1 / fps_arch
    mejor = (np.inf, 0, n_tot)

    def buscar(b1s, b2_de):
        nonlocal mejor
        for B1 in b1s:
            B2 = b2_de(B1)
            s, _, _ = _evaluar(f, y, r1, B1, B2)
            k = s.argmin()
            if s[k] < mejor[0]:
                mejor = (s[k], B1, int(B2[k]))

    # busqueda gruesa (de a 4 cuadros) y despues fina alrededor del mejor
    buscar(range(0, n_tot, 4), lambda B1: np.arange(B1, n_tot + 1, 4))
    _, b1, b2 = mejor
    buscar(range(max(0, b1 - 4), min(n_tot, b1 + 5)),
           lambda B1: np.arange(max(B1, b2 - 4), min(n_tot, b2 + 4) + 1))
    s, B1, B2 = mejor
    _, r2, t0 = _evaluar(f, y, r1, B1, B2)
    r2, t0 = r2[0], t0[0]
    if r2 <= 0:
        return None, "las lecturas no son coherentes (el tiempo no avanza); revisarlas"
    c = np.arange(n_tot)
    ts = t0 + r1 * (np.minimum(c, B1) + np.maximum(c - B2, 0)) + r2 * np.clip(c - B1, 0, B2 - B1)
    rms = np.sqrt(s / len(f))
    info = {"B1": B1, "B2": B2, "fps_lento": 1 / r2, "factor": r1 / r2, "rms": rms,
            "rango": (int(f.min()), int(f.max())), "n": len(f)}
    return ts, info


ruta_reloj = args.reloj or os.path.splitext(args.video)[0] + "_reloj.csv"
lecturas = cargar_reloj(ruta_reloj) if convertido else {}
info_reloj = None


def recalcular_tiempos():
    """Actualiza ts (tiempo real de cada cuadro) segun corresponda y lo informa."""
    global ts, info_reloj
    if not convertido:
        ts = ts_arch
        return
    nuevo, info = ajustar_reloj(lecturas)
    if nuevo is None:
        ts, info_reloj = ts_arch, None
        print(f"  reloj: {info}. Mientras tanto se muestran los tiempos del archivo (NO reales).")
        return
    ts, info_reloj = nuevo, info
    print(f"  reloj: {info['n']} lecturas, normal hasta el cuadro {info['B1']}, lento hasta el {info['B2']}"
          f" ({info['fps_lento']:.1f} cuadros por segundo real, camara lenta x{info['factor']:.2f}),"
          f" residuo {info['rms']:.3f} s")
    if info["rms"] > 0.03:
        print("  ATENCION: residuo alto. Revisar si alguna lectura esta mal tipeada"
              f" (se editan en {ruta_reloj}).")


if convertido and lecturas:
    print(f"Lecturas del cronometro cargadas de {ruta_reloj}")
recalcular_tiempos()

# ---------------- ventana ----------------
cap = cv2.VideoCapture(args.video)
pos = -1


def leer(i):
    """Lee el cuadro i. Avanzar de a 1 es secuencial (rapido y exacto)."""
    global pos
    if i != pos + 1:
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    ok, fr = cap.read()
    pos = i
    return fr if ok else None


ALTO_VENTANA = 900
cv2.namedWindow("marcar", cv2.WINDOW_NORMAL)

# acciones[j] corresponde a la fila j de la calibracion:
# j = 0 -> destape (nivel inicial); j >= 1 -> ("marca", cuadro) o ("salteo", None)
acciones = []
fin = None
i, cur_i, fr, play = 0, -1, None, False

while True:
    if i != cur_i:
        nuevo = leer(i)
        if nuevo is None:
            i = cur_i if cur_i >= 0 else 0
            play = False
            if fr is None:
                sys.exit("No se pudo leer el primer cuadro.")
        else:
            fr, cur_i = nuevo, i

    j = len(acciones)
    if j == 0:
        pedido = "ENTER en el cuadro en que DESTAPAN la salida"
    elif j < len(cal):
        pedido = f"ENTER cuando el menisco toque {cal.vol_ml[j]:g} ml   (s = saltear)"
    else:
        pedido = "Marcas listas. f = fin del chorro, ESC = guardar"
    t = ts[cur_i] - ts[0]
    t_rel = ts[cur_i] - ts[acciones[0][1]] if acciones else 0.0
    hechas = sum(1 for a in acciones[1:] if a[0] == "marca")
    salt = sum(1 for a in acciones[1:] if a[0] == "salteo")
    if not convertido:
        base = ("tiempo del archivo (real)", (0, 255, 0))
    elif info_reloj is None:
        base = (f"tiempo NO real: faltan lecturas del cronometro (c)  [{len(lecturas)}]", (0, 0, 255))
    else:
        base = (f"tiempo del cronometro: {info_reloj['n']} lecturas, residuo {info_reloj['rms']:.3f} s"
                + (f"   lectura aqui: {lecturas[cur_i]:.2f}" if cur_i in lecturas else ""), (0, 255, 0))
    lineas = [
        (f"cuadro {cur_i}/{n_tot - 1}   t={t:.3f}s   desde destape={t_rel:.3f}s", (255, 255, 255)),
        (pedido, (0, 255, 255)),
        (f"marcas: {hechas}  salteadas: {salt}  de {len(cal) - 1}"
         + (f"   fin chorro: cuadro {fin}" if fin is not None else ""), (0, 255, 0)),
        base,
    ]

    esc = ALTO_VENTANA / fr.shape[0]
    img = cv2.resize(fr, (int(fr.shape[1] * esc), ALTO_VENTANA))
    for k, (txt, col) in enumerate(lineas):
        y = 25 + 25 * k
        cv2.putText(img, txt, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 4)
        cv2.putText(img, txt, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 1)
    cv2.imshow("marcar", img)

    key = cv2.waitKey(15 if play else 0) & 0xFF
    if play and key == 255:
        i = min(n_tot - 1, i + 1)
        if i == n_tot - 1:
            play = False
        continue
    if key == 27:                                   # ESC
        break
    elif key == ord(" "):
        play = not play
    elif key == ord("d"):
        i = min(n_tot - 1, cur_i + 1)
    elif key == ord("a"):
        i = max(0, cur_i - 1)
    elif key == ord("e"):
        i = min(n_tot - 1, cur_i + 10)
    elif key == ord("q"):
        i = max(0, cur_i - 10)
    elif key == ord("u") and acciones:
        a = acciones.pop()
        print(f"  deshecho: {a[0]} ({cal.vol_ml[len(acciones)]:g} ml)")
    elif key == ord("s") and 1 <= j < len(cal):
        acciones.append(("salteo", None))
        print(f"  salteada {cal.vol_ml[j]:g} ml")
    elif key == ord("f"):
        fin = cur_i
        print(f"  fin del chorro: cuadro {fin}")
    elif key == ord("c"):
        if not convertido:
            print("  este video ya trae tiempos reales: no hace falta el cronometro")
            continue
        play = False
        txt = input(f"  cuadro {cur_i}: que marca el cronometro? (ej. 2,65; vacio = borrar) ")
        if not txt.strip():
            if lecturas.pop(cur_i, None) is not None:
                print("  lectura borrada")
        elif (tl := leer_tiempo(txt)) is None:
            print("  no se entendio la lectura, no se registro")
            continue
        else:
            lecturas[cur_i] = tl
        guardar_reloj(ruta_reloj, lecturas)
        recalcular_tiempos()
    elif key in (13, 10) and j < len(cal):          # ENTER
        if j > 0:
            ultimo = max((a[1] for a in acciones if a[1] is not None), default=-1)
            if cur_i <= ultimo:
                print("  ese cuadro no es posterior a la marca anterior: no se registró")
                continue
        acciones.append(("marca", cur_i))
        play = False
        if j == 0:
            print(f"  DESTAPE: cuadro {cur_i}")
        else:
            print(f"  marca {cal.vol_ml[j]:g} ml: cuadro {cur_i}, t={ts[cur_i] - ts[acciones[0][1]]:.3f}s")

cap.release()
cv2.destroyAllWindows()

if not acciones or sum(1 for a in acciones if a[0] == "marca") < 2:
    sys.exit("No hay suficientes marcas, no se guardó nada.")
if convertido and info_reloj is None:
    sys.exit("Video convertido sin suficientes lecturas del cronometro: los tiempos no serian reales,"
             " no se guardó nada. Las lecturas hechas quedaron en " + ruta_reloj)

# duracion real de cada cuadro (cambia entre tramo normal y lento)
dur = np.gradient(ts)
c0 = acciones[0][1]
filas = []
for j, (tipo, c) in enumerate(acciones):
    if tipo == "marca":
        filas.append({"t_s": round(ts[c] - ts[c0], 4), "vol_ml": cal.vol_ml[j],
                      "h_cm": cal.h_cm[j], "cuadro": c, "dt_cuadro_s": round(dur[c], 5)})
marcas = pd.DataFrame(filas)

if info_reloj:
    lo, hi = info_reloj["rango"]
    fuera = [c for c in list(marcas.cuadro) + ([fin] if fin is not None else []) if c < lo or c > hi]
    if fuera:
        print(f"\n*** ATENCION: los cuadros {fuera} quedan fuera de las lecturas del cronometro"
              f" ({lo}-{hi}). Su tiempo es extrapolado: agregar lecturas y volver a guardar. ***")
    base_tiempo = (f"cronometro filmado ({info_reloj['n']} lecturas, cuadros {lo}-{hi}); normal hasta"
                   f" cuadro {info_reloj['B1']}, lento hasta {info_reloj['B2']}")
else:
    base_tiempo = "fps indicado a mano" if args.fps else "tiempos del archivo (original)"

info = pd.DataFrame({
    "dato": ["video", "cuadros", "base_de_tiempo", "fps_archivo", "fps_real_tramo_lento",
             "residuo_reloj_s", "cuadro_destape", "cuadro_fin_chorro", "t_fin_chorro_s", "marcas_salteadas"],
    "valor": [os.path.basename(args.video), n_tot, base_tiempo, round(fps_arch, 2),
              round(info_reloj["fps_lento"], 2) if info_reloj else round(1 / np.median(dur), 2),
              round(info_reloj["rms"], 4) if info_reloj else "", c0,
              fin if fin is not None else "", round(ts[fin] - ts[c0], 4) if fin is not None else "",
              ", ".join(f"{cal.vol_ml[j]:g}" for j, a in enumerate(acciones) if a[0] == "salteo")],
})

base = os.path.splitext(args.video)[0] + "_marcas"
salida, n = base + ".xlsx", 2
while os.path.exists(salida):
    salida = f"{base}_{n}.xlsx"
    n += 1
with pd.ExcelWriter(salida) as w:
    marcas.to_excel(w, sheet_name="marcas", index=False)
    info.to_excel(w, sheet_name="info", index=False)
print(marcas.to_string(index=False))
print(f"Guardado {salida}")
