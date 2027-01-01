// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
// SX1262 chip settings, never antenna power. The W12 listener uses the
// original lab framing. A field image accepts exactly one fixed setting.
#ifndef LC_PAIR_DBM
#define LC_PAIR_DBM (-9)
#endif
#if LC_PAIR_DBM == -9
#define LC_RF_NAME "lab"
#define LC_RF_STEP 0
#elif LC_PAIR_DBM == 5
#define LC_RF_NAME "field-5"
#define LC_RF_STEP 0
#elif LC_PAIR_DBM == 10
#define LC_RF_NAME "field-10"
#define LC_RF_STEP 1
#elif LC_PAIR_DBM == 18
#define LC_RF_NAME "field-18"
#define LC_RF_STEP 2
#elif LC_PAIR_DBM == 22
#define LC_RF_NAME "full-22"
#define LC_RF_STEP 3
#else
#error Unsupported SX1262 pair profile
#endif
#define LC_FIELD_BUILD (LC_PAIR_DBM > 0)
#define LC_TX_DBM(step) (LC_FIELD_BUILD ? LC_PAIR_DBM : -9 + 3*(int)(step))
#define LC_PACKET_VERSION (LC_FIELD_BUILD ? 11 : 10)
#define LC_PREPARE (LC_FIELD_BUILD ? "QF1 " : "QL1 ")
#define LC_SAVE (LC_FIELD_BUILD ? "QF2 " : "QL2 ")
#define LC_ACTIVATE (LC_FIELD_BUILD ? "QFA " : "QKA ")
#ifdef ESP_PLATFORM
#define LC_RF_MARKER "LC2G:PAIR:htv4:" LC_RF_NAME
#else
#define LC_RF_MARKER "LC2G:PAIR:t096:" LC_RF_NAME
#endif
