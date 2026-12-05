// SPDX-License-Identifier: GPL-2.0-only
#include "age-guard.h"
#include <cassert>
#include <initializer_list>
using slotledger::AgeMultiplier;
static_assert(AgeMultiplier(6, 12, 16, false, 0) == 5);
static_assert(AgeMultiplier(30, 12, 16, true, 13) == 17);
static_assert(AgeMultiplier(30, 12, 16, true, 3) == 1);
static_assert(AgeMultiplier(12, 12, 16, true, 8) == 9);
static_assert(AgeMultiplier(12, 12, 0, true, 38) == 1);
int main()
{
    for (unsigned mcs = 0; mcs < 28; ++mcs)
    {
        double prev = 0;
        for (int hol = 0; hol < 30; ++hol)
        {
            const double guarded = AgeMultiplier(hol, 12, 16, true, mcs);
            const double plain = AgeMultiplier(hol, 12, 16, false, mcs);
            assert(1 <= guarded && guarded <= plain && plain <= 17);
            assert(guarded >= prev);
            prev = guarded;
        }
    }
}
