#ifndef DRUM_PLANT_H
#define DRUM_PLANT_H
#include "controller.h"
enum disturbance { NORMAL, STUCK_LEVEL, OVER_TEMP, OPEN_DOOR, MOTOR_STALL, OPEN_PROBE,
                   OVERFLOW, BLOCKED_DRAIN, WATER_LEAK, COLD_HEATER };
struct twin { struct controller c; struct sample measured; int water, temp_dc, rpm, injected; uint32_t seed; };
void twin_init(struct twin *t,int target_dc,uint32_t seed);
void twin_step(struct twin *t,int disturbance,int lost);
int twin_value(const struct twin *t,int index);
#endif
