# ESP32 Lab

PWA (tema chiaro, in italiano) con **44 progetti MicroPython** per ESP32-S3, dal LED che lampeggia alla macchinina con telecamera, alla domotica (clima, antifurto, luci, telecomando IR, fughe di acqua e gas, cucina sicura con orologio, gas, fornello e telecamera, anche a batteria) all’irrigazione del terrazzo a energia solare, al sensore di movimento e presenza che usa solo il Wi-Fi del router (CSI), all’orologio con meteo da Internet, al riconoscimento con l’AI di cosa vede la fotocamera, al distributore di crocchette a orario e allo scanner 3D di stanze e oggetti. Dal telefono scegli il progetto, vedi componenti e collegamenti, carichi il codice sulla scheda (Bluetooth o USB) e lo comandi dal pannello di controllo.

Scheda di riferimento: **Freenove ESP32-S3 WROOM CAM** (N8R8, fotocamera OV2640/OV3660), con i componenti del kit Elegoo UNO R3 Super Starter più alcuni componenti consigliati.

## Come funziona

```
PWA (Chrome, Cloudflare Worker)
  ├─ Web Bluetooth (Nordic UART) ─┐
  └─ Web Serial / WebUSB ─────────┴─► runtime ESP32 Lab (main.py) ─► app.py (progetto)
```

