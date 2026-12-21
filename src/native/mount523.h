// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <sys/types.h>
#include "inventory.h"
#include "lp.h"
namespace pdx {
// The graphics worker alone may enter this once after the raw checks.
bool mountWindow() noexcept;
using CurrentMap=bool(*)(void*);
void mountSequence(Readout& out,dev_t backing,const Layout& map,CurrentMap current,void* context) noexcept;
}
