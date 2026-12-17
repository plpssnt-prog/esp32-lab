// wificsi: sensore di movimento e presenza con il Wi-Fi (Channel State Information)
//
// La scheda chiede al router una risposta ("ping") decine di volte al secondo.
// Per ogni risposta il chip Wi-Fi misura come il segnale arriva su 52 sottoportanti
// (CSI): una persona che si muove nella stanza cambia i percorsi del segnale e quindi
// la forma di questo "profilo". Qui, per ogni pacchetto del router:
//   - ampiezza delle 52 sottoportanti (L-LTF), normalizzata sulla media
//     (cosi' i cambi di guadagno automatico del ricevitore non contano);
//   - "variazione" = differenza media dal pacchetto precedente (movimento);
//   - somma del profilo, per la media che Python confronta con la stanza vuota (presenza).
// Python legge i totali qualche volta al secondo con wificsi.read().
//
// API:
//   wificsi.start(hz=50, ip=None)  avvia (serve il Wi-Fi collegato); ip: a chi chiedere
//                                  le risposte, di solito il router (predefinito)
//   wificsi.stop()
//   wificsi.read() -> (pacchetti, rssi_medio, variazione_media, variazione_max, profilo)
//                     profilo: bytes di 52 valori, 64 = ampiezza media (None se 0 pacchetti)
//   wificsi.active() -> bool
//   wificsi.total() -> pacchetti CSI ricevuti dal router dall'avvio

#include <math.h>
#include <string.h>

#include "py/runtime.h"
#include "py/obj.h"
#include "py/mperrno.h"

#include "esp_wifi.h"
#include "esp_netif.h"
#include "ping/ping_sock.h"
#include "lwip/ip_addr.h"
#include "freertos/FreeRTOS.h"

#define NSC 52

#if !CONFIG_ESP_WIFI_CSI_ENABLED
#error "wificsi richiede CONFIG_ESP_WIFI_CSI_ENABLED=y"
#endif

static portMUX_TYPE csi_mux = portMUX_INITIALIZER_UNLOCKED;
static bool csi_on = false;
static uint8_t csi_bssid[6];
static float csi_prev[NSC];
static bool csi_have_prev = false;
static uint32_t csi_total = 0;
// totali dall'ultima read()
static uint32_t acc_n = 0;
static int32_t acc_rssi = 0;
static float acc_diff = 0, acc_max = 0;
static float acc_prof[NSC];
static esp_ping_handle_t csi_ping = NULL;

// Indice della sottoportante nel buffer L-LTF (64 coppie immaginario/reale, ordine 0..31, -32..-1):
// valide 1..26 e 38..63 (= -26..-1). 0 e' la DC, 27..37 sono di guardia.
static inline int sc_index(int j) {
    return j < 26 ? j + 1 : j + 12;
}

static void csi_cb(void *ctx, wifi_csi_info_t *info) {
    if (!info || !info->buf || info->len < 128) {
        return;
    }
    if (memcmp(info->mac, csi_bssid, 6) != 0) {
        return;   // solo i pacchetti del router (o del dispositivo scelto)
    }
    const int8_t *b = info->buf;
    float a[NSC];
    float s = 0;
    for (int j = 0; j < NSC; j++) {
        int k = sc_index(j);
        if (k == 1 && info->first_word_invalid) {
            k = 2;    // i primi 4 byte non sono validi: copio la sottoportante vicina
        }
        float im = b[2 * k], re = b[2 * k + 1];
        a[j] = sqrtf(re * re + im * im);
        s += a[j];
    }
    if (s < NSC) {
        return;   // segnale vuoto
    }
    float inv = NSC / s;
    float d = 0;
    for (int j = 0; j < NSC; j++) {
        a[j] *= inv;
        if (csi_have_prev) {
            d += fabsf(a[j] - csi_prev[j]);
        }
    }
    d /= NSC;
    bool primo = !csi_have_prev;
    memcpy(csi_prev, a, sizeof(a));
    csi_have_prev = true;

    portENTER_CRITICAL(&csi_mux);
    csi_total++;
    acc_n++;
    acc_rssi += info->rx_ctrl.rssi;
    for (int j = 0; j < NSC; j++) {
        acc_prof[j] += a[j];
    }
    if (!primo) {
        acc_diff += d;
        if (d > acc_max) {
            acc_max = d;
        }
    }
    portEXIT_CRITICAL(&csi_mux);
}

