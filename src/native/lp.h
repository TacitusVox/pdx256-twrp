// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdint.h>
#include <stddef.h>

namespace pdx {
// Pinned .265 capacity estimates and mandatory size checks share one table.
inline constexpr uint64_t referenceSize[7] = {
    1007894528, 937889792, 4135026688ULL, 1650360320, 93687808, 12374016, 2371584
};

// Order: system, system_ext, product, vendor, vendor_dlkm, system_dlkm, odm.
// Each A partition must have one contiguous extent, each B partition none.
// Offsets and lengths are in bytes. A nonzero result leaves both arrays zero.
struct Layout {
    uint64_t offset[7];
    uint64_t bytes[7];
};

void digest256(const unsigned char* data, size_t size, unsigned char out[32]) noexcept;

// Exact Sony XQ-FS72 .265 reference only. No file or device operations.
// 0 verified, 1 input, 2 reference mismatch, 3 geometry, 4 header/tables or
// mirrors, 5 descriptors/device/groups, 6 partitions/sizes, 7 extents.
int parseLayout(const unsigned char* data, size_t size, Layout& out) noexcept;
}
