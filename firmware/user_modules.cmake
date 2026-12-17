# Moduli C aggiunti al firmware ESP32 Lab:
#  - micropython-camera-API (fotocamera + jpeg), clonato accanto in ../cam (vedi build.sh)
#  - wificsi (sensore di movimento e presenza con il Wi-Fi)
include(${CMAKE_CURRENT_LIST_DIR}/wificsi/micropython.cmake)
include(${CAM_MODULE_DIR}/micropython.cmake)
