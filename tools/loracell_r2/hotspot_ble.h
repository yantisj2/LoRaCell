// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include "hotspot.h"
struct ble_gap_event;
// Single instance, NimBLE host task only. Register between host init and sync.
// Forward every GAP event, including disconnects, to hs_ble_event.
// Call hs_ble_reset on stack reset. Clock returns monotonic whole seconds.
int hs_ble_register(hs_gateway *gateway,uint32_t (*seconds)(void));
void hs_ble_event(const struct ble_gap_event *event);
void hs_ble_reset(void);
// Send one targeted, already protected grant, message or recipient receipt.
// Zero means submitted to ATT. Application delivery requires separate proof.
int hs_ble_send(uint32_t epoch,unsigned id,unsigned session,uint32_t address,
                const uint8_t *wire,unsigned length);
