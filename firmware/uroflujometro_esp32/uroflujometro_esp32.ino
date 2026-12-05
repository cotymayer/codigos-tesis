/*
 * ============================================================================
 *  UROFLUJÓMETRO PORTÁTIL - FIRMWARE DEL ESP32
 *  Trabajo Final de Grado - Ingeniería Biomédica
 *  Constanza Mayer y Melody Paz
 * ============================================================================
 *
 *  QUÉ HACE ESTE PROGRAMA
 *  ----------------------
 *  El equipo mide la masa de orina que se acumula en el recipiente, W(t), con
 *  una celda de carga y el conversor HX711. A partir de esa masa el ESP32
 *  calcula el caudal Q(t) y los parámetros de la micción, y se los envía a la
 *  aplicación del celular por Bluetooth Low Energy (BLE).
 *
 *  Cadena de medición:
 *     celda de carga -> HX711 (24 bits, 10 lecturas/s) -> ESP32 -> BLE -> app
 *
 *  Como 1 g de agua (u orina) ocupa aproximadamente 1 ml, la masa en gramos se
 *  toma como volumen en mililitros, y la variación de masa por segundo (g/s)
 *  como caudal en ml/s.
 *
 *  FUNCIONAMIENTO PASO A PASO
 *  --------------------------
 *   1. Al encenderse, el LED verde parpadea: el equipo espera la conexión BLE.
 *   2. Cuando la app se conecta, el LED verde queda fijo.
 *   3. La app manda "TARA": el equipo promedia 20 lecturas con el recipiente
 *      vacío y guarda ese valor como cero. Si el recipiente se movió durante
 *      la tara, responde "TARA_INESTABLE" y hay que repetirla.
 *   4. La app manda "INICIAR": por cada lectura del HX711 (una cada ~100 ms)
 *      el equipo envía "D,<tiempo ms>,<masa g>,<caudal ml/s>". Avisa con
 *      "INICIO" y "FIN" cuando detecta el comienzo y el final de la micción,
 *      y al terminar manda "RESUMEN" con los parámetros clínicos.
 *   5. Si la batería baja de 3,53 V, el LED pasa a rojo y se avisa a la app.
 *
 *  PROCESAMIENTO DE LA SEÑAL (ver capítulos 7 y 10 de la tesis)
 *  -----------------------------------------------------------
 *   1. Usamos los 24 bits del HX711, sin descartar bits antes de filtrar.
 *   2. Promedio recortado: de las últimas 5 lecturas se descartan la mayor y
 *      la menor y se promedian las 3 restantes (Slattery y Nie, "A Reference
 *      Design for High-Performance, Low-Cost Weigh Scales", Analog Dialogue
 *      39-12, 2005). Así un pico aislado (una salpicadura, un golpe) no pasa
 *      al caudal, y la rampa de peso no se deforma.
 *   3. Caudal: es la pendiente de la recta de mínimos cuadrados ajustada a las
 *      últimas 9 masas, usando el tiempo real de cada lectura. Es mucho menos
 *      ruidoso que restar dos lecturas consecutivas.
 *   4. Caudal máximo (Qmax): se calcula sobre el caudal suavizado con un
 *      promedio móvil de 2 s, como lo define la ICS.
 *   5. El inicio, el fin y los parámetros clínicos se detectan sobre el caudal.
 *
 *  Los dos promedios atrasan la señal. Por eso corregimos el tiempo de cada
 *  valor: la masa y el caudal de un mismo mensaje "D" corresponden al mismo
 *  instante.
 *
 *  PRUEBA SIN LA APP
 *  -----------------
 *  Los mismos comandos (TARA, INICIAR, DETENER, CAL:<g>) se pueden escribir en
 *  el Monitor Serie del IDE de Arduino (115200 baudios). Todas las respuestas
 *  salen también por el puerto serie, así que se puede hacer una medición
 *  completa solo con la computadora.
 *
 *  PROTOCOLO BLE (servicio tipo UART de Nordic, mensajes de texto)
 *  ---------------------------------------------------------------
 *   App -> ESP32 (característica RX, escritura):
 *      TARA | INICIAR | DETENER | CAL:<gramos>
 *   ESP32 -> App (característica TX, notificación):
 *      TARA_EN_CURSO | TARA_OK | TARA_INESTABLE,<rango_g>
 *      MEDICION_INICIADA | MEDICION_DETENIDA
 *      D,<ms>,<g>,<q_ml_s>          dato de cada lectura
 *      INICIO,<ms> | FIN,<ms>       comienzo y final de la micción
 *      RAW,<ms>,<cuentas>           lectura cruda del HX711, sin filtrar
 *                                   (solo para diagnóstico; la app la ignora)
 *      RESUMEN,<vol_ml>,<qmax>,<qavg>,<t_flujo_s>,<t_miccion_s>,<t_a_qmax_s>
 *      BAT,<vbat> | BAT_BAJA | BAT_OK
 *      CAL_OK,<cuentas_por_gramo> | ERR:<motivo>
 *      HX_ERR,<rapidas>,<invalidas>,<saltos>   lecturas descartadas (acumuladas)
 *      ERR:HX_SIN_DATOS
 * ============================================================================
 */

