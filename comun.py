# Funciones que usamos en varios scripts del cap 10:
# leer las corridas del uroflujometro, digitalizar las curvas del ECUD y alinear todo en el tiempo.
import re
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image

CARPETA = Path(__file__).parent
DATOS = CARPETA / "datos"
FIGURAS = CARPETA / "figuras"

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": .3, "figure.dpi": 110})


def guardar(nombre):
    plt.tight_layout()
    plt.savefig(FIGURAS / nombre, dpi=150)
    plt.show()


# ---- Uroflujometro: lecturas crudas (lineas RAW,ms,cuentas del log) ----
F_CAL = 664.97        # cuentas por gramo


def leer_corrida(i, bits=24):
    s = open(DATOS / f"corrida{i}_corrida1.txt", encoding="utf8", errors="replace").read()
    raw = np.array(re.findall(r"^RAW,(\d+),(-?\d+)", s, re.M), int)
    tt, cuentas = raw[:, 0] / 1000, raw[:, 1]
    if bits == 16:
        cuentas = (cuentas >> 8) << 8      # borramos los 8 bits menos significativos
    masa = (cuentas - np.median(cuentas[:10])) / F_CAL      # tara = mediana de las 10 primeras (recipiente vacio)
    return tt, masa


# ---- App: digitalizamos los graficos del informe PDF (corrida 1 del 30/10 = vaciado L1) ----
# el PDF trae dos imagenes: la curva de caudal Q(t) y la de volumen V(t), dibujadas en azul
def imagen_pdf(n):
    import pymupdf
    doc = pymupdf.open(DATOS / "app" / "corrida1_equipo.pdf")
    xref = doc[0].get_images(full=True)[n][0]
    pix = pymupdf.Pixmap(doc, xref)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3].astype(int)


def curva_app(cual):
    # cual = "Q" (caudal) o "V" (volumen). Por cada columna de pixeles tomamos la mediana de los pixeles azules.
    if cual == "Q":
        img, verde_min, x0, x30, y0, px_unidad = imagen_pdf(0), 60, 64, 836, 555, 17.0           # 17 px por ml/s
    else:
        img, verde_min, x0, x30, y0, px_unidad = imagen_pdf(1), 50, 81, 836, 405, (405 - 78) / 400   # 400 ml = 327 px
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    azul = (b > 90) & (b < 200) & (r < 90) & (g > verde_min) & (g < 140)
    t, y = [], []
    for x in range(x0, x30 + 1):
        filas = np.where(azul[:, x])[0]
        if len(filas):
            t.append((x - x0) * 30 / (x30 - x0))          # el eje va de 0 a 30 s
            y.append((y0 - np.median(filas)) / px_unidad)
    return np.array(t), np.array(y)


# ---- ECUD Ace: digitalizamos las imagenes que exporta su programa ----
X0, X60, Y_Q0, Y_V0, ESC = 63, 830, 255, 498, 243     # pixeles de t=0 s, t=60 s, cero de caudal, cero de volumen, alto de la escala
IMG = {"P1": "Prueba1.v2.bmp", "P2": "Prueba2.bmp", "P3": "Prueba 4.bmp", "P4": "prueba 5.bmp"}
# lo que muestra la pantalla de resultados del ECUD: volumen, Qmax, Qave, tiempo a Qmax, tiempo de flujo
PANTALLA = {"P1": (397.5, 24.0, 15.9, -3.6, 18.9),     # P1: tal como lo informa el ECUD (su tiempo a Qmax da negativo)
            "P2": (398.2, 23.0, 17.1, 0.9, 23.3),
            "P3": (398.5, 22.4, 17.1, 0.8, 23.3), "P4": (397.5, 22.0, 16.9, 0.9, 23.5)}
FS = 10.0             # pasamos todo a una muestra cada 0,1 s


def digitalizar(nombre):
    img = np.array(Image.open(DATOS / "ecud" / nombre).convert("RGB")).astype(int)
    rojo = np.all(img == [255, 0, 0], axis=2)          # curva de caudal
    amarillo = np.all(img == [255, 255, 0], axis=2)    # curva de volumen
    tt, qq, vv = [], [], []
    for x in range(X0 + 1, X60):
        fq = np.where(rojo[:Y_Q0 + 1, x])[0]
        fv = np.where(amarillo[Y_Q0:Y_V0 + 1, x])[0] + Y_Q0
        if len(fq) and len(fv):
            tt.append((x - X0) * 60 / (X60 - X0))
            qq.append((Y_Q0 - fq.mean()) * 30 / ESC)
            vv.append((Y_V0 - fv.mean()) * 500 / ESC)
    return np.array(tt), np.array(qq), np.array(vv)


def curva_ecud(nombre):
    # caudal cada 0,1 s y volumen integrando el caudal (trapecios)
    tt, qq, vv = digitalizar(nombre)
    tg = np.arange(tt[0], tt[-1], 1 / FS)
    qg = np.clip(np.interp(tg, tt, qq), 0, None)
    vol = np.concatenate([[0], np.cumsum((qg[1:] + qg[:-1]) / 2 / FS)])
    return tg, qg, vol, vv[-1]


def cargar_ecud():
    # devuelve tiempo, caudal y volumen de las 4 pruebas (volumen ajustado al final que da la pantalla)
    T, Q, V = {}, {}, {}
    for k, f in IMG.items():
        tg, qg, vol, _ = curva_ecud(f)
        T[k], Q[k], V[k] = tg, qg, vol * PANTALLA[k][0] / vol[-1]
    return T, Q, V


# ---- alineacion: t = 0 cuando el volumen pasa los 5 ml ----
G = np.arange(-1, 32, 0.1)


def t_inicio(tt, vol):
    i = np.argmax(vol > 5)
    return tt[i - 1] + (5 - vol[i - 1]) / (vol[i] - vol[i - 1]) * (tt[i] - tt[i - 1])


def alinear(tt, vol):
    return np.interp(G, tt - t_inicio(tt, vol), vol, left=0, right=vol[-1])


def pendiente_malla(vol, N=11):
    # caudal = pendiente de minimos cuadrados de 11 muestras centradas (mismo calculo para los dos equipos)
    k = np.arange(N) - N // 2
    return np.convolve(np.pad(vol, N // 2, mode="edge"), k[::-1] / (k * k).sum() * FS, "valid")
