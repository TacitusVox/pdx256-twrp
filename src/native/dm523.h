// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdint.h>
#include <sys/types.h>
namespace pdx {
// One-shot owner of a new mapping. Valid for st_rdev comparison only when
// mapStart returns 0. The destructor only closes an outstanding controller.
// Release by mapEnd after the last mount and block descriptor are gone.
struct Mapping {
    uint64_t dev=0;
    int control=-1;
    bool created=false;
    char name[64]{}, uuid[64]{};
    Mapping() noexcept = default;
    ~Mapping() noexcept;
    Mapping(const Mapping&)=delete;
    Mapping& operator=(const Mapping&)=delete;
};
// Input extent is in bytes. backing is the verified super device's st_rdev.
// Errors: 4 control, 5 create, 6 load, 7 resume, 8 identity, 9 table.
int mapStart(Mapping& m,unsigned index,dev_t backing,uint64_t offset,uint64_t length) noexcept;
// Required after any start attempt, including failures. Never call with a
// remaining mount. Busy or unidentifiable mappings are left alone.
bool mapEnd(Mapping& m) noexcept;
}
