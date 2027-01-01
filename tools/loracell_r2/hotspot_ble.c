// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
// ESP-IDF NimBLE binding for a client radio. No advertising or radio startup.
#include "hotspot_ble.h"
#include "host/ble_hs.h"
#include "host/ble_hs_mbuf.h"


static hs_gateway *gateway;
static uint32_t (*seconds)(void);
static uint16_t handle, status_handle, subscribers[HS_MAX];
static uint8_t nsub;

#define HS_UUID(last) BLE_UUID128_INIT(last,0x9e,0x31,0xa6,0xad,0xf0,0xb8,0xa1, \
                                        0xfa,0x45,0x4e,0x67,0xc3,0x9d,0x05,0x9a)
static const ble_uuid128_t service_id=HS_UUID(0x20);
static const ble_uuid128_t frame_id=HS_UUID(0x21);
static const ble_uuid128_t state_id=HS_UUID(0x22);

static int subscribed(uint16_t conn) {
    for (unsigned i=0;i<nsub;i++) if (subscribers[i]==conn) return (int)i;
    return -1;
}
static int secure(uint16_t conn) {
    struct ble_gap_conn_desc d;
    return !ble_gap_conn_find(conn,&d) && d.sec_state.encrypted &&
           d.sec_state.authenticated && d.sec_state.key_size==16;
}
static void forget(uint16_t conn) {
    int i=subscribed(conn);
    if (i>=0) subscribers[i]=subscribers[--nsub];
    hs_close(gateway,conn);
}
void hs_ble_event(const struct ble_gap_event *event) {
    if (!gateway) return;
    if (event->type==BLE_GAP_EVENT_DISCONNECT) {
        forget(event->disconnect.conn.conn_handle);
    } else if (event->type==BLE_GAP_EVENT_ENC_CHANGE) {
        uint16_t conn=event->enc_change.conn_handle;
        if (event->enc_change.status || !secure(conn)) forget(conn);
    } else if (event->type==BLE_GAP_EVENT_SUBSCRIBE && event->subscribe.attr_handle==handle) {
        uint16_t conn=event->subscribe.conn_handle;
        if (!event->subscribe.cur_indicate) forget(conn);
        else if (subscribed(conn)<0 && nsub<HS_MAX && secure(conn)) subscribers[nsub++]=conn;
    }
}
void hs_ble_reset(void) {
    nsub=0;
    if (gateway) hs_stop(gateway);
}
static int access_frame(uint16_t conn,uint16_t attr,struct ble_gatt_access_ctxt *ctx,void *arg) {
    (void)arg;
    if (!gateway || (attr!=handle && attr!=status_handle))
        return BLE_ATT_ERR_WRITE_NOT_PERMITTED;
    if (!secure(conn)) {
        forget(conn);
        return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    }
    if (attr==status_handle && ctx->op==BLE_GATT_ACCESS_OP_READ_CHR) {
        uint8_t status=(uint8_t)hs_status(gateway,seconds(),conn);
        return os_mbuf_append(ctx->om,&status,1) ? BLE_ATT_ERR_INSUFFICIENT_RES : 0;
    }
    if (attr!=handle || ctx->op!=BLE_GATT_ACCESS_OP_WRITE_CHR) return BLE_ATT_ERR_WRITE_NOT_PERMITTED;
    if (subscribed(conn)<0) return BLE_ATT_ERR_INSUFFICIENT_AUTHOR;
    uint8_t frame[1+HS_PAYLOAD];
    uint16_t n=0;
    if (ble_att_mtu(conn)<sizeof(frame)+3 ||
        ble_hs_mbuf_to_flat(ctx->om,frame,sizeof(frame),&n) || !n ||
        frame[0]<HS_JOIN || frame[0]>HS_RECEIPT || n!=(frame[0]==HS_SAMPLE ? 25 : 49))
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    uint32_t now=seconds();
    if (!hs_tick(gateway,now)) return BLE_ATT_ERR_INSUFFICIENT_AUTHOR;
    return hs_write(gateway,now,conn,1,frame,n) ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
}
static const struct ble_gatt_chr_def characteristics[]={
    {.uuid=&frame_id.u,.access_cb=access_frame,.val_handle=&handle,.min_key_size=16,
     .flags=BLE_GATT_CHR_F_WRITE|BLE_GATT_CHR_F_WRITE_ENC|BLE_GATT_CHR_F_WRITE_AUTHEN|
            BLE_GATT_CHR_F_INDICATE},
    {.uuid=&state_id.u,.access_cb=access_frame,.val_handle=&status_handle,.min_key_size=16,
     .flags=BLE_GATT_CHR_F_READ|BLE_GATT_CHR_F_READ_ENC|BLE_GATT_CHR_F_READ_AUTHEN},
    {0}
};
static const struct ble_gatt_svc_def services[]={
    {.type=BLE_GATT_SVC_TYPE_PRIMARY,.uuid=&service_id.u,.characteristics=characteristics},
    {0}
};
int hs_ble_register(hs_gateway *g,uint32_t (*clock)(void)) {
    if (!g || !clock || gateway) return BLE_HS_EINVAL;
    int rc=ble_gatts_count_cfg(services);
    if (!rc) rc=ble_gatts_add_svcs(services);
    if (!rc) { gateway=g; seconds=clock; }
    return rc;
}
int hs_ble_send(uint32_t epoch,unsigned id,unsigned session,uint32_t address,
                const uint8_t *wire,unsigned length) {
    if (!gateway || !wire || length!=1+HS_PAYLOAD ||
        (wire[0]!=HS_DATA && wire[0]!=HS_RECEIPT && wire[0]!=HS_JOIN)) return BLE_HS_EINVAL;
    int conn=hs_route(gateway,seconds(),epoch,id,session,address);
    if (conn<0 || subscribed(conn)<0) return BLE_HS_ENOTCONN;
    if (!secure(conn) || ble_att_mtu(conn)<length+3) {
        forget(conn);
        return BLE_HS_ENOTCONN;
    }
    struct os_mbuf *om=ble_hs_mbuf_from_flat(wire,length);
    if (!om) return BLE_HS_ENOMEM;
    return ble_gatts_indicate_custom(conn,handle,om);
}
