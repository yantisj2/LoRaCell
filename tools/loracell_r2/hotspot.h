// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
// Single-owner BLE concentrator. The network authenticates each endpoint.
// Calls from the trusted controller must be serialized with GATT events.
#pragma once
#include "virtual.h"

enum { HS_MAX=8, HS_JOIN=1, HS_DATA=2, HS_SAMPLE=3, HS_RECEIPT=4,
       HS_ENVELOPE=24, HS_HEADER=5, HS_PAYLOAD=48, HS_MAX_FRAME=216,
       HS_PENDING_SECONDS=60, HS_MAX_AGE=180 };

enum { HS_CLOSED=0, HS_AVAILABLE, HS_JOINING, HS_READY, HS_BUSY };
typedef struct {
    uint32_t until, expires, address;
    uint16_t conn;
    uint8_t kind, sent;
    uint8_t sealed[HS_PAYLOAD];
} hs_guest;

typedef struct {
    vc_pool vc;
    vc_seat seats[HS_MAX];
    uint32_t lanes[2];
    hs_guest guest[HS_MAX];
    uint32_t epoch, until, now, next_check, ready, live;
    uint8_t site, cap, join_first;
} hs_gateway;

// No permits by default. Time is monotonic seconds in this gateway boot.
// Only supply a newly verified network permit with a fresh local generation.
// Revoke on shutdown, network change, gateway deauthorization or loss of trust.
unsigned hs_bytes(void);
void hs_init(hs_gateway *g);
void hs_stop(hs_gateway *g);
int hs_permit(hs_gateway *g,uint32_t now,uint32_t epoch,unsigned site,unsigned cap,uint32_t until);
int hs_tick(hs_gateway *g,uint32_t now);
unsigned hs_status(hs_gateway *g,uint32_t now,uint16_t conn);
void hs_close(hs_gateway *g,uint16_t conn);

// One authenticated BLE connection per guest. No identities in writable
// headers. Each write is [kind, opaque record]. Zero = reject/backpressure.
unsigned hs_write(hs_gateway *g,uint32_t now,uint16_t conn,int secure,
                  const uint8_t *wire,unsigned len);
// Return occupied bytes EXCLUDING the reserved QK envelope. Only call inside
// a granted uplink, at most once per opportunity. No automatic radio access.
unsigned hs_pack(hs_gateway *g,uint32_t now,uint8_t *out,unsigned bytes,unsigned limit);
// Controller input after network verification. Bind the response to the
// permit, connection generation and original send. address/until for join only.
int hs_finish(hs_gateway *g,uint32_t now,uint32_t epoch,unsigned id,uint32_t token,
              uint32_t address,uint32_t until);
// Select one active downlink connection after network verification, or -1.
int hs_route(hs_gateway *g,uint32_t now,uint32_t epoch,unsigned id,
             unsigned session,uint32_t address);

// Tower side, one table per authenticated hotspot permit. A zeroed table
// denies service. No slot here is a substitute for a home directory entry.
typedef struct { uint32_t address, until, token; } hs_binding;
typedef struct {
    hs_binding bound[HS_MAX];
    uint32_t epoch, until;
    uint8_t site, cap;
} hs_gate;
enum { HS_DENY=0, HS_NEW=1, HS_REPEAT=2 };
unsigned hs_gate_bytes(void);
int hs_gate_policy(hs_gate *t,uint32_t epoch,unsigned site,unsigned cap,uint32_t until);
void hs_gate_drop(hs_gate *t,uint32_t epoch,unsigned id,unsigned session);
// Trusted inputs: verified guest address, authorized expiry and the
// external envelope's permit and cell. First check with commit=0. Commit
// in the same owner only when the application/queue takes custody.
int hs_gate_check(hs_gate *t,uint32_t now,uint32_t epoch,unsigned site,unsigned id,
                  uint32_t token,unsigned kind,uint32_t address,uint32_t until,int commit);

// Validate an entire gateway uplink before making any custody decisions.
// Input excludes the externally authenticated envelope. Body offsets index
// that same read-only buffer. Returns -1 for malformed, zero for ACK-only.
typedef struct { uint32_t token; uint8_t id, kind, offset, length; } hs_item;
int hs_unpack(const uint8_t *payload,unsigned bytes,hs_item items[HS_MAX]);
