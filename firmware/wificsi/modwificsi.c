// wificsi: sensore di movimento e presenza con il Wi-Fi (Channel State Information)
//
// La scheda chiede al router una risposta ("ping") decine di volte al secondo.
// Per ogni risposta il chip Wi-Fi misura come il segnale arriva su 52 sottoportanti
// (CSI): una persona che si muove nella stanza cambia i percorsi del segnale e quindi
// la forma di questo "profilo". Qui, per ogni pacchetto ricevuto:
//   - ampiezza delle 52 sottoportanti (L-LTF), normalizzata sulla media
//     (cosi' i cambi di guadagno automatico del ricevitore non contano);
//   - "variazione" = differenza media dal pacchetto precedente della stessa sorgente (movimento);
//   - somma del profilo, per la media che Python confronta con la stanza vuota (presenza).
// Python legge i totali qualche volta al secondo con wificsi.read().
//
// Sorgenti: 0 = il router; fino a 4 altre schede ESP32 Lab (linee scheda-scheda).
// Con wificsi.mesh(hz) la scheda trasmette pacchetti ESP-NOW in broadcast (OFDM, MCS0):
// le altre schede li ricevono e ne misurano il CSI, come per le risposte del router.
//
// API:
//   wificsi.start(hz=50, ip=None)  avvia (serve il Wi-Fi collegato); ip: a chi chiedere
//                                  le risposte, di solito il router (predefinito)
//   wificsi.stop()                 ferma tutto (anche mesh)
//   wificsi.read(mac=None) -> (pacchetti, rssi_medio, variazione_media, variazione_max, profilo)
//                     mac None = router, altrimenti i 6 byte del MAC di un'altra scheda;
//                     profilo: bytes di 52 valori, 64 = ampiezza media (None se 0 pacchetti)
//   wificsi.peers(lista_di_mac)    le altre schede da misurare (al massimo 4)
//   wificsi.mesh(hz=20)            trasmette pacchetti ESP-NOW (0 = smette)
//   wificsi.active() -> bool
//   wificsi.total() -> pacchetti CSI ricevuti dal router dall'avvio

#include <math.h>
#include <string.h>

#include "py/runtime.h"
#include "py/obj.h"
#include "py/mperrno.h"

#include "esp_wifi.h"
#include "esp_now.h"
#include "esp_netif.h"
#include "ping/ping_sock.h"
#include "lwip/ip_addr.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define NSC 52
#define MAXSRC 5

#if !CONFIG_ESP_WIFI_CSI_ENABLED
#error "wificsi richiede CONFIG_ESP_WIFI_CSI_ENABLED=y"
#endif

typedef struct {
    bool used;
    uint8_t mac[6];
    float prev[NSC];        // solo nella callback (task del Wi-Fi)
    bool have_prev;
    // totali dall'ultima read() (protetti da csi_mux)
    uint32_t n;
    int32_t rssi;
    float diff, mx;
    float prof[NSC];
} src_t;

static portMUX_TYPE csi_mux = portMUX_INITIALIZER_UNLOCKED;
static src_t src[MAXSRC];
static bool csi_on = false;
static uint32_t csi_total = 0;
// diagnostica: pacchetti CSI visti in tutto e scartati, con il motivo
static uint32_t dg_cb = 0, dg_corti = 0, dg_altri = 0, dg_vuoti = 0;
static uint8_t dg_mac[6];
static uint32_t dg_ht = 0, dg_stbc = 0;
static int dg_mcs = -1, dg_rssi = 0;
static esp_ping_handle_t csi_ping = NULL;

static const uint8_t BCAST[6] = { 0xff, 0xff, 0xff, 0xff, 0xff, 0xff };
static const uint8_t MAGIC[4] = { 'E', 'L', 'A', 'B' };
static bool now_on = false;
static volatile int now_period = 0;   // ms tra due pacchetti, 0 = fermo
static TaskHandle_t now_task = NULL;

