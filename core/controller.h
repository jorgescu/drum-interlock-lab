#ifndef DRUM_CONTROLLER_H
#define DRUM_CONTROLLER_H
#include <stdint.h>
enum state { IDLE, FILLING, HEATING, WASH, RINSE, DRAIN, SPIN, STOPPING, COMPLETE, FAULT };
enum reason { OK, DOOR_OPEN, LEVEL_TIMEOUT, TEMP_HIGH, NO_ROTATION, TEMP_INVALID,
              EVENT_LOSS, WATER_LOST, DRAIN_TIMEOUT, HEAT_TIMEOUT, UNEXPECTED_WATER,
              BAD_SAMPLE, STOP_TIMEOUT, STEP_GAP };
enum command { INLET=1, HEATER=2, AGITATE=4, PUMP=8, FAST=16 };
enum { LEVEL_FULL=60, LEVEL_MIN=40, LEVEL_EMPTY=5, HOT_LIMIT=480 };
struct sample { int level, temp_dc, rpm, door, temp_ok; };
struct controller { int state, reason, age, commands, stall, target_dc; uint32_t tick; };
void controller_init(struct controller *c, int target_dc);
void controller_step(struct controller *c, uint32_t tick, struct sample s, int start, int loss);
#endif
