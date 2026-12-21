#include "late.hpp"
#include "ticket.hpp"
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <utility>
#include <vector>

namespace {
using namespace freeze_budget;
constexpr Amount unit = scale / 1000000;
constexpr Amount cap = 891 * unit;
static_assert(noexcept(std::declval<LateTicket&>().advance(0, Input{}, Input{})));

void check(bool ok, const char* why) {
    if (!ok) {
        std::cerr << "LateTicket test failure: " << why << '\n';
        std::exit(1);
    }
}

std::optional<Label> report(int i, int delay, int value) {
    if (i < 2 + delay)
        return std::nullopt;
    return Label{i - 2 - delay, value};
}

Decision take(Result reply) {
    check(reply.status == Status::ok && reply.decision && reply.decision->limit == cap,
          "valid advance failed");
    return *reply.decision;
}

void compare(Decision a, Decision b) {
    check(a.level == b.level && a.settled == b.settled && a.reserved == b.reserved,
          "different decisions");
}

// Rotate forecast directions by both age and start to expose off-by-one
// errors in the label window. Keep some later starts flat for enumeration.
Forecast forecast(int i, bool moving) {
    Forecast f{};
    for (int h = 0; h < ages; ++h) {
        const int c = (i + 2 * h) % classes;
        const int ticks = 500 + (moving ? 90000 + (3 * i + h) % 9 * 6000 : 0);
        f[h * classes + c] = grid - ticks;
        f[h * classes + (c + 1) % classes] = ticks;
    }
    return f;
}

int outcome(int slot, bool erased) {
    return erased || slot % 7 == 0 ? -1 : slot / 3 % classes;
}

// Direct squared distances for every allowed class at each age, independent
// of the production polynomial. Only slots through "through" have reports.
Amount cost(int start, int k, int through, bool erased) {
    const auto a = forecast(start, false), b = forecast(start, true);
    Amount total = 0;
    for (int h = 0; h < ages; ++h) {
        const int y = start + h <= through ? outcome(start + h, erased) : -1;
        Amount best = -scale;
        for (int label = 0; label < classes; ++label) {
            if (y >= 0 && y != label)
                continue;
            Amount debit = 0;
            for (int c = 0; c < classes; ++c) {
                const int at = h * classes + c;
                const Amount p = levels * a[at] - (label == c ? denominator : 0);
                const Amount q = p + k * (b[at] - a[at]);
                debit += q * q - p * p;
            }
            best = std::max(best, debit);
        }
        total += best;
    }
    return total;
}

struct Debit {
    int start;
    Amount excess;
};

Amount subsets(const std::vector<Debit>& rows, int last, int remaining) {
    Amount best = 0;
    if (remaining > 0) {
        for (const auto& row : rows) {
            if (row.start >= last + 5)
                best = std::max(best, row.excess + subsets(rows, row.start, remaining - 1));
        }
    }
    return best;
}

void enumerate(int reserve, int delay, bool erased) {
    LateTicket account(reserve, delay);
    std::vector<std::pair<int, int>> active;
    const Amount floor = reserve * unit;
    for (int i = 0; i < 56; ++i) {
        const int through = i - 2 - delay;
        const bool moving = i < 10 || i % 5 == 0;
        const auto a = forecast(i, false), b = forecast(i, moving);
        const auto label = report(i, delay, through < 0 ? -1 : outcome(through, erased));
        const auto d = take(account.advance(i, a, b, label));
        std::vector<Debit> rows;
        for (const auto& [t, k] : active) {
            if (t > i - 5)
                break;
            const Amount adjusted = cost(t, k, through, erased) - floor;
            // Removing a nonpositive contribution never worsens the maximum.
            if (adjusted > 0)
                rows.push_back({t, adjusted});
        }
        const Amount prior = 8 * floor + subsets(rows, -5, 8);
        const Amount own = moving ? cost(i, d.level, through, erased) : 0;
        check(d.settled == prior && d.reserved == prior + own && d.reserved <= cap,
              "schedule enumeration disagreed");
        check(d.level >= 0 && d.level <= levels &&
                  (d.level == levels ||
                   (moving && prior + cost(i, d.level + 1, through, erased) > cap)),
              "level not maximal");
        if (moving)
            active.emplace_back(i, d.level);
    }
}

void equivalence() {
    for (int reserve : {0, 49, 99}) {
        Ticket original(reserve);
        LateTicket same(reserve, 0);
        for (int i = 0; i < 180; ++i) {
            const auto a = forecast(i, false), b = forecast(i, true);
            const auto label = report(i, 0, i / 4 % classes);
            compare(take(original.advance(i, a, b, label)), take(same.advance(i, a, b, label)));
        }
    }
    LateTicket defaults, explicit_config(49, 1);
    for (int i = 0; i < 40; ++i) {
        const auto a = forecast(i, false), b = forecast(i, true);
        const auto label = report(i, 1, i % classes);
        compare(take(defaults.advance(i, a, b, label)),
                take(explicit_config.advance(i, a, b, label)));
        check(defaults.state() == explicit_config.state(), "default state mismatch");
    }
}

void reject(LateTicket& account, int i, Input base, Input target, std::optional<Label> label,
            Status expected) {
    const auto before = account.state();
    const auto result = account.advance(i, base, target, label);
    check(result.status == expected && !result.decision && before == account.state(),
          "wrong error, decision on failure or mutated state");
}

void faults() {
    for (int invalid : {-1, 5, std::numeric_limits<int>::min(), std::numeric_limits<int>::max()}) {
        LateTicket bad(49, invalid);
        reject(bad, -1, {}, {}, {}, Status::invalid_config);
    }
    for (int invalid : {-1, 100}) {
        LateTicket bad(invalid, 1);
        reject(bad, 0, {}, {}, {}, Status::invalid_config);
    }
    LateTicket retry(49, 4), clean(49, 4);
    for (int i = 0; i < 32; ++i) {
        const auto a = forecast(i, false), b = forecast(i, true);
        const auto label = report(i, 4, i % 4 - 1);
        if (i == 5)
            reject(retry, i, a, b, Label{0, -1}, Status::unexpected_label);
        if (i == 9 || i == 21) {
            // First ring wrap and a later wrap with populated DP snapshots.
            reject(retry, i - 1, {}, {}, {}, Status::out_of_order);
            reject(retry, i + 1, {}, {}, {}, Status::out_of_order);
            reject(retry, i, {}, {}, {}, Status::missing_label);
            reject(retry, i, {}, {}, Label{i - 7, 1}, Status::unexpected_label);
            reject(retry, i, {}, {}, Label{i - 5, 1}, Status::unexpected_label);
            reject(retry, i, {}, {}, Label{i - 6, -2}, Status::invalid_class);
            reject(retry, i, {}, {}, Label{i - 6, classes}, Status::invalid_class);
            reject(retry, i, a, Input(b).first(11), label, Status::invalid_forecast);
            auto malformed = b;
            malformed.back() = std::numeric_limits<std::int64_t>::max();
            reject(retry, i, a, malformed, label, Status::invalid_forecast);
        }
        compare(take(retry.advance(i, a, b, label)), take(clean.advance(i, a, b, label)));
        check(retry.state() == clean.state(), "retry affected later decisions");
    }
}

void visibility() {
    // Start zero spends exactly 891 ppm. A favorable last label releases
    // 500 ppm at i=5+delay. A permanent erasure never releases it.
    Forecast a{}, b{};
    for (int h = 0; h < ages; ++h) {
        a[h * classes] = 5550000;
        a[h * classes + 1] = 4450000;
        b[h * classes] = 5540000;
        b[h * classes + 1] = 4460000;
    }
    for (int delay = 0; delay <= 4; ++delay) {
        LateTicket known(0, delay), missing(0, delay);
        for (int i = 0; i < 24; ++i) {
            const auto& target = i == 0 || i >= 5 ? b : a;
            const auto arrival = report(i, delay, i == 5 + delay ? 1 : -1);
            const auto d = take(known.advance(i, a, target, arrival));
            const auto m = take(missing.advance(i, a, target, report(i, delay, -1)));
            if (i < 5 + delay)
                compare(d, m);
            if (i == 5 + delay)
                check(d.settled == 391 * unit && d.level > 0, "wrong release date or amount");
            if (i >= 5)
                check(m.settled == cap && m.level == 0, "erased observation released credit");
        }
    }
}

void batch() {
    constexpr int n = 32, width = ages * classes;
    std::array<std::int64_t, n * width> base{}, target{};
    std::array<std::int32_t, n> truth{}, steps{};
    std::array<double, 2 * n> health{};
    for (int i = 0; i < n; ++i) {
        const auto a = forecast(i, false), b = forecast(i, true);
        std::copy(a.begin(), a.end(), base.begin() + i * width);
        std::copy(b.begin(), b.end(), target.begin() + i * width);
    }
    auto run = [&](int delay) {
        return late_ticket(base.data(), target.data(), truth.data(), n, 49, delay,
                           steps.data(), health.data());
    };
    check(run(-1) == static_cast<int>(Status::invalid_config) &&
              run(5) == static_cast<int>(Status::invalid_config),
          "invalid batch delay");
    for (int delay = 0; delay <= 4; ++delay) {
        truth.fill(-2); // Any premature read of the suffix causes an error.
        for (int t = 0; t < n - 2 - delay; ++t)
            truth[t] = outcome(t, false);
        check(run(delay) == 0, "future label consumed");
        LateTicket stream(49, delay);
        for (int i = 0; i < n; ++i) {
            const auto a = forecast(i, false), b = forecast(i, true);
            const int t = i - 2 - delay;
            const auto d = take(stream.advance(i, a, b, report(i, delay, t < 0 ? -1 : truth[t])));
            check(steps[i] == d.level && health[2 * i] == loss(d.settled) &&
                      health[2 * i + 1] == loss(d.reserved),
                  "batch differed from stream");
        }
        truth[3] = -2;
        steps.fill(-1);
        health.fill(-1);
        const int failed = 5 + delay;
        check(run(delay) == static_cast<int>(Status::invalid_class) &&
                  steps[failed - 1] >= 0 && steps[failed] == -1 && steps.back() == -1 &&
                  health[2 * failed - 1] >= 0 && health[2 * failed] == -1,
              "batch failure boundary");
    }
}
} // namespace

int main() {
    equivalence();
    faults();
    visibility();
    batch();
    for (int delay = 0; delay <= 4; ++delay)
        for (int reserve : {0, 49, 99})
            for (bool erased : {false, true})
                enumerate(reserve, delay, erased);
    std::cout << "LateTicket native checks passed\n";
}
