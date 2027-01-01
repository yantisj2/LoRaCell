// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Two W12s, isolated 2.4 GHz AP/STA, ephemeral lab visits. No WAN,
// DNS client, forwarding, remote control or on-air software updates.
#include "site.h"
#include "radio.h"
#include "pair.h"
#include "esp_wifi.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "esp_netif.h"
#include "esp_event.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "vendor/monocypher.h"
#include <stdio.h>
#include <string.h>
#include <stdatomic.h>

enum { SITE_PORT=51293, PERIOD_US=50000, SITE_SECONDS=1200 };
typedef struct { uint32_t session,turn,capture; } observation;
typedef struct {
    uint32_t magic,id,seq,sent;
    observation local,remote;
    uint8_t padding[56];
} packet;
_Static_assert(sizeof(packet)==96,"local diagnostic size");
typedef struct {
    unsigned sent,received,lost,invalid,duplicates,late,worst,minimum,events,remote;
    uint64_t total;
} statistics;
static portMUX_TYPE mux=portMUX_INITIALIZER_UNLOCKED;
static observation recent;
static statistics published;
static atomic_bool running,ready,worker,failed;
static atomic_uint association;
static bool initialized,ap;
static uint32_t id;
static void report(void) {
    char line[196];
    portENTER_CRITICAL(&mux);
    statistics s=published;
    portEXIT_CRITICAL(&mux);
    snprintf(line,sizeof line,"W12 SITE %c %u %u %u %u %u %u %u %u %u %u %u %u %u %u",
        ap?'A':'S',running,ready,s.sent,s.received,s.lost,s.invalid,s.duplicates,s.late,
        s.received?(unsigned)(s.total/s.received):0,s.worst,s.events,s.remote,
        (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT),
        (unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT));
    emit(line);
}
void site_observed(uint32_t session,unsigned n,uint32_t raw) {
    portENTER_CRITICAL(&mux);
    recent=(observation){session,n,raw};
    portEXIT_CRITICAL(&mux);
}
static observation current(void) {
    portENTER_CRITICAL(&mux);
    observation v=recent;
    portEXIT_CRITICAL(&mux);
    return v;
}
static void network(void *ctx,esp_event_base_t base,int32_t event,void *data) {
    (void)ctx;(void)data;
    if (!running) return;
    if ((base==WIFI_EVENT && event==WIFI_EVENT_AP_STACONNECTED) ||
        (base==IP_EVENT && event==IP_EVENT_STA_GOT_IP)) {
        if (!ready) ++association;
        ready=true;
    }
    if (base==WIFI_EVENT && (event==WIFI_EVENT_AP_STADISCONNECTED ||
                             event==WIFI_EVENT_STA_DISCONNECTED)) ready=false;
}
static void diagnostic(void *arg) {
    (void)arg;
    statistics s={0};
    observation last={0},peer={0};
    int fd=socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    struct sockaddr_in local={.sin_family=AF_INET,.sin_port=htons(SITE_PORT),.sin_addr.s_addr=INADDR_ANY};
    struct sockaddr_in dest=local;
    dest.sin_addr.s_addr=inet_addr("192.168.4.1");
    struct timeval wait={.tv_usec=6000};
    if (fd<0 || setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&wait,sizeof wait) ||
        bind(fd,(struct sockaddr*)&local,sizeof local)) goto stop;
    int64_t start=micros_now(),next=start,reconnect=start;
    unsigned seq=0;
    site_cursor cursor={0};
    while (running && micros_now()-start<SITE_SECONDS*INT64_C(1000000)) {
        if (!ready) {
            if (!ap && micros_now()>=reconnect) {
                esp_wifi_connect();
                reconnect=micros_now()+3000000;
            }
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        unsigned link=association;
        observation obs=current();
        if (obs.session && memcmp(&obs,&last,sizeof obs)) { last=obs; s.events++; }
        if (!ap && micros_now()>=next) {
            packet ping={.magic=0x4c435331,.id=id,.seq=++seq,.sent=(uint32_t)micros_now(),.local=obs};
            if (sendto(fd,&ping,sizeof ping,0,(struct sockaddr*)&dest,sizeof dest)==sizeof ping) s.sent++;
            else s.invalid++;
            next=micros_now()+PERIOD_US;
        }
        uint8_t buf[sizeof(packet)+1];
        struct sockaddr_in from;
        socklen_t len=sizeof from;
        int bytes=recvfrom(fd,buf,sizeof buf,0,(struct sockaddr*)&from,&len);
        if (bytes>=0) {
            packet msg;
            if (bytes!=sizeof msg) {s.invalid++;continue;}
            memcpy(&msg,buf,sizeof msg);
            if (msg.id!=id || msg.magic!=(ap?0x4c435331:0x4c435332) ||
                from.sin_port!=local.sin_port || (!ap && (from.sin_addr.s_addr!=dest.sin_addr.s_addr || msg.seq>seq))) {
                s.invalid++;continue;
            }
            if (!ready || link!=association) { s.invalid++;continue; }
            if (!site_advance(&cursor,link,msg.seq,&s.lost)) { s.duplicates++;continue; }
            s.received++;
            observation remote=ap?msg.local:msg.remote;
            if (remote.session && memcmp(&remote,&peer,sizeof peer)) {peer=remote;s.remote++;}
            if (ap) {
                msg.remote=obs;
                msg.magic=0x4c435332;
                if (sendto(fd,&msg,sizeof msg,0,(struct sockaddr*)&from,len)==sizeof msg) s.sent++;
                else s.invalid++;
            } else {
                unsigned dt=(uint32_t)micros_now()-msg.sent;
                if (dt>30000) s.late++;
                if (dt>s.worst) s.worst=dt;
                s.total+=dt;
            }
        }
        portENTER_CRITICAL(&mux);
        published=s;
        portEXIT_CRITICAL(&mux);
    }
stop:
    if (fd>=0) close(fd);
    running=false;
    if (esp_wifi_stop()!=ESP_OK) failed=true;
    ready=false;
    worker=false;
    vTaskDelete(NULL);
}
// The role and event handlers are fixed until reset. A new USB order
// can start the same interface only after the old socket and radio stop.
static bool initialize(void) {
    wifi_init_config_t init=WIFI_INIT_CONFIG_DEFAULT();
    init.nvs_enable=0;
    if (esp_netif_init() || esp_event_loop_create_default()) return false;
    esp_netif_t *iface=ap?esp_netif_create_default_wifi_ap():esp_netif_create_default_wifi_sta();
    if (!iface || esp_wifi_init(&init) || esp_wifi_set_storage(WIFI_STORAGE_RAM) ||
        esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,network,NULL) ||
        esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,network,NULL) ||
        esp_wifi_set_mode(ap?WIFI_MODE_AP:WIFI_MODE_STA)) return false;
    return true;
}
static bool start(const char *line) {
    if (worker || failed || strlen(line)!=44 || strspn(line+4,"0123456789abcdef")!=40) return false;
    bool want_ap=line[2]=='A';
    if (!initialized) {
        ap=want_ap;
        if (!initialize()) { failed=true;return false; }
        initialized=true;
    }
    if (want_ap!=ap) return false;
    ready=false;
    portENTER_CRITICAL(&mux);
    recent=(observation){0};
    published=(statistics){0};
    portEXIT_CRITICAL(&mux);
    wifi_config_t cfg={0};
    memcpy(&id,line+4,4);
    snprintf((char*)(ap?cfg.ap.ssid:cfg.sta.ssid),32,"LC-Test-%.8s",line+4);
    memcpy(ap?cfg.ap.password:cfg.sta.password,line+12,32);
    if (ap) {
        cfg.ap.authmode=WIFI_AUTH_WPA2_PSK;
        cfg.ap.channel=1;
        cfg.ap.max_connection=1;
    } else {
        cfg.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
        cfg.sta.channel=1;
    }
    int rc=esp_wifi_set_config(ap?WIFI_IF_AP:WIFI_IF_STA,&cfg);
    crypto_wipe(&cfg,sizeof cfg);
    if (rc || esp_wifi_start()) return false;
    if (esp_wifi_set_max_tx_power(8) || (!ap && esp_wifi_set_ps(WIFI_PS_NONE))) {
        esp_wifi_stop();return false;
    }
    worker=running=true;
    if (xTaskCreatePinnedToCore(diagnostic,"site",5120,NULL,3,NULL,1)!=pdPASS) {
        esp_wifi_stop();worker=running=false;return false;
    }
    return true;
}
bool site_is_idle(void) { return !worker && !running && !failed; }
bool site_command(const char *line) {
    if (!strcmp(line,"WS?")) report();
    else if (!strcmp(line,"WS0")) {
        running=false;
        for (unsigned i=0;worker && i<500;i++) vTaskDelay(pdMS_TO_TICKS(2));
        emit(worker || failed?"W12 SITE ERROR":"W12 SITE STOP");
    }
    else if (!strncmp(line,"WSA ",4) || !strncmp(line,"WSS ",4)) {
        emit(start(line)?"W12 SITE START":"W12 SITE ERROR");
    } else return false;
    return true;
}
