# Moduli C aggiunti al firmware ESP32 Lab:
#  - wificsi (sensore di movimento e presenza con il Wi-Fi), sempre
#  - micropython-camera-API (fotocamera + jpeg), solo se CAM_MODULE_DIR e' definito (ESP32-S3)
include(${CMAKE_CURRENT_LIST_DIR}/wificsi/micropython.cmake)
if(DEFINED CAM_MODULE_DIR AND NOT "${CAM_MODULE_DIR}" STREQUAL "")
  include(${CAM_MODULE_DIR}/micropython.cmake)
endif()
