#include "plant.h"
static int clamp(int x,int lo,int hi) {return x<lo?lo:(x>hi?hi:x);}
void twin_init(struct twin *t,int target_dc,uint32_t seed) {
    *t=(struct twin){.temp_dc=195+(int)(seed%11),.seed=seed};
    controller_init(&t->c,target_dc);
    t->measured=(struct sample){.temp_dc=t->temp_dc,.door=1,.temp_ok=1};
}
void twin_step(struct twin *t,int injection,int lost) {
    if(t->c.state==FAULT || t->c.state==COMPLETE) return;
    if(injection) t->injected=injection;
    int fault=t->injected, u=t->c.commands;
    int fill=(u&INLET)?(18+(int)(t->seed%5)):0;
    int drain=(u&PUMP) && fault!=BLOCKED_DRAIN ? 22 : 0;
    t->water=clamp(t->water+fill-drain,0,100);
    if(fault==WATER_LEAK) t->water=0;
    if((u&HEATER) && fault!=COLD_HEATER) t->temp_dc+=14+(int)(t->seed%4);
    int target=(u&FAST)?240:((u&AGITATE)?(t->c.state==RINSE?75:105):0);
    t->rpm+=clamp(target-t->rpm,-75,45);
    if(fault==MOTOR_STALL)t->rpm=0;
    t->measured=(struct sample){.level=fault==STUCK_LEVEL?0:t->water,
        .temp_dc=fault==OVER_TEMP?500:t->temp_dc,.rpm=t->rpm,
        .door=fault!=OPEN_DOOR,.temp_ok=fault!=OPEN_PROBE};
    controller_step(&t->c,t->c.tick+1u,t->measured,t->c.state==IDLE,lost || fault==OVERFLOW);
}
// Stable integer ABI for the Python and WebAssembly front ends.
int twin_value(const struct twin *t,int i) {
    switch(i) {
    case 0:return (int)t->c.tick; case 1:return t->c.state;case 2:return t->c.reason;
    case 3:return t->c.commands;case 4:return t->measured.level;case 5:return t->measured.temp_dc;
    case 6:return t->measured.rpm;case 7:return t->measured.door;case 8:return t->measured.temp_ok;
    case 9:return t->water;case 10:return t->c.age;case 11:return t->injected;default:return -1;
    }
}