static void csi_reset_acc(void) {
    portENTER_CRITICAL(&csi_mux);
    acc_n = 0;
    acc_rssi = 0;
    acc_diff = 0;
    acc_max = 0;
    memset(acc_prof, 0, sizeof(acc_prof));
    portEXIT_CRITICAL(&csi_mux);
}

static void ping_stop(void) {
    if (csi_ping) {
        esp_ping_stop(csi_ping);
        esp_ping_delete_session(csi_ping);
        csi_ping = NULL;
    }
}

static mp_obj_t wificsi_stop(void) {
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
    wificsi_stop();

    wifi_ap_record_t ap;
    if (esp_wifi_sta_get_ap_info(&ap) != ESP_OK) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: Wi-Fi non collegato"));
    }
    esp_netif_t *netif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    esp_netif_ip_info_t ipi;
    if (!netif || esp_netif_get_ip_info(netif, &ipi) != ESP_OK || ipi.gw.addr == 0) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("wificsi: nessun indirizzo IP"));
    }
    memcpy(csi_bssid, ap.bssid, 6);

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

    // il risparmio energetico del Wi-Fi fa perdere pacchetti: lo spengo
    esp_wifi_set_ps(WIFI_PS_NONE);

    wifi_csi_config_t cfg = {
        .lltf_en = true,
        .htltf_en = false,
        .stbc_htltf2_en = false,
        .ltf_merge_en = false,
        .channel_filter_en = false,
        .manu_scale = false,
        .shift = 0,
        .dump_ack_en = false,
    };
    csi_have_prev = false;
    csi_reset_acc();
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
    check(esp_ping_new_session(&pc, &cbs, &csi_ping), "sessione ping");
    check(esp_ping_start(csi_ping), "avvio ping");
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(wificsi_start_obj, 0, wificsi_start);

static mp_obj_t wificsi_read(void) {
    uint32_t n;
    int32_t rssi;
    float diff, mx;
    float prof[NSC];
    portENTER_CRITICAL(&csi_mux);
    n = acc_n;
    rssi = acc_rssi;
    diff = acc_diff;
    mx = acc_max;
    memcpy(prof, acc_prof, sizeof(prof));
    acc_n = 0;
    acc_rssi = 0;
    acc_diff = 0;
    acc_max = 0;
    memset(acc_prof, 0, sizeof(acc_prof));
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
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_read_obj, wificsi_read);

static mp_obj_t wificsi_active(void) {
    return mp_obj_new_bool(csi_on);
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_active_obj, wificsi_active);

static mp_obj_t wificsi_total(void) {
    return mp_obj_new_int_from_uint(csi_total);
}
static MP_DEFINE_CONST_FUN_OBJ_0(wificsi_total_obj, wificsi_total);

static const mp_rom_map_elem_t wificsi_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_wificsi) },
    { MP_ROM_QSTR(MP_QSTR_start), MP_ROM_PTR(&wificsi_start_obj) },
    { MP_ROM_QSTR(MP_QSTR_stop), MP_ROM_PTR(&wificsi_stop_obj) },
    { MP_ROM_QSTR(MP_QSTR_read), MP_ROM_PTR(&wificsi_read_obj) },
    { MP_ROM_QSTR(MP_QSTR_active), MP_ROM_PTR(&wificsi_active_obj) },
    { MP_ROM_QSTR(MP_QSTR_total), MP_ROM_PTR(&wificsi_total_obj) },
    { MP_ROM_QSTR(MP_QSTR_SUBCARRIERS), MP_ROM_INT(NSC) },
};
static MP_DEFINE_CONST_DICT(wificsi_globals, wificsi_globals_table);

const mp_obj_module_t wificsi_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&wificsi_globals,
};

MP_REGISTER_MODULE(MP_QSTR_wificsi, wificsi_user_cmodule);