// Indice della sottoportante nel buffer L-LTF (64 coppie immaginario/reale, ordine 0..31, -32..-1):
// valide 1..26 e 38..63 (= -26..-1). 0 e' la DC, 27..37 sono di guardia.
static inline int sc_index(int j) {
    return j < 26 ? j + 1 : j + 12;
}

static int find_src(const uint8_t *mac) {
    for (int i = 0; i < MAXSRC; i++) {
        if (src[i].used && memcmp(src[i].mac, mac, 6) == 0) {
            return i;
        }
    }
    return -1;
}

static void csi_cb(void *ctx, wifi_csi_info_t *info) {
    dg_cb++;
    if (info) {
        if (info->rx_ctrl.sig_mode) {
            dg_ht++;
        }
        if (info->rx_ctrl.stbc) {
            dg_stbc++;
        }
        dg_mcs = info->rx_ctrl.sig_mode ? info->rx_ctrl.mcs : -1;
        dg_rssi = info->rx_ctrl.rssi;
    }
    if (!info || !info->buf || info->len < 128) {
        dg_corti++;
        return;
    }
    int i = find_src(info->mac);
    if (i < 0) {
        dg_altri++;
        memcpy(dg_mac, info->mac, 6);
        return;   // solo il router e le schede scelte
    }
    src_t *s = &src[i];
    const int8_t *b = info->buf;
    float a[NSC];
    float tot = 0;
    for (int j = 0; j < NSC; j++) {
        int k = sc_index(j);
        if (k == 1 && info->first_word_invalid) {
            k = 2;    // i primi 4 byte non sono validi: copio la sottoportante vicina
        }
        float im = b[2 * k], re = b[2 * k + 1];
        a[j] = sqrtf(re * re + im * im);
        tot += a[j];
    }
    if (tot < NSC) {
        dg_vuoti++;
        return;   // segnale vuoto
    }
    float inv = NSC / tot;
    float d = 0;
    for (int j = 0; j < NSC; j++) {
        a[j] *= inv;
        if (s->have_prev) {
            d += fabsf(a[j] - s->prev[j]);
        }
    }
    d /= NSC;
    bool primo = !s->have_prev;
    memcpy(s->prev, a, sizeof(a));
    s->have_prev = true;

    portENTER_CRITICAL(&csi_mux);
    if (i == 0) {
        csi_total++;
    }
    s->n++;
    s->rssi += info->rx_ctrl.rssi;
    for (int j = 0; j < NSC; j++) {
        s->prof[j] += a[j];
    }
    if (!primo) {
        s->diff += d;
        if (d > s->mx) {
            s->mx = d;
        }
    }
    portEXIT_CRITICAL(&csi_mux);
}

static void reset_src(src_t *s) {
    s->n = 0;
    s->rssi = 0;
    s->diff = 0;
    s->mx = 0;
    memset(s->prof, 0, sizeof(s->prof));
}

// ---------------------------------------------------------------- ESP-NOW (linee scheda-scheda)
// Oltre ai pacchetti "ELAB" (solo per il CSI) le schede si mandano i dati con "ELAD":
// passano direttamente via radio, anche se il router blocca i broadcast tra i dispositivi.
#define RXQ 8
#define NOWMAX 246
typedef struct {
    uint8_t mac[6];
    uint8_t len;
    uint8_t data[NOWMAX];
} nowmsg_t;
static nowmsg_t rxq[RXQ];
static volatile int rxq_w = 0, rxq_r = 0;
static uint32_t now_rx = 0, now_rx_dati = 0;

static void now_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
    if (!info || len < 4 || memcmp(data, MAGIC, 3) != 0) {
        return;
    }
    now_rx++;
    if (data[3] != 'D' || len <= 4) {
        return;
    }
    now_rx_dati++;
    int n = len - 4 > NOWMAX ? NOWMAX : len - 4;
    portENTER_CRITICAL(&csi_mux);
    int nx = (rxq_w + 1) % RXQ;
    if (nx != rxq_r) {             // coda piena: perdo il messaggio
        memcpy(rxq[rxq_w].mac, info->src_addr, 6);
        rxq[rxq_w].len = n;
        memcpy(rxq[rxq_w].data, data + 4, n);
        rxq_w = nx;
    }
    portEXIT_CRITICAL(&csi_mux);
}

