// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <algorithm>

namespace slotledger
{
// A smooth ramp on the wideband downlink MCS index (a coarse cost proxy),
// not a linear spectral-efficiency model. Keep the underlying PF term intact.
constexpr double
AgeMultiplier(double holMs, double ageMs, double gain, bool guarded, unsigned mcs, unsigned minMcs = 3)
{
    const double age = std::clamp(holMs / ageMs, 0.0, 1.0);
    const double credit = guarded ? std::clamp((static_cast<double>(mcs) - minMcs) / (13.0 - minMcs), 0.0, 1.0)
                                  : 1.0;
    return 1.0 + gain * age * age * credit;
}
}
