# Se conecta al ESP32 por BLE (en vez de la app) y guarda todo lo que llega, un .txt por corrida
# Uso: python logger_ble.py --nombre lab   (pip install bleak)
# Teclas: t = TARA, i = INICIAR, d = DETENER, c 300 = CAL:300, q = salir
import argparse
import asyncio
import datetime as dt
import importlib
import sys
from pathlib import Path

NOMBRE_BLE = "Uroflujometro"
UUID_RX = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"  # escribir comandos
UUID_TX = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"  # notificaciones del ESP32

COMANDOS = {"t": "TARA", "i": "INICIAR", "d": "DETENER"}


async def leer_teclado(cola):
    loop = asyncio.get_running_loop()
    while True:
        linea = await loop.run_in_executor(None, sys.stdin.readline)
        await cola.put(linea.strip())


def siguiente_numero(nombre):
    """Primer N libre, para no pisar corridas de una sesión anterior."""
    n = 1
    while Path(f"{nombre}_corrida{n}.txt").exists():
        n += 1
    return n


async def main():
    try:
        bleak = importlib.import_module("bleak")
    except ModuleNotFoundError:
        sys.exit("Falta la dependencia 'bleak'. Instálala con: pip install bleak")

    ap = argparse.ArgumentParser()
    ap.add_argument("--nombre", default=f"log_{dt.datetime.now():%Y%m%d_%H%M}",
                    help="prefijo de los archivos (def. log_<fecha_hora>)")
    ap.add_argument("--factor", type=float, default=664.97,
                    help="FACTOR_CAL_24BITS cargado en el ESP32 (def. 664.97)")
    args = ap.parse_args()
    encabezado = f"Cuentas por gramo: {args.factor:.4f}\n"

    print(f"Buscando '{NOMBRE_BLE}'... (la app del celular tiene que estar desconectada)")
    disp = await bleak.BleakScanner.find_device_by_name(NOMBRE_BLE, timeout=15.0)
    if disp is None:
        sys.exit("No lo encontré. ¿Está prendido, con el LED verde parpadeando?")

    completo = open(f"{args.nombre}_completo.txt", "a", encoding="utf-8")
    completo.write(f"# inicio de log {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n{encabezado}")
    completo.flush()
    estado = {"corrida": None, "n": siguiente_numero(args.nombre) - 1}

    def escribir(texto):
        completo.write(texto + "\n")
        completo.flush()
        if estado["corrida"]:
            estado["corrida"].write(texto + "\n")
            estado["corrida"].flush()      # se guarda en el momento: si algo se corta, no se pierde

    def cerrar_corrida():
        if estado["corrida"]:
            estado["corrida"].close()
            print(f"  [guardado {args.nombre}_corrida{estado['n']}.txt]")
            estado["corrida"] = None

    def al_recibir(_, datos: bytearray):
        texto = datos.decode("utf-8", errors="ignore").strip()
        if not texto:
            return
        escribir(texto)
        if not texto.startswith(("RAW,", "D,")):
            print("  <-", texto)           # en pantalla solo los mensajes importantes

    try:
        async with bleak.BleakClient(disp) as cliente:
            await cliente.start_notify(UUID_TX, al_recibir)
            print(f"Conectado. Prefijo de archivos: {args.nombre}")
            print("Comandos: t=TARA  i=INICIAR  d=DETENER  c <g>=CAL  q=salir")
            cola = asyncio.Queue()
            asyncio.create_task(leer_teclado(cola))
            while cliente.is_connected:
                try:
                    tecla = await asyncio.wait_for(cola.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                if tecla == "q":
                    break
                if tecla.startswith("c "):
                    cmd = "CAL:" + tecla[2:].strip()
                elif tecla in COMANDOS:
                    cmd = COMANDOS[tecla]
                else:
                    print("  ? usar t, i, d, c <g> o q")
                    continue

                if cmd == "INICIAR":               # corrida nueva -> archivo nuevo
                    cerrar_corrida()
                    estado["n"] += 1
                    ruta = f"{args.nombre}_corrida{estado['n']}.txt"
                    estado["corrida"] = open(ruta, "w", encoding="utf-8")
                    estado["corrida"].write(
                        f"# corrida {estado['n']} · {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n{encabezado}")
                    print(f"  [corrida {estado['n']} -> {ruta}]")

                escribir(f"> {cmd}")
                await cliente.write_gatt_char(UUID_RX, cmd.encode(), response=True)

                if cmd == "DETENER":
                    await asyncio.sleep(0.5)       # deja llegar MEDICION_DETENIDA
                    cerrar_corrida()
            if not cliente.is_connected:
                print("Se cortó la conexión BLE. Lo recibido hasta ese momento quedó guardado.")
    finally:
        cerrar_corrida()
        completo.close()
    print(f"Listo. Archivos: {args.nombre}_corrida*.txt y {args.nombre}_completo.txt")


if __name__ == "__main__":
    asyncio.run(main())