1. **Firmware**: MicroPython 1.27 con fotocamera e sensore Wi-Fi CSI (`public/fw/micropython-cam-csi-freenove-s3.bin`: build `FREENOVE_ESP32S3_CAM` di [micropython-camera-API](https://github.com/cnadler86/micropython-camera-API) v0.6.2, MIT, più il modulo `wificsi` di `firmware/`; il firmware precedente senza CSI è `micropython-cam-freenove-s3.bin`). Si installa dalla pagina *Scheda* con [esptool-js](https://github.com/espressif/esptool-js) (serve Web Serial: Chrome su PC o Android 17+).
2. **Runtime** (`public/board/main.py`): installato una volta via USB. Avvia il BLE, riceve i file e i comandi (righe JSON), esegue `app.py` come task asyncio, inoltra log ed errori.
3. **Progetti** (`public/board/projects/*.py`): ogni progetto espone `async def main(lab)`.

### API per i progetti

| Funzione | Uso |
|---|---|
| `lab.on(nome, fn)` | `fn(valore)` chiamata quando la PWA invia il comando `nome` |
| `lab.send(chiave, valore)` | aggiorna i widget collegati a `chiave` |
| `lab.log(...)` | messaggio nella PWA |
| `await lab.wifi()` | collega il Wi-Fi salvato, restituisce l'IP o `None` |
| `await lab.serve(handler)` | server web: `async handler(path, query, writer)` |
| `await lab.reply(w, body, ctype)` | risposta HTTP |

Pulizia: usa `try/finally` in `main`; quando il progetto viene fermato il task riceve `CancelledError`.

### Protocollo (righe JSON, `\n`)

PWA → scheda: `hello`, `put {f,o,d(base64),end}`, `meta {id,name}`, `run`, `stop`, `c {c,v}`, `wifi {ssid,pw}`, `name {v}`, `reset`.
Scheda → PWA: `info`, `state`, `k {k,v}`, `log`, `err`, `ack`, `ip`, `web`. Via USB le righe della scheda hanno il prefisso `@@`; il caricamento via USB usa la raw REPL.

## Internet (comandi da fuori casa)

`src/index.js` è il Worker: serve la PWA (asset) e sotto `/api/` fa da ponte con un Durable Object per scheda (`Relay`, SQLite).
- La scheda (runtime ≥ 1.2) apre un WebSocket `wss://…/api/ws?role=board&dev=…&key=…` e lo tiene vivo con un ping ogni 30 s.
- La PWA apre `wss://…/api/ws?role=app&dev=…&key=…`: i messaggi JSON del protocollo passano invariati nei due sensi.
- Il primo collegamento registra l'hash SHA-256 della chiave; poi una chiave diversa riceve 403.
- `lab.foto(jpeg)` manda una foto (frame binario): l'ultima resta in `/api/img`, `/api/img?meta=1` dà l'ora dello scatto.
- Il codice `dev:key` si genera nella pagina Scheda (passo 4) e si può copiare su altri telefoni.

### Allarmi su Telegram (familiari)
- Una volta sola: crea un bot con @BotFather su Telegram e salva il token come secret `TG_TOKEN` del Worker
  (dashboard Cloudflare › Workers › esp32-lab › Settings › Variables and Secrets).
- Pagina Scheda › 4 · Internet › «Crea link di invito»: il Worker imposta da solo il webhook `/tg` (protetto da un segreto
  ricavato dal token) e dà un link `t.me/<bot>?start=<dev>-<codice>` valido 7 giorni. Chi lo apre riceve gli allarmi.
- Ogni notifica della scheda (`{"t":"notify",…}`) va anche su Telegram; con `"foto":1` segue l'ultima foto della scheda.
- Comandi nel bot: `/foto` (scatta e manda una foto), `/stato` (ultimo `riepilogo` inviato dalla scheda), `/stop`.
- Battito: se la scheda manda `veglia` (minuti), il Durable Object avvisa (app e Telegram) quando non riceve `riepilogo` per quel tempo e nessuna scheda è collegata; `veglia` 0 lo spegne.
- Endpoint: `POST /api/tg/invito`, `GET /api/tg/persone`, `POST /api/tg/rimuovi`.

## Struttura

```
public/
  index.html, css/, js/          PWA (app.js, conn.js, widgets.js, flash.js, projects.js)
  board/main.py                  runtime della scheda
  board/projects/                codice MicroPython dei progetti
  fw/                            firmware MicroPython + fotocamera
  vendor/                        esptool-js 0.7.1, web-serial-polyfill 1.0.15
  pdf/                           PDF dei progetti e manuale
  sw.js, manifest.webmanifest    PWA offline
src/index.js                     Worker: asset + ponte Internet (Durable Object Relay)
wrangler.jsonc                   configurazione Worker, binding RELAY e migrazione SQLite
```

## Aggiungere un progetto

1. Crea `public/board/projects/nome.py` con `async def main(lab)`.
2. Aggiungi la voce in `public/js/projects.js` (`PROJECTS`): livello, componenti, collegamenti, note, widget del pannello.
3. Widget disponibili: `figura`, `cascata`, `mappa`, `toggle`, `slider`, `button`, `buttons`, `color`, `text`, `value`, `led`, `chart`, `pad`, `joystick`, `piano`, `matrix`, `radar`, `web`, `camera`, `scan3d` (nuvola di punti 3D, `public/js/scan3d.js`).
4. Se aggiungi file, aggiornali nell'elenco `SHELL` di `sw.js` e incrementa `VERSION`.

## Disegni e PDF

- Ogni progetto ha uno schema dei collegamenti generato da `public/js/diagram.js` a partire dai dati `wiring` (scheda sulla Freenove Breakout Board FNK0091 → componenti).
- Vista di stampa: `#/stampa/<id>` (singolo progetto) e `#/stampa/tutti` (manuale).
- Guide PDF in `public/pdf/` (una per progetto, stile UNO Lab: disegno, cosa serve, passo passo, se non funziona, codice + `ESP32-Lab-manuale.pdf`). Contenuti specifici in `tools/guide_data.py`, disegni realistici (breakout Freenove + breadboard, stile UNO Lab) in `tools/disegni.py`; le stesse immagini finiscono in `public/img/disegni/` per la PWA (serve `pdftoppm`). Dopo aver modificato i progetti:
  ```
  python3 tools/guide.py
  ```

## Orologio e meteo

Progetto `x_meteo_orologio.py` (livello 7, `board: 'devkit'`: ESP32 classica DevKit; lo schema usa i piedini della scheda). Display a 4 cifre 5641AS (catodo comune, senza driver) e LCD 1602 a 4 bit senza modulo I2C.
- **Display a 4 cifre senza transistor** (breadboard a destra della scheda, piedini del lato destro): si accende un segmento alla volta su tutte le cifre (segmenti a–g e punto su GPIO19/22/16/5/18/21/4/17, catodi delle cifre su GPIO13/15/2/23 tramite 220 Ω), così ogni piedino della cifra porta al massimo un LED. Un `Timer(0)` da 1 ms scrive direttamente i registri GPIO `W1TS/W1TC`; la luminosità si regola con fasi vuote.
- **LCD** (fuori dalla breadboard, piedini del lato sinistro): RS GPIO32, E GPIO33, D4–D7 GPIO25/26/27/14; contrasto con potenziometro su V0 (breadboard di sinistra). Pagine a rotazione (tempo attuale, min/max di oggi e domani, percepita/umidità/vento, alba/tramonto).
- **Disegni**: `tools/disegni.py` ha due disegni a tutta pagina (`PAGINE`) e i passi foro per foro (`montaggio()`), generati dagli stessi dati.
- **Dati**: ora con NTP (ogni 6 h) e fuso da `utc_offset_seconds` di Open-Meteo (ora legale automatica); meteo da `api.open-meteo.com` ogni 15 min, città con `geocoding-api.open-meteo.com` (predefinita Lucca, impostazioni in `orologio.json`).

## Cosa vede la fotocamera (AI)

Progetto `x_visione_ai.py` (livello 7, Freenove, nessun filo). La scheda scatta in VGA, manda il JPEG al ponte (`lab.foto`) e subito dopo la riga `{"t":"vedi"}` (stessa coda, quindi arriva dopo la foto). Il Durable Object `Relay` (`visione()` in `src/index.js`) passa l’ultima foto a un modello Workers AI con la vista (`@cf/meta/llama-4-scout-17b-16e-instruct`, poi `@cf/thinkingmachines/inkling-2-small`), chiede un JSON `{persone, animali[{tipo,quanti}], scena, descrizione}` (la descrizione è di 4–6 frasi: ambiente, oggetti con colori e posizione, persone e animali, luce, cose insolite) e lo rimanda alla scheda come comando `visione`. Limiti: una richiesta ogni 3 s e 3000 al giorno. In automatico la scheda manda la foto solo se la grandezza del JPEG cambia più del 4% (o ogni 5 minuti).

## Occhio in cucina (app separata)

App a sé in `public/cucina/` (indirizzo `/cucina/`, manifest e icona propri): solo la scheda Freenove con la fotocamera e un powerbank, nessun sensore. Usa lo stesso Worker, il codice della scheda in `cucina:net` (se manca, quello di ESP32 Lab `lab:net`; «Usa su un altro telefono» mostra un QR con il link `/cucina/#codice=dev:chiave`) e gli stessi avvisi Telegram/app; non compare nell’elenco dei progetti e si installa sulla scheda dalla sua pagina (sostituisce il progetto presente).

- **Scheda** (`public/cucina/scheda.py`): uno scatto ogni 4 s, confrontato sulla scheda con l’ultimo analizzato (luminosità di 20×15 caselle dall’immagine YUV; con sensori JPEG la grandezza del file). La foto va all’AI (`lab.foto` + `{"t":"vedi","modo":"cucina"}`) se la scena è cambiata (al massimo ogni 30 s; ogni casella ha una sua soglia, che sale dove qualcosa si muove ma l’AI non vede nessuno e scende dove vede persone; un secondo scatto scarta gli sfarfallii; se cambiano 180 caselle su 300 la telecamera è stata spostata e le soglie ripartono), oppure ogni 10 minuti, 2 se c’è qualcuno, 30 s con un sospetto aperto. Alla partenza dice il motivo (`avvio`: `corrente`, `riavvio`, `programma`), che finisce tra gli eventi: utile per scoprire un powerbank che cede. Resta sempre sveglia: molti powerbank si spengono con consumi troppo bassi.
- **Ponte** (`src/cucina.js`, funzioni pure; `cucina*` in `src/index.js`): stato, impostazioni e ultimi 500 eventi (l’app ne chiede 10 alla volta: `GET /api/cucina?da=10`) nel Durable Object. Persone: l’entrata si annota subito, l’uscita dopo due foto senza nessuno (la seconda dopo 45 s); `gente` conta visite e tempo del giorno (ora italiana). Non riconosce chi è. Avvisi a scelta: entra qualcuno (`entra`: `no`, `sempre`, `notte` 22–7, al massimo uno ogni 10 minuti), nessuno da `nessuno` ore (0 = mai), persona a terra (`terra`). Fumo, fuoco e persona a terra: avviso solo dopo una seconda foto di conferma, guardata da un altro modello. AI muta per 5 volte: avviso. Scheda muta: `veglia` a 15 minuti; `vive()` riconosce dai ping i collegamenti rimasti aperti dopo una mancanza di corrente.
- **Archivio foto**: ogni foto analizzata va nella tabella SQLite `foto` del Durable Object (`archivio*` in `src/index.js`), entro `spazio` MB (0, 50, 200, 500; predefinito 200) e 30 giorni. Si tolgono prima le più vecchie senza avvisi; quelle importanti solo se occupano più di metà spazio. `GET /api/cucina/foto` (elenco, `prima=`, `imp=1`, `persone=1`) o `?ts=` (JPEG); azione `cancella` con l’ora di una foto o `tutte`.
- **Video in diretta**: l’app manda `{"t":"video","v":1}`, il ponte ordina alla scheda `video` per 300 s e inoltra i fotogrammi (byte `V` + JPEG) solo a chi guarda, senza salvarli. Si spegne allo scadere, in pausa o quando nessuno guarda più. `scheda.py` usa una maschera WebSocket nulla per le immagini, altrimenti ogni byte passerebbe da Python. Se cambia il programma, aumentare `VER` in `scheda.py` e `app.js`.
- **Radio**: invii bloccati oltre 40 s e TLS fino a 15 s con segnale buono (-62 dBm). Contromisure in `scheda.py`: clock della fotocamera a 8 MHz invece di 20 e Bluetooth non annunciato mentre la scheda è online (torna visibile dopo un minuto senza Internet o a programma fermo).
- **Diagnosi**: nel registro di Cloudflare il ponte scrive `scheda_info` (diario, segnale, memoria), `scheda_diario`, `scheda_log` (`Invio: … kB in … s`, errori) `video` (fotogrammi e kB) e `vista` (quante persone, tempo dell’AI, foto di oggi; non la descrizione); niente rete, IP o MAC.
- **Consumo dell’AI**: circa 5 neuroni a foto con Gemma 4 (26 con Llama 4 Scout, usato per le conferme e di riserva); la quota gratuita di Workers AI è 10.000 al giorno per tutto l’account. Oltre `massimo` foto al giorno (600) restano solo i controlli fissi.
- **API**: `GET /api/cucina` (stato), `POST /api/cucina` `{azione, v}` con `guarda`, `pausa` (minuti, 0 = riprendi), `cfg` `{entra, nessuno, terra, massimo, spazio}`, `prova`.
- **Test**: `node --test test/*.test.mjs` `python3 test/test_scheda_cucina.py` e `python3 test/test_mittente.py` (invio dal runtime al ponte).

È un aiuto in più: al buio vede poco, non sente il gas e può sbagliare. Non sostituisce i rilevatori di gas e di fumo.

## Distributore di crocchette

Progetto `x_cibo_gatti.py` (livello 7, `board: 'devkit'`). Ruota a 6 scomparti in un barattolo coricato, mossa dal 28BYJ-48 (ULN2003 su GPIO25/26/27/14): un sesto di giro = uno scomparto, con una piccola scossa avanti-indietro contro i blocchi. Serbatoio: bottiglia da 5 L capovolta; livello con HC-SR04 sul coperchio (Trig GPIO32, Echo GPIO33 tramite partitore 1k/2k), tarato vuoto/pieno. Orari e dosi in grammi nel widget `orari` (`widgets.js`: righe ora + quantità + interruttore, salvate con un solo comando), taratura in grammi per giro. Ora da NTP con l’ora legale italiana; un pasto non dato (scheda spenta o motore occupato) viene recuperato entro 30 minuti, gli orari salvati dopo l’ora del pasto valgono da domani. Avvisi con `lab.notifica` a ogni pasto e sotto il 20 %. La guida PDF ha due pagine di disegni (costruzione e collegamenti) e la sezione «Costruzione» (`costruzione` in `guide_data.py`).

## Sensore Wi-Fi (CSI)

Progetto `x_wifi_csi.py` (livello 7): movimento e presenza di persone usando solo il segnale del router, più antifurto con foto e avvisi.

- Modulo C `firmware/wificsi/modwificsi.c` (MicroPython): `wificsi.start(hz=50, ip=None)` attiva il CSI (solo L-LTF, 52 sottoportanti, filtro sul BSSID del router) e un ping continuo al gateway per avere pacchetti di ritorno; `wificsi.read()` restituisce `(pacchetti, rssi, variazione_media, variazione_max, profilo)` dall'ultima lettura. Per ogni pacchetto le ampiezze sono normalizzate sulla media (il guadagno automatico non conta); la variazione è la differenza media dal pacchetto precedente, il profilo (52 byte, 64 = media) serve a confrontare la stanza con quella vuota.
- In Python: calibrazione a stanza vuota (media e deviazione standard della variazione, profilo medio), movimento = variazione sopra `media + k·dev.std` per 0,5 s, presenza = movimento recente oppure profilo diverso dalla stanza vuota per più di 3 s; il profilo di riferimento segue lentamente i cambiamenti dopo 5 minuti di stanza vuota.
- Disegni nella PWA (`public/js/wifiviz.js`): widget `figura` (omino animato secondo `mov`/`soglia`/`pres`: fermo, cammina, movimento forte; non la posizione vera) e `cascata` (chiave `csi`: profilo di 52 byte in esadecimale 4 volte al secondo, mostrato come variazioni rispetto a una media lenta oppure come forma del segnale).
- Il runtime 1.5 segnala `csi` in `info`: la PWA avvisa se il firmware non ha il modulo.
- **Più schede** (progetto `x_wifi_csi_nodo.py`, «scheda aggiuntiva», per ESP32 classiche DevKit): `wificsi.mesh(hz=20)` manda pacchetti ESP-NOW in broadcast (HT20 MCS0, quindi OFDM con CSI) e `wificsi.peers([mac, …])` registra fino a 4 schede; `wificsi.read(mac)` legge la linea verso quella scheda. Le schede si scambiano i dati sia con UDP broadcast sulla porta 5005 sia direttamente via ESP-NOW (`wificsi.send(dati)` / `wificsi.recv()`, pacchetti «ELAD», utile se il router blocca i broadcast); `wificsi.diag()` dà i contatori per la diagnosi (JSON `t:'csi'` con le linee `[mov/soglia, dev/soglia, pacchetti/s]`); la Freenove è la principale, unisce le linee (6 con 3 schede), fa partire la calibrazione di tutte e imposta la sensibilità. Zone: vettore di disturbo delle linee confrontato per similarità coseno con le zone imparate (30 s di cammino per zona, servono ≥ 3 linee). Widget `mappa` (chiave `rete`: schede, linee colorate, omino e nome della zona; i pallini si spostano e la posizione resta nel telefono). Con ≥ 3 linee l’antifurto chiede due conferme.
- Compilazione: `firmware/build.sh [cartella] [s3|esp32|tutti]` (ESP-IDF v5.5.1, MicroPython v1.27.0, camera-API v0.6.2, mp_jpeg fissato a un commit, `CONFIG_ESP_WIFI_CSI_ENABLED=y`): `micropython-cam-csi-freenove-s3.bin` (S3, scritto a 0x0) e `micropython-csi-esp32.bin` (ESP32 classica `ESP32_GENERIC`, solo wificsi, scritto a 0x1000). `flash.js` sceglie il file in base al chip. GitHub Actions (`.github/workflows/firmware.yml`) li compila a ogni modifica di `firmware/` e li salva in `public/fw/`.

## Scanner 3D

Progetto `x_scanner3d.py` (livello 8): motore 28BYJ-48 (GPIO41/40/39/38) per i 360°, servo (GPIO42) per l’inclinazione, laser VL53L1X in I2C (SDA 21, SCL 47), fotocamera per i colori.

- La scheda manda `scan` (`{modo, passo, R, hs, n}` all’inizio, `{fine, punti}` alla fine) e `p3d`: una colonna alla volta, `[az×10, el×10, mm, 0xRRGGBB | -1]`.
- Il widget `scan3d` calcola x, y, z (stanza: coordinate sferiche; oggetto: sensore fermo a distanza R e altezza hs dal piatto, punti ruotati indietro dell’angolo del piatto), li mostra con un visore WebGL senza librerie ed esporta PLY e OBJ con i colori. L’ultima scansione resta anche nel telefono (`localStorage`).
- Ricostruzione densa con AI (`public/js/scan3d-ai.js`): la scheda manda una foto JPEG ogni `foto_ogni` gradi (`foto3d` `{i, az, k, n, d}` a pezzi in base64, codificata via software con `jpeg`). Nel telefono Depth Anything V2 Small (transformers.js 4.3.2 da jsDelivr, WebGPU o WASM) dà la disparità per pixel; per ogni foto si stima `1/Z = a·D + b` con i punti del laser che cadono nella foto (se sono tutti alla stessa profondità si usa il rapporto b/a delle altre foto). Campo visivo e verso di rotazione si stimano provando le combinazioni che si accordano meglio col laser.
- Archivio online nel Durable Object della scheda: `GET /api/scans`, `POST /api/scan` (JSON `{name, modo, passo, R, hs, fov, foto_ogni, pts, foto}`), `GET /api/scan?id=`, `POST /api/scan/del {id}`; massimo 20 scansioni, salvate a pezzi da 100 kB.

## Pubblicazione

Worker Cloudflare collegato a questo repo (Workers → Create → Import a repository). Nessun build: `npx wrangler deploy` pubblica `src/index.js`, la cartella `public` e crea il Durable Object.

## Limiti noti

- La PWA è in https, la scheda in http sulla rete locale: le pagine Wi-Fi/fotocamera si aprono in una scheda separata (`http://IP/`).
- USB dal telefono: Web Serial su Android 17+, altrimenti WebUSB con polyfill (porta USB nativa, classe CDC). Il flash del firmware richiede Web Serial.
- Codice dei progetti scritto per la scheda Freenove ma non ancora provato sull'hardware: i pin sono nella pagina *Componenti*.

## App Android (Capacitor)

La cartella `app/` contiene l'app Android: apre il sito (quindi si aggiorna da sola come la PWA) e aggiunge
- **Bluetooth nativo** (`@capacitor-community/bluetooth-le`): resta collegato, ricorda l'ultima scheda e si ricollega da solo;
- **notifiche dalla scheda** (`@capacitor/push-notifications`, Firebase Cloud Messaging): nel progetto si usa `lab.notifica(titolo, testo)` (runtime 1.4).

GitHub Actions (`.github/workflows/android.yml`) costruisce l'APK a ogni modifica di `app/` e lo pubblica nella release
[`app-latest`](https://github.com/plpssnt-prog/esp32-lab/releases/download/app-latest/ESP32-Lab.apk). La chiave di firma
`esp32lab-debug.keystore` è nel repo apposta, così ogni APK si installa sopra il precedente.

Notifiche: serve `app/android/app/google-services.json` (progetto Firebase, pacchetto `dev.plpssnt.esp32lab`) e, nel Worker,
il secret `FCM_SA` con il JSON del service account Firebase. Endpoint: `POST /api/push` (registra il telefono), `POST /api/push/prova`.