// send(dati): manda fino a 246 byte a tutte le schede (serve mesh() attivo). False se non parte.
static mp_obj_t wificsi_send(mp_obj_t dati) {
    mp_buffer_info_t bi;
    mp_get_buffer_raise(dati, &bi, MP_BUFFER_READ);
    if (bi.len > NOWMAX) {
        mp_raise_ValueError(MP_ERROR_TEXT("al massimo 246 byte"));
    }
    if (!now_on) {
        return mp_const_false;
    }
    uint8_t pk[4 + NOWMAX];
    memcpy(pk, "ELAD", 4);
    memcpy(pk + 4, bi.buf, bi.len);
    return mp_obj_new_bool(esp_now_send(BCAST, pk, 4 + bi.len) == ESP_OK);
}
static MP_DEFINE_CONST_FUN_OBJ_1(wificsi_send_obj, wificsi_send);

// recv() -> (mac, dati) oppure None
static mp_obj_t wificsi_recv(void) {
    nowmsg_t m;
    bool c = false;
    portENTER_CRITICAL(&csi_mux);
    if (rxq_r != rxq_w) {
        m = rxq[rxq_r];
        rxq_r = (rxq_r + 1) % RXQ;
        c = true;
    }
    portEXIT_CRITICAL(&csi_mux);
    if (!c) {
        return mp_const_none;
    }
    mp_obj_t t[2] = { mp_obj_new_bytes(m.mac, 6), mp_obj_new_bytes(m.data, m.len) };
    return mp_obj_new_tuple(2, t);
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_recv_obj, wificsi_recv);

static void now_loop(void *arg) {
    uint8_t pk[8];
    uint32_t seq = 0;
    memcpy(pk, MAGIC, 4);
    while (now_period > 0) {
        seq++;
        memcpy(pk + 4, &seq, 4);
        esp_now_send(BCAST, pk, sizeof(pk));   // se la coda e' piena salto un giro
        vTaskDelay(pdMS_TO_TICKS(now_period));
    }
    now_task = NULL;
    vTaskDelete(NULL);
}

static void mesh_stop(void) {
    if (now_period > 0) {
        now_period = 0;
        for (int i = 0; i < 50 && now_task; i++) {
            vTaskDelay(pdMS_TO_TICKS(10));
        }
    }
    if (now_on) {
        esp_now_deinit();
        now_on = false;
    }
}