#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <Preferences.h>   // memoria no volátil del ESP32 (guarda la calibración)

// ============================================================================
//  PINES
// ============================================================================
#define PIN_HX_DOUT    4    // datos del HX711
#define PIN_HX_SCK     5    // reloj del HX711
#define PIN_VBAT       34   // punto medio del divisor de la batería (pin del ADC1)
#define PIN_LED_VERDE  25   // ánodo verde del LED bicolor (resistencia serie de 150-220 Ω)
#define PIN_LED_ROJO   26   // ánodo rojo del LED bicolor (resistencia serie de 150-220 Ω)
                            // el cátodo común va a GND

// ============================================================================
//  BATERÍA
// ============================================================================
// La tensión de la batería (hasta 4,2 V) supera el rango del ADC, así que la
// medimos con un divisor resistivo: R1 entre la batería y el pin, R2 entre el
// pin y GND. En el pin queda V_MED = V_BAT * R2 / (R1 + R2).
const float R1_OHM             = 330000.0f;
const float R2_OHM             = 100000.0f;
const float VMED_ALARMA_MV     = 820.0f;   // equivale a 3,53 V de batería
const float VMED_RECUPERA_MV   = 840.0f;   // ~3,61 V: histéresis para que la alarma no titile
const uint32_t PERIODO_BAT_MS     = 1000;  // cada cuánto se lee el ADC
const uint32_t PERIODO_BAT_APP_MS = 5000;  // cada cuánto se envía la tensión a la app

// ============================================================================
//  LED
// ============================================================================
const uint32_t PARPADEO_MS = 500;          // 500 ms encendido / 500 ms apagado

// ============================================================================
//  BALANZA (HX711)
// ============================================================================
// El HX711 trabaja a 10 lecturas por segundo (pin RATE a GND, la configuración
// de fábrica de los módulos).
const float    PERIODO_MUESTRA_S = 0.1f;

// Bits que se descartan de la lectura de 24 bits. Lo dejamos en 0: con 12 bits
// cada cuenta vale ~1,4 g y el caudal sale en escalones de ~14 ml/s.
const uint8_t  BITS_DESCARTE     = 0;

// Factor de calibración (cuentas del HX711 por gramo), medido a 24 bits con
// tres masas de referencia (Tabla 7.1 de la tesis). Si se pone en 0, el equipo
// usa el valor guardado con el comando CAL:<gramos>.
const float    FACTOR_CAL_24BITS = 664.97f;

// Filtro
const uint8_t  M_VENTANA   = 5;   // promedio recortado: 5 lecturas, se promedian las 3 del medio
const uint8_t  N_PEND      = 9;   // lecturas para la pendiente (impar): 9 lecturas = 0,8 s
const uint8_t  N_QMAX      = 20;  // promedio móvil del caudal para Qmax: 20 valores = 2 s

// Tara
const uint8_t  N_TARA        = 20;    // 20 lecturas a 10 por segundo = 2 s
const float    TARA_UMBRAL_G = 2.0f;  // máxima diferencia (mayor - menor) aceptada en la tara

// Inicio y fin de la micción
const float    Q_UMBRAL       = 1.0f;   // ml/s: por encima de este caudal se considera que hay flujo
const uint8_t  K_INICIO       = 3;      // lecturas seguidas con flujo para marcar el inicio
const uint32_t PAUSA_FIN_MS   = 5000;   // 5 s sin flujo -> fin de la micción
const float    G_INICIO       = 3.0f;   // además, al menos 3 g en el recipiente para aceptar el inicio

// Validación de las lecturas del HX711. Protege contra un cable flojo, el pin
// DOUT al aire o interferencias. Una lectura rechazada NO entra al filtro.
const uint32_t MIN_INTERVALO_MS = 60;    // a 10 lecturas/s llega un dato cada ~100 ms; más rápido es un falso "dato listo"
const float    MAX_SALTO_G      = 50.0f; // salto imposible entre lecturas (50 g en 0,1 s = 500 ml/s)
const uint8_t  MAX_RECHAZOS     = 3;     // si el salto se repite 3 veces seguidas, se acepta: es un cambio real
const uint32_t TIMEOUT_HX_MS    = 1000;  // 1 s sin datos del HX711 -> aviso de error

// ============================================================================
//  BLUETOOTH LOW ENERGY
// ============================================================================
// Servicio UART de Nordic: una característica para recibir comandos (RX) y
// otra para enviar datos con notificaciones (TX).
#define NOMBRE_BLE     "Uroflujometro"
#define UUID_SERVICIO  "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define UUID_RX        "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
#define UUID_TX        "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"

// ============================================================================
//  VARIABLES DE ESTADO
// ============================================================================
BLEServer*         servidor = nullptr;
BLECharacteristic* txChar   = nullptr;
volatile bool conectado    = false;
volatile bool reiniciarAdv = false;

