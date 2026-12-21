// SPDX-License-Identifier: Apache-2.0
#pragma once
namespace pdx {

// Single-threaded recovery-local reader. No event history or coordinates leave
// this object other than the newly reported point delivered to the UI.
class Touch {
public:
    Touch() noexcept = default;
    ~Touch() noexcept;
    Touch(const Touch&) = delete;
    Touch& operator=(const Touch&) = delete;

    bool connect() noexcept;
    bool connected() const noexcept { return fd_ >= 0; }
    // Return 1 on a fresh one-finger contact, 0 if none, -1 if disconnected.
    // Only 1 sets the outputs, in portrait units from 0 to 10000 inclusive.
    int pollTap(int& x, int& y) noexcept;
private:
    static constexpr int kSlots = 10;
    struct Slot { int id=-1, x=0, y=0; };
    int fd_=-1;
    int current_=0;
    Slot slots_[kSlots]{};
    bool blocked_=true;
    bool dropped_=false;

    int disconnect() noexcept;
    bool snapshot() noexcept;
    bool report(int& x, int& y) noexcept;
};
} // namespace pdx