static mp_obj_t wificsi_mesh(size_t n_args, const mp_obj_t *args) {
    int hz = n_args ? mp_obj_get_int(args[0]) : 20;
    if (hz < 0 || hz > 100) {
        mp_raise_ValueError(MP_ERROR_TEXT("hz: da 0 a 100"));
    }
    mesh_stop();
    if (hz == 0) {
        return mp_const_none;
    }
    esp_err_t e = esp_now_init();
    if (e != ESP_OK) {
        mp_raise_msg_varg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: ESP-NOW (%s)"), esp_err_to_name(e));
    }
    now_on = true;
    esp_now_peer_info_t p = { 0 };
    memcpy(p.peer_addr, BCAST, 6);
    p.channel = 0;                 // il canale del router
    p.ifidx = WIFI_IF_STA;
    p.encrypt = false;
    esp_now_add_peer(&p);
    esp_now_register_recv_cb(now_recv);
    // OFDM: i pacchetti 802.11b (1 Mbit/s, predefiniti per ESP-NOW) non hanno il CSI
    esp_now_rate_config_t rc = { .phymode = WIFI_PHY_MODE_HT20, .rate = WIFI_PHY_RATE_MCS0_LGI, .ersu = false, .dcm = false };
    esp_now_set_peer_rate_config(BCAST, &rc);
    esp_now_set_wake_window(65535);   // sempre in ascolto (anche con il Bluetooth attivo)
    now_period = 1000 / hz;
    if (xTaskCreate(now_loop, "wificsi_now", 2560, NULL, 3, &now_task) != pdPASS) {
        now_period = 0;
        mesh_stop();
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: task ESP-NOW"));
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(wificsi_mesh_obj, 0, 1, wificsi_mesh);

static mp_obj_t wificsi_peers(mp_obj_t lista) {
    size_t n;
    mp_obj_t *items;
    mp_obj_get_array(lista, &n, &items);
    if (n > MAXSRC - 1) {
        mp_raise_ValueError(MP_ERROR_TEXT("al massimo 4 schede"));
    }
    uint8_t macs[MAXSRC - 1][6];
    for (size_t i = 0; i < n; i++) {
        mp_buffer_info_t bi;
        mp_get_buffer_raise(items[i], &bi, MP_BUFFER_READ);
        if (bi.len != 6) {
            mp_raise_ValueError(MP_ERROR_TEXT("MAC: 6 byte"));
        }
        memcpy(macs[i], bi.buf, 6);
    }
    portENTER_CRITICAL(&csi_mux);
    for (int i = 1; i < MAXSRC; i++) {
        src_t *s = &src[i];
        bool tieni = s->used && (size_t)(i - 1) < n && memcmp(s->mac, macs[i - 1], 6) == 0;
        if (!tieni) {
            s->used = (size_t)(i - 1) < n;
            if (s->used) {
                memcpy(s->mac, macs[i - 1], 6);
            }
            s->have_prev = false;
            reset_src(s);
        }
    }
    portEXIT_CRITICAL(&csi_mux);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(wificsi_peers_obj, wificsi_peers);

// ---------------------------------------------------------------- avvio e arresto
static void ping_stop(void) {
    if (csi_ping) {
        esp_ping_stop(csi_ping);
        esp_ping_delete_session(csi_ping);
        csi_ping = NULL;
    }
}

static mp_obj_t wificsi_stop(void) {
    mesh_stop();
    ping_stop();
    if (csi_on) {
        esp_wifi_set_csi(false);
        esp_wifi_set_csi_rx_cb(NULL, NULL);
        csi_on = false;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_stop_obj, wificsi_stop);

static void check(esp_err_t e, const char *cosa) {
    if (e != ESP_OK) {
        wificsi_stop();
        mp_raise_msg_varg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: %s (%s)"), cosa, esp_err_to_name(e));
    }
}

static mp_obj_t wificsi_start(size_t n_args, const mp_obj_t *pos, mp_map_t *kw) {
    enum { ARG_hz, ARG_ip };
    static const mp_arg_t allowed[] = {
        { MP_QSTR_hz, MP_ARG_INT, {.u_int = 50} },
        { MP_QSTR_ip, MP_ARG_OBJ, {.u_obj = mp_const_none} },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed)];
    mp_arg_parse_all(n_args, pos, kw, MP_ARRAY_SIZE(allowed), allowed, args);
    int hz = args[ARG_hz].u_int;
    if (hz < 1 || hz > 200) {
        mp_raise_ValueError(MP_ERROR_TEXT("hz: da 1 a 200"));
    }
    ping_stop();
    if (csi_on) {
        esp_wifi_set_csi(false);
        csi_on = false;
    }

    wifi_ap_record_t ap;
    if (esp_wifi_sta_get_ap_info(&ap) != ESP_OK) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: Wi-Fi non collegato"));
    }
    esp_netif_t *netif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    esp_netif_ip_info_t ipi;
    if (!netif || esp_netif_get_ip_info(netif, &ipi) != ESP_OK || ipi.gw.addr == 0) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: nessun indirizzo IP"));
    }

    ip_addr_t target;
    if (args[ARG_ip].u_obj != mp_const_none) {
        const char *s = mp_obj_str_get_str(args[ARG_ip].u_obj);
        if (!ipaddr_aton(s, &target)) {
            mp_raise_ValueError(MP_ERROR_TEXT("indirizzo IP non valido"));
        }
        // le risposte di un altro dispositivo passano dal router: il mittente radio e' sempre il router
    } else {
        ip_addr_t gw = IPADDR4_INIT(ipi.gw.addr);
        target = gw;
    }

    // il risparmio energetico del Wi-Fi fa perdere pacchetti: lo spengo (non permesso con il Bluetooth)
    esp_wifi_set_ps(WIFI_PS_NONE);

    wifi_csi_config_t cfg = {
        .lltf_en = true,
        // anche HT-LTF e STBC: alcune schede (ESP32 classica) e alcuni router non danno il CSI
        // dei pacchetti 802.11n se sono spenti. Uso sempre solo i primi 128 byte (L-LTF).
        .htltf_en = true,
        .stbc_htltf2_en = true,
        .ltf_merge_en = false,
        .channel_filter_en = false,
        .manu_scale = false,
        .shift = 0,
        .dump_ack_en = false,
    };
    portENTER_CRITICAL(&csi_mux);
    src[0].used = true;
    memcpy(src[0].mac, ap.bssid, 6);
    for (int i = 0; i < MAXSRC; i++) {
        src[i].have_prev = false;
        reset_src(&src[i]);
    }
    portEXIT_CRITICAL(&csi_mux);
    check(esp_wifi_set_csi_config(&cfg), "configurazione CSI");
    check(esp_wifi_set_csi_rx_cb(csi_cb, NULL), "callback CSI");
    check(esp_wifi_set_csi(true), "avvio CSI");
    csi_on = true;

    esp_ping_config_t pc = ESP_PING_DEFAULT_CONFIG();
    pc.target_addr = target;
    pc.count = ESP_PING_COUNT_INFINITE;
    pc.interval_ms = 1000 / hz;
    pc.timeout_ms = 1000;
    pc.data_size = 1;
    pc.task_stack_size = 3072;
    pc.task_prio = 2;
    esp_ping_callbacks_t cbs = { 0 };
    // Il ping serve solo per la linea verso il router. Se manca memoria o un socket
    // (succede sulle ESP32 senza PSRAM) il CSI resta acceso: le linee tra le schede
    // (ESP-NOW) funzionano lo stesso. Restituisce True se il ping e' partito.
    for (int prova = 0; prova < 3; prova++) {
        if (esp_ping_new_session(&pc, &cbs, &csi_ping) == ESP_OK) {
            if (esp_ping_start(csi_ping) == ESP_OK) {
                return mp_const_true;
            }
            ping_stop();
        }
        csi_ping = NULL;
        vTaskDelay(pdMS_TO_TICKS(300));
    }
    return mp_const_false;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(wificsi_start_obj, 0, wificsi_start);

// ---------------------------------------------------------------- lettura
static mp_obj_t wificsi_read(size_t n_args, const mp_obj_t *args) {
    int i = 0;
    if (n_args && args[0] != mp_const_none) {
        mp_buffer_info_t bi;
        mp_get_buffer_raise(args[0], &bi, MP_BUFFER_READ);
        if (bi.len != 6) {
            mp_raise_ValueError(MP_ERROR_TEXT("MAC: 6 byte"));
        }
        portENTER_CRITICAL(&csi_mux);
        i = find_src(bi.buf);
        portEXIT_CRITICAL(&csi_mux);
        if (i <= 0) {
            mp_raise_ValueError(MP_ERROR_TEXT("scheda non registrata con peers()"));
        }
    }
    uint32_t n;
    int32_t rssi;
    float diff, mx;
    float prof[NSC];
    portENTER_CRITICAL(&csi_mux);
    src_t *s = &src[i];
    n = s->n;
    rssi = s->rssi;
    diff = s->diff;
    mx = s->mx;
    memcpy(prof, s->prof, sizeof(prof));
    reset_src(s);
    portEXIT_CRITICAL(&csi_mux);

    mp_obj_t t[5];
    t[0] = mp_obj_new_int_from_uint(n);
    if (n == 0) {
        t[1] = mp_const_none;
        t[2] = mp_obj_new_float(0);
        t[3] = mp_obj_new_float(0);
        t[4] = mp_const_none;
    } else {
        t[1] = mp_obj_new_float((float)rssi / n);
        // la prima variazione dopo start() non c'e': la media e' comunque una buona stima
        t[2] = mp_obj_new_float(diff / n);
        t[3] = mp_obj_new_float(mx);
        uint8_t p[NSC];
        for (int j = 0; j < NSC; j++) {
            float v = prof[j] / n * 64.0f + 0.5f;
            p[j] = v > 255 ? 255 : (uint8_t)v;
        }
        t[4] = mp_obj_new_bytes(p, NSC);
    }
    return mp_obj_new_tuple(5, t);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(wificsi_read_obj, 0, 1, wificsi_read);

static mp_obj_t wificsi_active(void) {
    return mp_obj_new_bool(csi_on);
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_active_obj, wificsi_active);

static mp_obj_t wificsi_total(void) {
    return mp_obj_new_int_from_uint(csi_total);
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_total_obj, wificsi_total);

// diag() -> (csi_visti, corti, altri_mittenti, vuoti, ultimo_altro_mac, ping_inviati, ping_risposte, bssid,
//           di cui 802.11n, di cui STBC, ultimo MCS (-1 = 11g), ultimo RSSI,
//           pacchetti ESP-NOW ricevuti, di cui con dati)
static mp_obj_t wificsi_diag(void) {
    uint32_t tx = 0, rx = 0;
    if (csi_ping) {
        esp_ping_get_profile(csi_ping, ESP_PING_PROF_REQUEST, &tx, sizeof(tx));
        esp_ping_get_profile(csi_ping, ESP_PING_PROF_REPLY, &rx, sizeof(rx));
    }
    mp_obj_t t[14] = {
        mp_obj_new_int_from_uint(dg_cb), mp_obj_new_int_from_uint(dg_corti),
        mp_obj_new_int_from_uint(dg_altri), mp_obj_new_int_from_uint(dg_vuoti),
        mp_obj_new_bytes(dg_mac, 6), mp_obj_new_int_from_uint(tx), mp_obj_new_int_from_uint(rx),
        mp_obj_new_bytes(src[0].mac, 6),
        mp_obj_new_int_from_uint(dg_ht), mp_obj_new_int_from_uint(dg_stbc),
        mp_obj_new_int(dg_mcs), mp_obj_new_int(dg_rssi),
        mp_obj_new_int_from_uint(now_rx), mp_obj_new_int_from_uint(now_rx_dati),
    };
    return mp_obj_new_tuple(14, t);
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_diag_obj, wificsi_diag);

static const mp_rom_map_elem_t wificsi_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_wificsi) },
    { MP_ROM_QSTR(MP_QSTR_start), MP_ROM_PTR(&wificsi_start_obj) },
    { MP_ROM_QSTR(MP_QSTR_stop), MP_ROM_PTR(&wificsi_stop_obj) },
    { MP_ROM_QSTR(MP_QSTR_read), MP_ROM_PTR(&wificsi_read_obj) },
    { MP_ROM_QSTR(MP_QSTR_peers), MP_ROM_PTR(&wificsi_peers_obj) },
    { MP_ROM_QSTR(MP_QSTR_mesh), MP_ROM_PTR(&wificsi_mesh_obj) },
    { MP_ROM_QSTR(MP_QSTR_active), MP_ROM_PTR(&wificsi_active_obj) },
    { MP_ROM_QSTR(MP_QSTR_total), MP_ROM_PTR(&wificsi_total_obj) },
    { MP_ROM_QSTR(MP_QSTR_diag), MP_ROM_PTR(&wificsi_diag_obj) },
    { MP_ROM_QSTR(MP_QSTR_send), MP_ROM_PTR(&wificsi_send_obj) },
    { MP_ROM_QSTR(MP_QSTR_recv), MP_ROM_PTR(&wificsi_recv_obj) },
    { MP_ROM_QSTR(MP_QSTR_SUBCARRIERS), MP_ROM_INT(NSC) },
    { MP_ROM_QSTR(MP_QSTR_VERSION), MP_ROM_INT(6) },
};
static MP_DEFINE_CONST_DICT(wificsi_globals, wificsi_globals_table);

const mp_obj_module_t wificsi_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&wificsi_globals,
};

MP_REGISTER_MODULE(MP_QSTR_wificsi, wificsi_user_cmodule);