// Los comandos BLE llegan en otra tarea del ESP32; los pasamos al loop() a
// través de este buffer, protegido para que no se lea a medio escribir.
portMUX_TYPE muxCmd = portMUX_INITIALIZER_UNLOCKED;
portMUX_TYPE muxHX  = portMUX_INITIALIZER_UNLOCKED;
char cmdBuf[32];
volatile bool hayCmd = false;

Preferences prefs;

// Batería
float    vmedFiltradoMV = -1.0f;
bool     batBaja        = false;
uint32_t tUltBat        = 0;
uint32_t tUltBatApp     = 0;

// Tara y calibración
enum EstadoTara { TARA_NO, TARA_MIDIENDO, TARA_LISTA };
EstadoTara estadoTara = TARA_NO;
int32_t  bufTara[N_TARA];
uint8_t  nTara = 0;
float    offsetTara      = 0.0f;   // valor del recipiente vacío, en cuentas
float    cuentasPorGramo = 1.0f;

// Filtro
int32_t  ventana[M_VENTANA];            // últimas 5 lecturas crudas
uint8_t  idxVentana = 0, nVentana = 0;
float    salidaFiltro = 0.0f;           // promedio recortado, en cuentas

float    gHist[N_PEND];                 // últimas 9 masas netas filtradas (g)
uint32_t tHist[N_PEND];                 // tiempo de cada una (ms)
uint8_t  idxHist = 0, nHist = 0;

float    qBuf[N_QMAX];                  // últimos 20 caudales, para el Qmax suavizado
uint8_t  idxQ = 0, nQ = 0;
float    sumaQ = 0.0f;

// Medición
bool     midiendo        = false;
uint32_t t0Medicion      = 0;
bool     miccionIniciada = false;
bool     miccionTerminada = false;
uint8_t  cuentaInicio    = 0;
uint32_t tInicio = 0, tUltFlujo = 0, tQmax = 0;
float    qmax = 0.0f;
float    tiempoFlujoS = 0.0f;
uint32_t tMuestraPrev = 0;
uint32_t tPrimerFlujo = 0;
float    tFlujoRacha  = 0.0f;

// Diagnóstico del HX711
uint32_t tUltLectura   = 0;      // último "dato listo" (válido o no)
uint32_t tUltAceptada  = 0;
int32_t  xUltAceptada  = 0;
bool     hayUltAceptada = false;
uint8_t  rechazosSeguidos = 0;
uint32_t errRapidas = 0, errInvalidas = 0, errSaltos = 0;
uint32_t errReportados = 0;
uint32_t tUltReporte   = 0;
bool     avisoSinDatos = false;

// ============================================================================
//  UTILIDADES
// ============================================================================
// Envía un mensaje por el puerto serie y, si hay una app conectada, por BLE.
void enviar(const String& s) {
  Serial.println(s);
  if (!conectado || txChar == nullptr) return;
  txChar->setValue((uint8_t*)s.c_str(), s.length());
  txChar->notify();
}

// ============================================================================
//  EVENTOS BLE
// ============================================================================
class ServidorCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer* s) {
    conectado = true;
  }
  void onDisconnect(BLEServer* s) {
    conectado    = false;
    midiendo     = false;     // si se corta el enlace, se corta la medición
    reiniciarAdv = true;      // volver a anunciarse (el LED vuelve a parpadear)
  }
};

// Cuando la app escribe un comando, lo copiamos al buffer; se procesa en loop().
class RxCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* c) {
    String v = String(c->getValue().c_str());
    v.trim();
    portENTER_CRITICAL(&muxCmd);
    strncpy(cmdBuf, v.c_str(), sizeof(cmdBuf) - 1);
    cmdBuf[sizeof(cmdBuf) - 1] = '\0';
    hayCmd = true;
    portEXIT_CRITICAL(&muxCmd);
  }
};

// ============================================================================
//  LECTURA DEL HX711
// ============================================================================
// El HX711 avisa que tiene un dato nuevo poniendo DOUT en nivel bajo.
bool hxListo() {
  return digitalRead(PIN_HX_DOUT) == LOW;
}

// Lee los 24 bits (canal A, ganancia 128). Se envían 24 pulsos de reloj y se
// lee un bit en cada uno; el pulso 25 deja configurado el canal A con ganancia
// 128 para la lectura siguiente (hoja de datos del HX711).
int32_t hxLeer(bool& valida) {
  uint32_t v = 0;
  portENTER_CRITICAL(&muxHX);            // SCK no puede quedar en alto más de 60 us
  for (int i = 0; i < 24; i++) {
    digitalWrite(PIN_HX_SCK, HIGH);
    delayMicroseconds(1);
    v = (v << 1) | (uint32_t)digitalRead(PIN_HX_DOUT);
    digitalWrite(PIN_HX_SCK, LOW);
    delayMicroseconds(1);
  }
  // Pulso 25: próxima lectura en canal A, ganancia 128
  digitalWrite(PIN_HX_SCK, HIGH);
  delayMicroseconds(1);
  digitalWrite(PIN_HX_SCK, LOW);
  delayMicroseconds(1);
  portEXIT_CRITICAL(&muxHX);

  // Estos códigos no son una medición: saturación (+ o -) o bus pegado en 1
  valida = !(v == 0x7FFFFF || v == 0x800000 || v == 0xFFFFFF);

  if (v & 0x800000) v |= 0xFF000000;     // el dato viene en complemento a 2: extensión de signo
  return ((int32_t)v) >> BITS_DESCARTE;
}

