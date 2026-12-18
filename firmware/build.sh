#!/bin/bash
# Compila i firmware ESP32 Lab (serve ESP-IDF v5.5.1 in $IDF_PATH o ~/esp-idf):
#   s3    MicroPython 1.27 + fotocamera (micropython-camera-API v0.6.2) + jpeg + wificsi,
#         per la Freenove ESP32-S3 WROOM CAM (N8R8)  -> public/fw/micropython-cam-csi-freenove-s3.bin
#         (si scrive all'indirizzo 0x0)
#   esp32 MicroPython 1.27 + wificsi, per le ESP32 classiche (ESP32-WROOM-32, DevKit V1)
#                                                   -> public/fw/micropython-csi-esp32.bin
#         (si scrive all'indirizzo 0x1000)
# Uso: firmware/build.sh [cartella di lavoro] [s3|esp32|tutti]
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
W=${1:-$HOME/fw-build}
QUALI=${2:-tutti}
MPY_TAG=v1.27.0
CAM_TAG=v0.6.2
JPEG_SHA=451e9599f6512a7d9ccbd6f8cee1115cab57b527
IDF=${IDF_PATH:-$HOME/esp-idf}
mkdir -p "$W"
cd "$W"

[ -d micropython ] || git clone --depth 1 --branch $MPY_TAG https://github.com/micropython/micropython.git
[ -d cam ] || git clone --depth 1 --branch $CAM_TAG --recurse-submodules --shallow-submodules \
  https://github.com/cnadler86/micropython-camera-API.git cam
if [ ! -d mp_jpeg ]; then
  git clone https://github.com/cnadler86/mp_jpeg.git
  git -C mp_jpeg checkout -q $JPEG_SHA
fi

# il CSI del Wi-Fi e' spento nella configurazione standard di MicroPython
BASE=micropython/ports/esp32/boards/sdkconfig.base
grep -q '^CONFIG_ESP_WIFI_CSI_ENABLED=y' $BASE || printf '\n# ESP32 Lab: wificsi\nCONFIG_ESP_WIFI_CSI_ENABLED=y\n' >> $BASE

source "$IDF/export.sh" > /dev/null
make -C micropython/mpy-cross -j"$(nproc)"
cd micropython/ports/esp32
MPY=$(pwd)

if [ "$QUALI" = tutti ] || [ "$QUALI" = s3 ]; then
  make BOARD=ESP32_GENERIC_S3 submodules
  idf.py -D MICROPY_BOARD=ESP32_GENERIC_S3 -D MICROPY_BOARD_VARIANT=SPIRAM_OCT \
    -D MICROPY_CAMERA_MODEL=FREENOVE_ESP32S3_CAM \
    -D USER_C_MODULES="$REPO/firmware/user_modules.cmake" -D CAM_MODULE_DIR="$W/cam" \
    -D EXTRA_COMPONENT_DIRS="$W/cam" -B build-lab build
  cd build-lab
  python ../makeimg.py sdkconfig bootloader/bootloader.bin partition_table/partition-table.bin \
    micropython.bin firmware.bin micropython.uf2
  grep -q '^CONFIG_ESP_WIFI_CSI_ENABLED=y' sdkconfig || { echo "CSI non attivo nella configurazione"; exit 1; }
  cp firmware.bin "$REPO/public/fw/micropython-cam-csi-freenove-s3.bin"
  ls -l "$REPO/public/fw/micropython-cam-csi-freenove-s3.bin"
  cd "$MPY"
fi

if [ "$QUALI" = tutti ] || [ "$QUALI" = esp32 ]; then
  make BOARD=ESP32_GENERIC submodules
  # meno RAM per Wi-Fi e Bluetooth: senza PSRAM servono tutti e due insieme al Python
  GEN=boards/ESP32_GENERIC/mpconfigboard.cmake
  grep -q sdkconfig.esp32 $GEN || sed -i "s#boards/sdkconfig.ble#boards/sdkconfig.ble\n    $REPO/firmware/sdkconfig.esp32#" $GEN
  idf.py -D MICROPY_BOARD=ESP32_GENERIC \
    -D USER_C_MODULES="$REPO/firmware/user_modules.cmake" -B build-lab-esp32 build
  cd build-lab-esp32
  python ../makeimg.py sdkconfig bootloader/bootloader.bin partition_table/partition-table.bin \
    micropython.bin firmware.bin micropython.uf2
  grep -q '^CONFIG_ESP_WIFI_CSI_ENABLED=y' sdkconfig || { echo "CSI non attivo nella configurazione"; exit 1; }
  grep -q '^CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM=6' sdkconfig || { echo "sdkconfig.esp32 non applicato"; exit 1; }
  cp firmware.bin "$REPO/public/fw/micropython-csi-esp32.bin"
  ls -l "$REPO/public/fw/micropython-csi-esp32.bin"
  cd "$MPY"
fi
