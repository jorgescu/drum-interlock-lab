#include "plant.h"
// One instance per CLI run or WebAssembly module. Zephyr and ztest use explicit instances.
static struct twin model;
void reset_model(int target_dc,unsigned seed) {twin_init(&model,target_dc,seed);}
void step_model(int disturbance) {twin_step(&model,disturbance,0);}
int read_model(int field) {return twin_value(&model,field);}