// ============================================================================
//  FILTRO
// ============================================================================
void reiniciarFiltro() {
  nVentana = idxVentana = 0;
  nHist = idxHist = 0;
  nQ = idxQ = 0;
  sumaQ = 0.0f;
}

// Promedio recortado: suma las lecturas de la ventana, resta la mayor y la
// menor, y divide por las que quedan (Slattery y Nie, 2005).
float promedioRecortado() {
  int32_t suma = 0, mn = ventana[0], mx = ventana[0];
  for (uint8_t i = 0; i < nVentana; i++) {
    suma += ventana[i];
    if (ventana[i] < mn) mn = ventana[i];
    if (ventana[i] > mx) mx = ventana[i];
  }
  if (nVentana < 3) return (float)suma / nVentana;   // al arrancar, todavía no hay 3 lecturas
  return (float)(suma - mn - mx) / (nVentana - 2);
}

// CÁLCULO DEL CAUDAL
// El caudal es la velocidad con que aumenta la masa. Lo más simple sería
// restar dos lecturas seguidas y dividir por 0,1 s, pero al dividir por un
// tiempo tan corto cualquier pequeña variación de la masa se vuelve un salto
// grande del caudal (por ejemplo, 0,2 g de diferencia ya son 2 ml/s).
// Por eso ajustamos una recta por mínimos cuadrados a las últimas 9 masas
// (unos 0,8 s), usando el tiempo real de cada lectura, y tomamos su pendiente:
//     pendiente = sum((t - t_medio) * (g - g_medio)) / sum((t - t_medio)^2)
// Al usar 9 valores en lugar de 2, el ruido se reduce mucho.
// La pendiente sale en g/s, que equivale a ml/s.
float pendiente() {
  uint8_t i0 = idxHist;                           // la lectura más vieja (buffer circular lleno)
  uint32_t tRef = tHist[i0];
  float tm = 0, gm = 0;
  for (uint8_t k = 0; k < N_PEND; k++) {          // promedios de t y de g
    uint8_t i = (i0 + k) % N_PEND;
    tm += (tHist[i] - tRef) * 0.001f;
    gm += gHist[i];
  }
  tm /= N_PEND; gm /= N_PEND;
  float num = 0, den = 0;
  for (uint8_t k = 0; k < N_PEND; k++) {
    uint8_t i = (i0 + k) % N_PEND;
    float dt = (tHist[i] - tRef) * 0.001f - tm;
    num += dt * (gHist[i] - gm);
    den += dt * dt;
  }
  return den > 0 ? num / den : 0.0f;
}

// ============================================================================
//  TARA
// ============================================================================
// Se llama cuando ya se juntaron las 20 lecturas de la tara. Si el recipiente
// estuvo quieto (variación menor de 2 g), el promedio pasa a ser el cero.
void finalizarTara() {
  int32_t mn = bufTara[0], mx = bufTara[0];
  int64_t suma = 0;
  for (uint8_t i = 0; i < N_TARA; i++) {
    suma += bufTara[i];
    if (bufTara[i] < mn) mn = bufTara[i];
    if (bufTara[i] > mx) mx = bufTara[i];
  }
  float rangoG = (float)(mx - mn) / fabsf(cuentasPorGramo);

  if (rangoG <= TARA_UMBRAL_G) {
    offsetTara = (float)suma / N_TARA;
    estadoTara = TARA_LISTA;
    reiniciarFiltro();
    enviar("TARA_OK");
  } else {
    estadoTara = TARA_NO;                // no deja INICIAR hasta repetir la tara
    enviar("TARA_INESTABLE," + String(rangoG, 1));
  }
}

