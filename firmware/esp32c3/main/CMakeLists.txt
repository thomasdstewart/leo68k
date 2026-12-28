idf_component_register(SRCS "gateway.c" "station.c" INCLUDE_DIRS "."
    PRIV_REQUIRES esp_driver_uart esp_event esp_netif esp_wifi lwip nvs_flash)
