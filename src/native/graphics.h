// SPDX-License-Identifier: Apache-2.0
#pragma once

namespace pdx {
// Single graphics worker. Success retains the display until process exit.
// fb_direct is inconclusive. Even an accepted submission cannot prove visibility.
bool attemptSplash();
// Call after attemptSplash() succeeds, once per changed screen. True means
// the driver accepted a refresh. No user interaction can be inferred from it.
bool refreshTouch();
void graphicsEvent(const char* label) noexcept;
}