// ============================================================================
//  DETECCIÓN DE LA MICCIÓN Y PARÁMETROS CLÍNICOS
// ============================================================================
// Se llama con cada caudal nuevo.
//   tc = tiempo (ms desde INICIAR) del valor
//   q  = caudal en ese instante (ml/s)
//   g  = masa neta en ese instante (g)
//   dt = duración de la lectura (s)
void analizarMiccion(uint32_t tc, float q, float g, float dt) {
  if (miccionTerminada) return;

  // Caudal suavizado con un promedio móvil de 2 s (20 valores) para el Qmax
  if (nQ == N_QMAX) sumaQ -= qBuf[idxQ]; else nQ++;
  qBuf[idxQ] = q; sumaQ += q;
  idxQ = (idxQ + 1) % N_QMAX;
  float qSuav = sumaQ / nQ;

  bool hayFlujo = q > Q_UMBRAL;

  if (!miccionIniciada) {
    // INICIO: contamos las lecturas seguidas con flujo. El inicio se confirma
    // cuando hay 3 seguidas Y ya hay al menos 3 g en el recipiente, pero se
    // fecha en la PRIMERA de esas lecturas, para no perder el comienzo.
    if (hayFlujo) {
      if (cuentaInicio == 0) { tPrimerFlujo = tc; tFlujoRacha = 0.0f; }
      if (cuentaInicio < 255) cuentaInicio++;
      tFlujoRacha += dt;
    } else {
      cuentaInicio = 0;
    }
    if (cuentaInicio >= K_INICIO && g > G_INICIO) {
      miccionIniciada = true;
      tInicio      = tPrimerFlujo;
      tUltFlujo    = tc;
      tiempoFlujoS = tFlujoRacha;
      enviar("INICIO," + String(tInicio));
    }
    return;
  }

  // Tiempo de flujo: suma de las lecturas en las que hubo flujo (excluye pausas)
  if (hayFlujo) {
    tUltFlujo = tc;
    tiempoFlujoS += dt;
  }
  // CAUDAL MÁXIMO (Qmax)
  // Si tomáramos directamente el caudal más alto, un pico breve (por ejemplo,
  // el golpe del chorro al empezar) quedaría como Qmax aunque el caudal real
  // nunca haya sido ese. La ICS indica calcular el Qmax sobre la curva
  // promediada en 2 s (Schäfer et al., 2002). Por eso:
  //   1. guardamos siempre los últimos 20 caudales (20 x 0,1 s = 2 s);
  //   2. con cada caudal nuevo sacamos el más viejo, agregamos el nuevo y
  //      calculamos el promedio de esos 20 (qSuav, arriba);
  //   3. si ese promedio supera al Qmax guardado, lo reemplaza;
  //   4. al terminar la micción, el valor que quedó es el Qmax.
  // Ejemplo: si al empezar el chorro marca 25 ml/s durante 0,3 s y el resto
  // del tiempo 20 ml/s, sin promedio el Qmax daría 25 ml/s (falso); con el
  // promedio de 2 s, esos 3 valores se mezclan con 17 de 20 y da ~20,8 ml/s.
  // Solo se busca el máximo cuando ya hay 20 valores (ventana de 2 s completa).
  // El instante del Qmax se asigna al centro de la ventana de 2 s; con él se
  // calcula el tiempo hasta el Qmax.
  if (nQ == N_QMAX && qSuav > qmax) {
    qmax  = qSuav;
    int32_t tq = (int32_t)tc - (int32_t)((N_QMAX - 1) * 0.5f * dt * 1000);  // centro del promedio
    tQmax = tq > (int32_t)tInicio ? (uint32_t)tq : tInicio;
  }

  // FIN: 5 s seguidos sin flujo. Se calculan y envían los parámetros:
  //   Volumen           = masa neta en el recipiente al final (1 g = 1 ml)
  //   Tiempo de flujo   = suma de las lecturas con caudal > 1 ml/s (NO cuenta las pausas)
  //   Tiempo de micción = desde el inicio hasta la última lectura con flujo (SÍ incluye las pausas)
  //   Caudal medio      = volumen / tiempo de flujo (así lo define la ICS)
  //   Tiempo hasta Qmax = instante del Qmax - instante de inicio
  // Si la micción es continua, el tiempo de flujo y el de micción son casi
  // iguales; si hay una pausa de 3 s, el de micción la incluye y el de flujo no.
  // Ejemplo: 400 ml en 24 s de flujo -> caudal medio = 400 / 24 = 16,7 ml/s.
  // Todo se envía en un solo mensaje:
  //   RESUMEN,volumen,Qmax,Qavg,tiempo_flujo,tiempo_miccion,tiempo_hasta_Qmax
  if (tc - tUltFlujo >= PAUSA_FIN_MS) {
    miccionTerminada = true;
    float vol   = g;                       // volumen evacuado: masa final (el chorro ya no empuja)
    float tMicc = (tUltFlujo - tInicio) * 0.001f + dt;   // tiempo de micción, incluye la última lectura
    float qavg  = tiempoFlujoS > 0 ? vol / tiempoFlujoS : 0.0f;   // caudal medio = volumen / tiempo de flujo
    enviar("FIN," + String(tUltFlujo));
    enviar("RESUMEN," + String(vol, 0) + "," + String(qmax, 1) + "," + String(qavg, 1) + "," +
           String(tiempoFlujoS, 1) + "," + String(tMicc, 1) + "," +
           String((tQmax - tInicio) * 0.001f, 1));
  }
}

void nuevaMuestra(int32_t x, uint32_t tMuestra);   // se define más abajo

