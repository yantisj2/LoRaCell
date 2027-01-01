// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
struct r2_identity;
int recovery_boot(const struct r2_identity *id);
int recovery_feed(void);
_Noreturn void recovery_stop(void);
_Noreturn void recovery_restart(void);
