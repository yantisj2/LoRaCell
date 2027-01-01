// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <math.h>

// Fit UTC minus nominal elapsed time as a function of age in seconds.
// Difference the 64-bit timestamps before conversion. Only the intercept
// of the delivered model is smoothed. History retains individual anchors.
struct esp_sk_fit {double age,error,aa,ae;};
static inline void esp_sk_add(struct esp_sk_fit *s,uint64_t ticks,uint64_t elapsed_ns){
 const uint64_t nominal=ticks*125/2;
 const double age=(double)ticks/16000000.0;
 const double error=(double)((int64_t)elapsed_ns-(int64_t)nominal);
 s->age+=age;s->error+=error;s->aa+=age*age;s->ae+=age*error;
}
static inline int32_t esp_sk_estimate(const struct esp_sk_fit *s,unsigned count,int32_t *rate){
 const double den=count*s->aa-s->age*s->age;
 if(count<3||den<=0)return 0;
 const double slope=(count*s->ae-s->age*s->error)/den;
 if(fabs(slope)>50000)return 0;
 *rate=(int32_t)lround(slope);
 const double step=(slope*s->age-s->error)/count;
 return fabs(step)<=3000?(int32_t)lround(step):0;
}