// ============================================================================
//  VALIDACIÓN DE CADA LECTURA
// ============================================================================
// Antes de procesar una lectura descartamos las imposibles:
//  1) "dato listo" demasiado seguido: a 10 lecturas/s el HX711 no puede dar un
//     dato cada pocos ms (pasa con DOUT al aire, un pin equivocado o el pin
//     RATE en 80 lecturas/s);
//  2) códigos de saturación o de bus pegado;
//  3) saltos físicamente imposibles respecto de la última lectura aceptada.
void recibirLectura(int32_t x, bool valida, uint32_t t) {
  bool rapida = hayUltAceptada && (t - tUltLectura) < MIN_INTERVALO_MS;
  tUltLectura = t;
  avisoSinDatos = false;

  if (rapida)  { errRapidas++;  return; }
  if (!valida) { errInvalidas++; return; }

  if (hayUltAceptada && estadoTara != TARA_MIDIENDO) {
    float saltoG = fabsf((float)(x - xUltAceptada)) / fabsf(cuentasPorGramo);
    if (saltoG > MAX_SALTO_G && rechazosSeguidos < MAX_RECHAZOS) {
      rechazosSeguidos++;
      errSaltos++;
      return;
    }
  }
  rechazosSeguidos = 0;
  xUltAceptada   = x;
  tUltAceptada   = t;
  hayUltAceptada = true;
  nuevaMuestra(x, t);
}

// Informa los errores del HX711 a la app y por el puerto serie, como máximo
// una vez por segundo.
void reportarErroresHX() {
  uint32_t ahora = millis();
  if (ahora - tUltReporte < 1000) return;
  tUltReporte = ahora;

  if (!avisoSinDatos && ahora - tUltLectura > TIMEOUT_HX_MS) {
    avisoSinDatos = true;
    enviar("ERR:HX_SIN_DATOS");
  }
  uint32_t total = errRapidas + errInvalidas + errSaltos;
  if (total != errReportados) {
    errReportados = total;
    enviar("HX_ERR," + String(errRapidas) + "," + String(errInvalidas) + "," + String(errSaltos));
  }
}

// ============================================================================
//  PROCESAMIENTO DE CADA LECTURA VÁLIDA (~cada 100 ms)
// ============================================================================
void nuevaMuestra(int32_t x, uint32_t tMuestra) {
  // Durante la tara solo juntamos las lecturas crudas
  if (estadoTara == TARA_MIDIENDO) {
    bufTara[nTara++] = x;
    if (nTara >= N_TARA) finalizarTara();
    return;
  }

  // PASO 1. Promedio recortado de las últimas 5 lecturas: se descartan la
  // mayor y la menor y se promedian las 3 restantes, para que una salpicadura
  // o un golpe aislado no pase a la medición.
  ventana[idxVentana] = x;
  idxVentana = (idxVentana + 1) % M_VENTANA;
  if (nVentana < M_VENTANA) nVentana++;
  salidaFiltro = promedioRecortado();

  if (estadoTara != TARA_LISTA || !midiendo) return;

  // Lectura cruda, sin ningún filtrado, con el mismo reloj que los mensajes
  // "D". Va en un mensaje aparte (RAW) para poder registrar la señal original
  // con una terminal BLE y analizarla en la computadora. La app no lo usa.
  uint32_t tRawMs = tMuestra > t0Medicion ? tMuestra - t0Medicion : 0;
  enviar("RAW," + String(tRawMs) + "," + String(x));

  // PASO 2. Conversión a gramos. El HX711 entrega "cuentas", no gramos:
  //     masa (g) = (lectura promediada - tara) / factor de calibración
  // con el factor de 664,97 cuentas/g (Tabla 7.1).
  // También se corrige el retardo del promedio recortado: el promedio de las
  // últimas 5 lecturas corresponde en realidad a la del medio, que es
  // 2 lecturas (200 ms) anterior a la actual.
  uint32_t retardoRec = (uint32_t)((M_VENTANA - 1) / 2 * PERIODO_MUESTRA_S * 1000);
  float g = (salidaFiltro - offsetTara) / cuentasPorGramo;

  gHist[idxHist] = g;
  tHist[idxHist] = tMuestra - retardoRec;
  idxHist = (idxHist + 1) % N_PEND;
  if (nHist < N_PEND) { nHist++; return; }   // esperamos a tener las 9 masas

  // PASO 3. Caudal = pendiente de las 9 masas, asignado a la masa central
  // de la ventana (así no queda atrasado respecto de la masa).
  float q = pendiente();
  uint8_t iC = (idxHist + N_PEND / 2) % N_PEND;
  uint32_t tc = tHist[iC] > t0Medicion ? tHist[iC] - t0Medicion : 0;
  float gC = gHist[iC];

  // Duración real de esta lectura (si es anómala, se usan los 0,1 s nominales)
  float dt = (tMuestra - tMuestraPrev) * 0.001f;
  if (dt <= 0 || dt > 0.5f) dt = PERIODO_MUESTRA_S;
  tMuestraPrev = tMuestra;

  // PASO 4. Inicio, fin y parámetros clínicos
  analizarMiccion(tc, q, gC, dt);

  // PASO 5. Envío del dato a la app: tiempo (ms), masa (g) y caudal (ml/s)
  enviar("D," + String(tc) + "," + String(gC, 1) + "," + String(q, 2));
}

