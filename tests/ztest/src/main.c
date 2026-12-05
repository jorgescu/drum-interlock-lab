#include <zephyr/ztest.h>
#include "plant.h"
#include "ingress.h"
K_MSGQ_DEFINE(test_events,sizeof(uint8_t),4,1);

ZTEST(drum,test_nominal_targets_and_order) {
    const int expected[]={IDLE,FILLING,HEATING,WASH,RINSE,DRAIN,SPIN,STOPPING,COMPLETE};
    for(int temp=250;temp<=400;temp+=50) {
        struct twin t; twin_init(&t,temp,7); int at=0;
        for(int i=0;i<400 && t.c.state!=COMPLETE;i++) {
            twin_step(&t,NORMAL,0);
            if(t.c.state!=expected[at]) {at++;zassert_true(at<ARRAY_SIZE(expected));}
            zassert_equal(t.c.state,expected[at]);
            if(t.c.commands&HEATER) zassert_true(t.measured.door && t.measured.temp_ok && t.measured.level>=LEVEL_MIN && t.measured.temp_dc<temp);
        }
        zassert_equal(at,8);zassert_equal(t.c.commands,0);
    }
}
ZTEST(drum,test_fault_scenarios_latch) {
    const int trigger[]={IDLE,FILLING,HEATING,HEATING,WASH,HEATING,HEATING,DRAIN,HEATING,HEATING};
    const int reason[]={OK,LEVEL_TIMEOUT,TEMP_HIGH,DOOR_OPEN,NO_ROTATION,TEMP_INVALID,EVENT_LOSS,DRAIN_TIMEOUT,WATER_LOST,HEAT_TIMEOUT};
    for(int f=1;f<=COLD_HEATER;f++) {
        struct twin t;twin_init(&t,300,7);
        for(int i=0;i<400 && t.c.state!=FAULT;i++)twin_step(&t,t.c.state==trigger[f]?f:0,0);
        zassert_equal(t.c.reason,reason[f]);zassert_equal(t.c.state,FAULT);zassert_equal(t.c.commands,0);
        struct sample clean={.door=1,.level=60,.temp_dc=300,.temp_ok=1};
        controller_step(&t.c,t.c.tick+1,clean,1,0);zassert_equal(t.c.state,FAULT);zassert_equal(t.c.commands,0);
    }
}
ZTEST(drum,test_full_kernel_queue) {
    atomic_t loss=ATOMIC_INIT(0);
    k_msgq_purge(&test_events);
    for(int i=0;i<4;i++)submit_pulse(&test_events,&loss);
    zassert_equal(atomic_get(&loss),0);submit_pulse(&test_events,&loss);
    zassert_equal(k_msgq_num_used_get(&test_events),4U);
    struct twin t;twin_init(&t,300,7);
    while(t.c.state!=HEATING)twin_step(&t,NORMAL,0);
    zassert_equal(t.c.commands,HEATER);
    uint8_t pulse;zassert_equal(k_msgq_get(&test_events,&pulse,K_NO_WAIT),0);
    twin_step(&t,NORMAL,take_loss(&loss));zassert_equal(t.c.reason,EVENT_LOSS);
    zassert_equal(t.c.commands,0);zassert_equal(take_loss(&loss),0);
}
ZTEST(drum,test_heater_guard_boundaries) {
    const int levels[]={-1,0,39,40,59,60,101}, temps[]={-1,250,299,300,479,480,500};
    for(int state=IDLE;state<=FAULT;state++) for(int d=0;d<2;d++) for(int valid=0;valid<2;valid++)
    for(size_t l=0;l<ARRAY_SIZE(levels);l++) for(size_t h=0;h<ARRAY_SIZE(temps);h++) {
        struct controller c;controller_init(&c,300);c.state=state;
        struct sample s={.door=d,.temp_ok=valid,.level=levels[l],.temp_dc=temps[h]};
        controller_step(&c,1,s,1,0);
        if(c.commands&HEATER)
            zassert_true(c.state==HEATING && d && valid && s.level>=40 && s.level<=100 && s.temp_dc>=0 && s.temp_dc<300);
        if(c.state==FAULT || c.state==COMPLETE)zassert_equal(c.commands,0);
    }
}
ZTEST(drum,test_spin_guard_and_stop_timeout) {
    struct controller c;controller_init(&c,300);
    struct sample s={.door=1,.temp_ok=1,.temp_dc=280,.level=6,.rpm=30};
    c.state=SPIN;controller_step(&c,1,s,0,0);zassert_equal(c.reason,UNEXPECTED_WATER);zassert_equal(c.commands,0);
    controller_init(&c,300);c.state=STOPPING;c.age=11;s.level=0;
    controller_step(&c,1,s,0,0);zassert_equal(c.reason,STOP_TIMEOUT);zassert_equal(c.commands,0);
}
ZTEST(drum,test_lost_tick_and_tick_wrap) {
    struct controller c;controller_init(&c,300);
    struct sample s={.door=1,.temp_ok=1,.temp_dc=200};
    c.tick=UINT32_MAX; controller_step(&c,0,s,1,0);zassert_equal(c.state,FILLING);
    controller_step(&c,2,s,0,0);zassert_equal(c.reason,STEP_GAP);zassert_equal(c.commands,0);
}
ZTEST_SUITE(drum,NULL,NULL,NULL,NULL,NULL);
