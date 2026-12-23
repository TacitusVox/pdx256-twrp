// SPDX-License-Identifier: Apache-2.0
// Runs the recovery's read-only slot service against stand-ins for Android's
// interface headers, the property store and the kernel log, and checks every
// answer. Built and run by test_recovery_stage1.py. Nothing here goes on a
// phone. The stand-ins carry only what the service uses.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <functional>
#include <string>
#include <sys/types.h>
#include <unistd.h>

#define PROP_VALUE_MAX 92

namespace fake {
std::string suffix;          // what the bootloader said
std::string log;             // what reached the kernel log
bool logOpens = true;
unsigned opened = 0, closed = 0;

int open(const char* path, int) {
    if (strcmp(path, "/dev/kmsg") != 0 || !logOpens) return -1;
    opened++;
    return 77;
}
ssize_t write(int fd, const void* data, size_t bytes) {
    if (fd == 77) log.append(static_cast<const char*>(data), bytes);
    return static_cast<ssize_t>(bytes);
}
int close(int) { closed++; return 0; }
}  // namespace fake

int __system_property_get(const char* name, char* value) {
    value[0] = 0;
    if (strcmp(name, "ro.boot.slot_suffix") != 0) return 0;
    strncpy(value, fake::suffix.c_str(), PROP_VALUE_MAX - 1);
    value[PROP_VALUE_MAX - 1] = 0;
    return static_cast<int>(strlen(value));
}

namespace android {
namespace hardware {
template <typename T> class Return {
  public:
    Return(T value) : mValue(value) {}
    operator T() const { return mValue; }
  private:
    T mValue;
};
template <> class Return<void> {};
inline Return<void> Void() { return Return<void>(); }
struct hidl_string {
    std::string text;
    hidl_string() {}
    hidl_string& operator=(const char* from) { text = from; return *this; }
};
namespace boot {
namespace V1_0 {
struct CommandResult { bool success; hidl_string errMsg; };
enum class BoolResult : int32_t { FALSE = 0, TRUE = 1, INVALID_SLOT = -1 };
struct IBootControl {
    using markBootSuccessful_cb = std::function<void(const CommandResult&)>;
    using setActiveBootSlot_cb = std::function<void(const CommandResult&)>;
    using setSlotAsUnbootable_cb = std::function<void(const CommandResult&)>;
    using getSuffix_cb = std::function<void(const hidl_string&)>;
    virtual ~IBootControl() {}
    virtual Return<uint32_t> getNumberSlots() = 0;
    virtual Return<uint32_t> getCurrentSlot() = 0;
    virtual Return<void> markBootSuccessful(markBootSuccessful_cb) = 0;
    virtual Return<void> setActiveBootSlot(uint32_t, setActiveBootSlot_cb) = 0;
    virtual Return<void> setSlotAsUnbootable(uint32_t, setSlotAsUnbootable_cb) = 0;
    virtual Return<BoolResult> isSlotBootable(uint32_t) = 0;
    virtual Return<BoolResult> isSlotMarkedSuccessful(uint32_t) = 0;
    virtual Return<void> getSuffix(uint32_t, getSuffix_cb) = 0;
};
}  // namespace V1_0
}  // namespace boot
}  // namespace hardware
}  // namespace android

#define open fake::open
#define write fake::write
#define close fake::close
#include "BootControl.cpp"
#undef open
#undef write
#undef close

using android::hardware::hidl_string;
using android::hardware::boot::V1_0::BoolResult;
using android::hardware::boot::V1_0::CommandResult;
using android::hardware::boot::V1_0::IBootControl;
using android::hardware::boot::V1_0::implementation::HIDL_FETCH_IBootControl;

static int failures = 0;
static void expect(bool ok, const char* what) {
    if (!ok) { failures++; printf("FAILED: %s\n", what); }
}

static IBootControl* start(const char* suffix) {
    fake::suffix = suffix;
    fake::log.clear();
    return HIDL_FETCH_IBootControl("default");
}

static void refusal(const CommandResult& result, bool* seen) {
    *seen = !result.success && !result.errMsg.text.empty();
}

static void running(const char* suffix, uint32_t slot, bool logged = true) {
    IBootControl* service = start(suffix);
    expect(service != nullptr, "a named slot gives a service");
    if (!service) return;
    expect(!logged || fake::log.find(std::string("running slot ") + suffix) != std::string::npos,
           "the start is logged with the slot");
    expect(uint32_t(service->getNumberSlots()) == 2, "two slots");
    expect(uint32_t(service->getCurrentSlot()) == slot, "the running slot is the bootloader's");
    std::string names;
    for (uint32_t i = 0; i < 4; i++) {
        service->getSuffix(i, [&](const hidl_string& s) { names += "[" + s.text + "]"; });
    }
    expect(names == "[_a][_b][][]", "suffixes, and none for a slot that does not exist");
    for (uint32_t i = 0; i < 2; i++) {
        expect(BoolResult(service->isSlotBootable(i)) == BoolResult::TRUE, "slots are reported bootable");
        expect(BoolResult(service->isSlotMarkedSuccessful(i)) ==
               (i == slot ? BoolResult::TRUE : BoolResult::FALSE), "only the running slot is marked");
    }
    expect(BoolResult(service->isSlotBootable(2)) == BoolResult::INVALID_SLOT, "no third slot");
    expect(BoolResult(service->isSlotMarkedSuccessful(7)) == BoolResult::INVALID_SLOT, "no eighth slot");
    bool seen = false;
    fake::log.clear();
    service->setActiveBootSlot(1 - slot, [&](const CommandResult& r) { refusal(r, &seen); });
    expect(seen, "a slot switch is refused with a reason");
    seen = false;
    service->setActiveBootSlot(slot, [&](const CommandResult& r) { refusal(r, &seen); });
    expect(seen, "a switch to the running slot is refused as well");
    seen = false;
    service->setSlotAsUnbootable(1 - slot, [&](const CommandResult& r) { refusal(r, &seen); });
    expect(seen, "disabling a slot is refused");
    seen = false;
    service->markBootSuccessful([&](const CommandResult& r) { refusal(r, &seen); });
    expect(seen, "marking is refused");
    size_t lines = 0;
    for (char c : fake::log) lines += c == '\n';
    expect(!logged || (lines == 4 && fake::log.find("refused to ") != std::string::npos),
           "each refusal is logged");
    expect(logged || fake::log.empty(), "no log, no lines");
    expect(uint32_t(service->getCurrentSlot()) == slot, "nothing changed the running slot");
    delete service;
}

int main() {
    running("_a", 0);
    running("_b", 1);
    for (const char* odd : {"", "_c", "b", "_bb", "_A"}) {
        IBootControl* service = start(odd);
        expect(service == nullptr, "no service when the bootloader named no slot");
        expect(fake::log.find("no slot") != std::string::npos, "and that is logged");
        delete service;
    }
    fake::logOpens = false;
    running("_b", 1, false);         // the log is optional; the answers stay the same
    fake::logOpens = true;
    expect(fake::opened == fake::closed, "every log handle is closed");
    if (failures) { printf("%d check(s) failed\n", failures); return 1; }
    printf("HARNESS PASSED\n");
    return 0;
}