// ============================================================================
//  COMANDOS DE LA APP (o del Monitor Serie)
// ============================================================================
void procesarComando(const String& cmd) {
  if (cmd == "TARA") {
    if (midiendo) { enviar("ERR:MIDIENDO"); return; }
    nTara = 0;
    estadoTara = TARA_MIDIENDO;
    enviar("TARA_EN_CURSO");

  } else if (cmd == "INICIAR") {
    // Solo se puede medir con una tara válida. Se reinician todos los
    // parámetros y el reloj de la medición.
    if (estadoTara != TARA_LISTA) { enviar("ERR:SIN_TARA"); return; }
    midiendo         = true;
    miccionIniciada  = false;
    miccionTerminada = false;
    cuentaInicio     = 0;
    qmax = 0.0f; tQmax = 0; tiempoFlujoS = 0.0f;
    nHist = idxHist = 0;
    nQ = idxQ = 0; sumaQ = 0.0f;
    t0Medicion   = millis();
    tMuestraPrev = t0Medicion;
    enviar("MEDICION_INICIADA");

  } else if (cmd == "DETENER") {
    midiendo = false;
    enviar("MEDICION_DETENIDA");

  } else if (cmd.startsWith("CAL:")) {
    // Calibración: con el recipiente tarado se coloca una masa conocida y se
    // manda CAL:<gramos>. El factor (cuentas por gramo) se guarda en memoria.
    if (estadoTara != TARA_LISTA) { enviar("ERR:SIN_TARA"); return; }
    if (midiendo)                 { enviar("ERR:MIDIENDO"); return; }
    float gRef = cmd.substring(4).toFloat();
    float neto = salidaFiltro - offsetTara;
    if (gRef <= 0 || fabsf(neto) < 1.0f) { enviar("ERR:CAL_INVALIDA"); return; }
    cuentasPorGramo = neto / gRef;
    prefs.putFloat("cpg", cuentasPorGramo);
    enviar("CAL_OK," + String(cuentasPorGramo, 4));

  } else {
    enviar("ERR:CMD_DESCONOCIDO");
  }
}

// ============================================================================
//  BATERÍA
// ============================================================================
// Una vez por segundo promedia 16 lecturas del ADC y las suaviza con un filtro
// exponencial (80 % el valor anterior, 20 % el nuevo) para que la tensión no
// salte con el consumo del Bluetooth.
void leerBateria() {
  uint32_t ahora = millis();
  if (ahora - tUltBat < PERIODO_BAT_MS) return;
  tUltBat = ahora;

  uint32_t suma = 0;
  for (int i = 0; i < 16; i++) suma += analogReadMilliVolts(PIN_VBAT);
  float vmed = suma / 16.0f;

  vmedFiltradoMV = (vmedFiltradoMV < 0) ? vmed : 0.8f * vmedFiltradoMV + 0.2f * vmed;

  if (!batBaja && vmedFiltradoMV < VMED_ALARMA_MV) {
    batBaja = true;
    enviar("BAT_BAJA");
  } else if (batBaja && vmedFiltradoMV > VMED_RECUPERA_MV) {
    batBaja = false;
    enviar("BAT_OK");
  }

  // Tensión de la batería a partir de la del divisor: V_BAT = V_MED * (R1 + R2) / R2
  if (conectado && ahora - tUltBatApp >= PERIODO_BAT_APP_MS) {
    tUltBatApp = ahora;
    float vbat = vmedFiltradoMV * (R1_OHM + R2_OHM) / R2_OHM / 1000.0f;
    enviar("BAT," + String(vbat, 2));
  }
}

// ============================================================================
//  LED
// ============================================================================
// Batería bien:  verde parpadeando (sin conexión) / verde fijo (conectado)
// Batería baja:  rojo parpadeando (sin conexión)  / rojo fijo (conectado)
void actualizarLed() {
  bool fase      = ((millis() / PARPADEO_MS) % 2) == 0;
  bool encendido = conectado ? true : fase;

  digitalWrite(PIN_LED_VERDE, (!batBaja && encendido) ? HIGH : LOW);
  digitalWrite(PIN_LED_ROJO,  ( batBaja && encendido) ? HIGH : LOW);
}

