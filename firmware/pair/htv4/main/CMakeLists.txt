idf_component_register(SRCS "main.c" "../../pair.c" "../../plan.c" "../../vendor/monocypher.c" "../../../htv4/main/status.c"
    INCLUDE_DIRS "../../" "../../../htv4/main" "../../../../tools/loracell_r2"
    PRIV_REQUIRES esp_driver_mcpwm esp_timer esp_psram esp_driver_i2c esp_driver_gpio esp_driver_uart esp_driver_spi esp_driver_usb_serial_jtag)
