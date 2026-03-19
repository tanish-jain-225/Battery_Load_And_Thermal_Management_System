#ifndef PACKET_FORMAT_H
#define PACKET_FORMAT_H

#include <stdint.h>

typedef struct {
    char sensor_id[24];
    uint32_t sequence_id;
    char timestamp_utc[40];
    float temperature_c;
    float voltage_v;
    float current_a;
    float humidity_pct;
    float soc_pct;
    float ambient_temp_c;
    char battery_location[24];
} stm_packet_t;

#endif