// ============================================================================
//  SETUP: se ejecuta una vez al encender
// ============================================================================
void setup() {
  Serial.begin(115200);
  Serial.setTimeout(50);   // para leer comandos del Monitor Serie sin bloquear

  pinMode(PIN_LED_VERDE, OUTPUT);
  pinMode(PIN_LED_ROJO,  OUTPUT);
  digitalWrite(PIN_LED_VERDE, LOW);
  digitalWrite(PIN_LED_ROJO,  LOW);

  pinMode(PIN_HX_DOUT, INPUT);
  pinMode(PIN_HX_SCK,  OUTPUT);
  digitalWrite(PIN_HX_SCK, LOW);   // con SCK en bajo el HX711 queda activo

  // Chequeo de arranque del HX711: se leen 4 datos y se mide cada cuánto llegan.
  //  - DOUT nunca baja              -> HX711 sin alimentación o pin DOUT/SCK equivocado
  //  - DOUT no sube tras la lectura -> DOUT pegado a GND, al aire o pin equivocado
  //  - intervalo de ~12 ms          -> pin RATE en 80 lecturas/s (el firmware espera 10)
  {
    bool ok = true; uint32_t tPrev = 0, intervalo = 0;
    for (int i = 0; i < 4 && ok; i++) {
      uint32_t t0 = millis();
      while (digitalRead(PIN_HX_DOUT) == HIGH && millis() - t0 < 1000) {}
      if (digitalRead(PIN_HX_DOUT) == HIGH) {
        Serial.println("ERROR HX711: DOUT nunca baja (sin alimentacion o pin DOUT/SCK equivocado)");
        ok = false; break;
      }
      uint32_t t = millis();
      bool v; int32_t x = hxLeer(v);
      if (digitalRead(PIN_HX_DOUT) == LOW) {
        Serial.println("ERROR HX711: DOUT sigue en LOW despues de leer (pegado a GND, flotante o pin equivocado)");
        ok = false; break;
      }
      if (i >= 2) intervalo = t - tPrev;   // las primeras lecturas pueden venir del asentamiento
      tPrev = t;
      Serial.println("HX711 lectura de prueba: " + String(x) + (v ? "" : " (codigo invalido)"));
    }
    if (ok) {
      Serial.println("HX711 responde. Intervalo entre datos: " + String(intervalo) + " ms");
      if (intervalo < MIN_INTERVALO_MS)
        Serial.println("AVISO: el HX711 esta en 80 SPS (pin RATE). El firmware espera 10 SPS.");
    }
  }

  // ADC de la batería: V_MED máxima ~0,97 V -> atenuación de 2,5 dB (rango ~0,1 a 1,25 V)
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_VBAT, ADC_2_5db);

  // Factor de calibración: el del código o, si es 0, el guardado con CAL:<g>
  prefs.begin("urofl", false);
  if (FACTOR_CAL_24BITS != 0.0f) {
    cuentasPorGramo = FACTOR_CAL_24BITS / (float)(1UL << BITS_DESCARTE);
  } else {
    cuentasPorGramo = prefs.getFloat("cpg", 1.0f);
  }
  Serial.println("Cuentas por gramo: " + String(cuentasPorGramo, 4));

  // Bluetooth: servidor, servicio UART y anuncio
  BLEDevice::init(NOMBRE_BLE);
  BLEDevice::setMTU(185);   // paquetes de hasta 185 bytes (la app también pide este MTU)
  servidor = BLEDevice::createServer();
  servidor->setCallbacks(new ServidorCallbacks());

  BLEService* servicio = servidor->createService(UUID_SERVICIO);

  txChar = servicio->createCharacteristic(UUID_TX, BLECharacteristic::PROPERTY_NOTIFY);
  txChar->addDescriptor(new BLE2902());

  BLECharacteristic* rxChar = servicio->createCharacteristic(
      UUID_RX, BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_WRITE_NR);
  rxChar->setCallbacks(new RxCallbacks());

  servicio->start();

  BLEAdvertising* adv = BLEDevice::getAdvertising();
  adv->addServiceUUID(UUID_SERVICIO);
  adv->setScanResponse(true);
  BLEDevice::startAdvertising();

  Serial.println("Listo. Esperando conexion BLE...");
}

// ============================================================================
//  LOOP: se repite continuamente
// ============================================================================
void loop() {
  // 1. Después de una desconexión, volver a anunciarse
  if (reiniciarAdv) {
    reiniciarAdv = false;
    delay(300);
    BLEDevice::startAdvertising();
    Serial.println("Desconectado. Publicitando de nuevo...");
  }

  // 2. Comandos recibidos por BLE
  if (hayCmd) {
    char copia[32];
    portENTER_CRITICAL(&muxCmd);
    strncpy(copia, cmdBuf, sizeof(copia));
    hayCmd = false;
    portEXIT_CRITICAL(&muxCmd);
    procesarComando(String(copia));
  }

  // 2b. Comandos escritos en el Monitor Serie (para probar sin la app)
  if (Serial.available()) {
    String linea = Serial.readStringUntil('\n');
    linea.trim();
    linea.toUpperCase();
    if (linea.length() > 0) {
      Serial.println("> " + linea);
      procesarComando(linea);
    }
  }

  // 3. Lectura nueva del HX711: validación, filtro, caudal y envío a la app
  if (hxListo()) {
    uint32_t t = millis();
    bool valida;
    int32_t x = hxLeer(valida);
    recibirLectura(x, valida, t);
  }
  reportarErroresHX();

  // 4. Batería y LED
  leerBateria();
  actualizarLed();
}
