// Minimal publisher loop. A session has one account. The caller retains
// the same time-stamped inputs across a transient missing-label retry.
#include "../src/reserve.hpp"
#include <iostream>

using namespace freeze_budget;

int main() {
    Reserve account;
    Forecast base{}, proposal{};
    for (int age = 0; age < ages; ++age) {
        base[3 * age] = 2000000;
        base[3 * age + 1] = 6000000;
        base[3 * age + 2] = 2000000;
        proposal[3 * age] = 2500000;
        proposal[3 * age + 1] = 5500000;
        proposal[3 * age + 2] = 2000000;
    }

    for (int start = 0; start < 3; ++start) {
        auto result = account.advance(start, base, proposal);
        if (result.status == Status::missing_label) {
            std::cout << "Hold publication at start " << start << '\n';
            // The first outcome arrived late. It is now safe to retry start 2.
            result = account.advance(start, base, proposal, Label{0, 1});
        }
        if (!result.decision)
            return 1;

        // Build the four accepted distributions. Each integer coordinate
        // represents ticks of 1 / denominator. No interpolation on errors.
        const auto& d = *result.decision;
        Forecast accepted{};
        for (std::size_t j = 0; j < accepted.size(); ++j)
            accepted[j] = (levels - d.level) * base[j] + d.level * proposal[j];

        std::cout << "Start " << start << "  level " << d.level << "  first down probability "
                  << static_cast<double>(accepted[0]) / static_cast<double>(denominator)
                  << "  reserved " << loss(d.reserved) << "  limit " << loss(d.limit) << '\n';
    }
}
