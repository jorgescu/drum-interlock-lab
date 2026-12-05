#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include "plant.h"
#include "ingress.h"

K_MSGQ_DEFINE(steps,sizeof(uint8_t),4,1);
static struct twin lab;
static atomic_t event_loss;
static void handle_tick(struct k_timer *timer);
K_TIMER_DEFINE(clock_timer,handle_tick,NULL);

static void process(struct k_work *item) {
    ARG_UNUSED(item);
    uint8_t pulse;
    while(k_msgq_get(&steps,&pulse,K_NO_WAIT)==0) {
        twin_step(&lab,NORMAL,take_loss(&event_loss));
        printk("MP07");
        for(int i=0;i<12;i++) printk(",%d",twin_value(&lab,i));
        printk("\n");
        if(lab.c.state==COMPLETE || lab.c.state==FAULT) {
            k_timer_stop(&clock_timer);
            size_t unused=0;
            if(k_thread_stack_space_get(k_current_get(),&unused)==0)
                printk("STACK_UNUSED,%u\n",(unsigned)unused);
            printk("MP07_END\n");
            return;
        }
    }
}
K_WORK_DEFINE(drain_events,process);
static void handle_tick(struct k_timer *timer) {
    ARG_UNUSED(timer);
    submit_pulse(&steps,&event_loss);
    k_work_submit(&drain_events);
}
int main(void) {
    twin_init(&lab,300,7);
    k_timer_start(&clock_timer,K_SECONDS(1),K_SECONDS(1));
    return 0;
}
