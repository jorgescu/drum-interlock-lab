#include "controller.h"

enum trigger { START, FULL, WARM, ELAPSED, EMPTY, STILL };
struct edge { enum state from, to; enum trigger trigger; int minimum; };
static const struct edge edges[] = {
    {IDLE,FILLING,START,0}, {FILLING,HEATING,FULL,0}, {HEATING,WASH,WARM,0},
    {WASH,RINSE,ELAPSED,65}, {RINSE,DRAIN,ELAPSED,45}, {DRAIN,SPIN,EMPTY,0},
    {SPIN,STOPPING,ELAPSED,60}, {STOPPING,COMPLETE,STILL,0}
};

void controller_init(struct controller *c,int target_dc) {
    *c=(struct controller){.target_dc=target_dc};
    if(target_dc!=250 && target_dc!=300 && target_dc!=350 && target_dc!=400) {
        c->state=FAULT;
        c->reason=BAD_SAMPLE;
    }
}

static int fault_reason(const struct controller *c,struct sample s,int loss,int start) {
    if(loss) return EVENT_LOSS;
    if(s.level<0 || s.level>100 || s.rpm<0 || s.rpm>5000 ||
       (s.door!=0 && s.door!=1)) return BAD_SAMPLE;
    if(s.temp_ok!=1 || s.temp_dc<0 || s.temp_dc>1100) return TEMP_INVALID;
    if(s.temp_dc>=HOT_LIMIT) return TEMP_HIGH;
    if(!s.door && (c->state!=IDLE || start)) return DOOR_OPEN;
    if(c->state==IDLE && start && (s.level>LEVEL_EMPTY || s.rpm>5)) return BAD_SAMPLE;
    if((c->state==HEATING || c->state==WASH || c->state==RINSE) && s.level<LEVEL_MIN)
        return WATER_LOST;
    if(c->state==SPIN && s.level>LEVEL_EMPTY) return UNEXPECTED_WATER;
    if(c->state==FILLING && c->age>=12 && s.level<LEVEL_FULL) return LEVEL_TIMEOUT;
    if(c->state==HEATING && c->age>=30 && s.temp_dc<c->target_dc) return HEAT_TIMEOUT;
    if(c->state==DRAIN && c->age>=12 && s.level>LEVEL_EMPTY) return DRAIN_TIMEOUT;
    if(c->state==STOPPING && c->age>=12 && s.rpm>5) return STOP_TIMEOUT;
    return c->stall>=3 ? NO_ROTATION : OK;
}

static int matches(const struct edge *e,const struct controller *c,struct sample s,int start) {
    switch(e->trigger) {
    case START:return start;
    case FULL:return s.level>=LEVEL_FULL;
    case WARM:return s.temp_dc>=c->target_dc;
    case ELAPSED:return c->age>=e->minimum;
    case EMPTY:return s.level<=LEVEL_EMPTY && s.rpm<=5;
    case STILL:return s.rpm<=5;
    }
    return 0;
}

void controller_step(struct controller *c,uint32_t tick,struct sample s,int start,int loss) {
    if(c->state==FAULT || c->state==COMPLETE) { c->commands=0; return; }
    int previous=c->commands;
    c->commands=0;
    int clock_ok=tick==c->tick+1u;
    c->tick=tick;
    if(c->age<10000) ++c->age;
    c->stall=((previous&(AGITATE|FAST)) && s.rpm<10) ? c->stall+1 : 0;
    int reason=clock_ok ? fault_reason(c,s,loss,start) : STEP_GAP;
    if(!reason && c->state==DRAIN && c->age>=12 && s.rpm>5) reason=STOP_TIMEOUT;
    if(reason) { c->reason=reason; c->state=FAULT; c->age=0; return; }
    for(unsigned i=0;i<sizeof(edges)/sizeof(edges[0]);i++) {
        const struct edge *e=&edges[i];
        if((int)e->from==c->state && matches(e,c,s,start)) {
            c->state=e->to; c->age=0; break;
        }
    }
    switch(c->state) {
    case FILLING:c->commands=INLET;break;
    case HEATING:if(s.door && s.temp_ok && s.level>=LEVEL_MIN && s.temp_dc<c->target_dc)
                    c->commands=HEATER;
                 break;
    case WASH:case RINSE:c->commands=AGITATE;break;
    case DRAIN:c->commands=PUMP;break;
    case SPIN:c->commands=FAST;break;
    default:break;
    }
}
