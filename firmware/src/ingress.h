#ifndef DRUM_INGRESS_H
#define DRUM_INGRESS_H
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
/* An overflow remains latched until the model's worker consumes it. */
static inline void submit_pulse(struct k_msgq *queue,atomic_t *loss) {
    uint8_t pulse=1;
    if(k_msgq_put(queue,&pulse,K_NO_WAIT)!=0) atomic_set(loss,1);
}
static inline int take_loss(atomic_t *loss) {return (int)atomic_set(loss,0);}
#endif
