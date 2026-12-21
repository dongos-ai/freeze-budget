// These checks stay active with -DNDEBUG. Build with -std=c++20 -Isrc
// tests/test_ticket_native.cpp src/ticket.cpp
#include "ticket.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <utility>
#include <vector>

namespace {
using namespace freeze_budget;
constexpr Amount unit = scale / 1000000;
constexpr Amount cap = 891 * unit;
static_assert(noexcept(std::declval<Ticket&>().advance(0, Input{}, Input{})));

void check(bool ok, const char* message) {
    if (!ok) {
        std::cerr << "ticket test failure: " << message << '\n';
        std::exit(1);
    }
}

Forecast move_to_second(int ticks) {
    Forecast f{};
    for (int age = 0; age < ages; ++age) {
        f[age * classes] = grid - ticks;
        f[age * classes + 1] = ticks;
    }
    return f;
}

std::optional<Label> due(int i, int value) {
    if (i < 2)
        return std::nullopt;
    return Label{i - 2, value};
}

Decision issue(Ticket& account, int i, Input base, Input proposal, int outcome) {
    const auto reply = account.advance(i, base, proposal, due(i, outcome));
    check(reply.status == Status::ok && reply.decision, "valid request failed");
    const auto d = *reply.decision;
    check(d.level >= 0 && d.level <= levels && d.settled <= d.reserved && d.reserved <= cap &&
              d.limit == cap,
          "invalid decision bounds");
    return d;
}

void reject(Ticket& account, std::int64_t i, Input base, Input proposal,
            std::optional<Label> label, Status expected) {
    const auto before = account.state();
    const auto reply = account.advance(i, base, proposal, label);
    check(reply.status == expected && !reply.decision, "incorrect status or published on error");
    check(account.state() == before, "rejected request changed state");
}

void faults_and_retry() {
    const auto base = move_to_second(0), target = move_to_second(grid);
    for (const int floor : {-1, 100, std::numeric_limits<int>::min(),
                            std::numeric_limits<int>::max()}) {
        Ticket bad(floor);
        reject(bad, -1, {}, {}, Label{1, -1}, Status::invalid_config);
        reject(bad, 0, base, target, {}, Status::invalid_config);
    }
    Ticket account, clean(49);  // Both APIs default to the primary reserve.
    reject(account, -1, {}, {}, {}, Status::out_of_order);
    reject(account, max_starts, base, target, {}, Status::out_of_order);
    reject(account, 0, {}, {}, Label{0, -1}, Status::unexpected_label);
    for (int i = 0; i < 5; ++i) {
        if (i == 1)
            reject(account, 1, base, target, Label{0, 0}, Status::unexpected_label);
        auto scratch = target;
        issue(account, i, base, scratch, 0);
        scratch.fill(-1); // No pending forecast may alias caller storage.
        issue(clean, i, base, target, 0);
    }
    // The first four-age debit settles on start five. Even a late validation
    // failure must leave that debit and its earlier three labels intact.
    const Label last{3, 0};
    reject(account, 0, base, target, {}, Status::out_of_order);
    reject(account, 4, {}, {}, {}, Status::out_of_order);
    reject(account, 6, {}, {}, {}, Status::out_of_order);
    reject(account, 5, {}, {}, {}, Status::missing_label);
    reject(account, 5, {}, {}, Label{2, -1}, Status::unexpected_label);
    reject(account, 5, base, target, Label{4, 0}, Status::unexpected_label);
    reject(account, 5, base, target, Label{3, -1}, Status::invalid_class);
    reject(account, 5, {}, {}, Label{3, classes}, Status::invalid_class);
    reject(account, 5, {}, target, last, Status::invalid_forecast);
    reject(account, 5, base, Input(target).first(11), last, Status::invalid_forecast);
    std::array<std::int64_t, ages * classes + 1> extra{};
    std::copy(target.begin(), target.end(), extra.begin());
    reject(account, 5, extra, target, last, Status::invalid_forecast);
    reject(account, 5, base, extra, last, Status::invalid_forecast);
    for (const auto tick : {std::int64_t{-1}, std::int64_t{1}, std::int64_t{grid + 1},
                            std::numeric_limits<std::int64_t>::max(),
                            std::numeric_limits<std::int64_t>::min()}) {
        auto bad = base;
        bad.back() = tick;
        reject(account, 5, bad, target, last, Status::invalid_forecast);
        reject(account, 5, base, bad, last, Status::invalid_forecast);
    }
    auto bad = move_to_second(grid / 2);
    --bad[0];
    ++bad[3]; // Overall mass is right, two age sums are wrong.
    reject(account, 5, base, bad, last, Status::invalid_forecast);
    for (int i = 5; i < 17; ++i) {
        const auto a = issue(account, i, base, target, i == 5 ? 0 : i % classes);
        const auto b = issue(clean, i, base, target, i == 5 ? 0 : i % classes);
        check(a.level == b.level && a.settled == b.settled && a.reserved == b.reserved &&
                  account.state() == clean.state(),
              "corrected retry diverged from clean run");
    }
    Ticket reset(49);
    const auto fresh = issue(reset, 0, base, target, 0);
    check(fresh.settled == 8 * 49 * unit, "debits carried across sessions");
}

// Moving mass p from a certain first class to the second has worst excess
// p^2, attained on class zero. Here p = level / (levels * divisor).
Amount square(int level, int divisor) {
    return scale * level * level / (levels * levels) / divisor / divisor;
}

void visibility() {
    const auto base = move_to_second(0), target = move_to_second(grid);
    Ticket costly(0), helpful(0);
    int initial = 0;
    for (int i = 0; i <= 5; ++i) {
        const auto a = issue(costly, i, base, target, 0);
        const auto b = issue(helpful, i, base, target, 1);
        if (i == 0)
            initial = a.level;
        if (i < 5) {
            check(a.level == initial && b.level == initial && a.settled == 0 && b.settled == 0 &&
                      a.reserved == square(initial, 1) && b.reserved == a.reserved,
                  "unavailable predecessor influenced a decision");
        } else {
            check(a.settled == square(initial, 1) && a.level < initial && b.settled == 0 &&
                      b.level == initial,
                  "incorrect treatment of realized loss or gain");
        }
    }
}

void exact_boundary() {
    // For outcome zero, (0.446)^2 - (0.445)^2 = exactly 891 millionths.
    // A full step is feasible at equality. Once that start settles, any
    // positive move has to fail, while a flat proposal still takes full level.
    Ticket account(0);
    const auto base = move_to_second(4450000), target = move_to_second(4460000);
    for (int i = 0; i < 5; ++i) {
        const auto d = issue(account, i, base, target, 0);
        check(d.level == levels && d.reserved == cap, "exactly affordable step rejected");
    }
    const auto stopped = issue(account, 5, base, target, 0);
    check(stopped.settled == cap && stopped.level == 0, "exhausted budget still spent");
    const auto flat = issue(account, 6, base, base, 0);
    check(flat.settled == cap && flat.level == levels, "flat proposal clipped at equality");
}

struct Debit {
    int start;
    Amount cost;
};

// Enumerate compatible subsets directly, without the production recurrence.
// Omitted starts have zero cost and cannot improve on an unused slot.
Amount subsets(const std::vector<Debit>& tape, int latest, int slots, Amount floor) {
    Amount best = slots * floor;
    if (slots > 0) {
        for (const auto& entry : tape) {
            if (entry.start > latest)
                break;
            const auto prior = subsets(tape, entry.start - 5, slots - 1, floor);
            best = std::max(best, prior + entry.cost);
        }
    }
    return best;
}

void spacing_and_capacity() {
    const auto base = move_to_second(0), small = move_to_second(grid / 100);
    for (int floor : {0, 1, 49, 98, 99}) {
        Ticket account(floor);
        std::vector<Debit> active;
        for (int i = 0; i <= 55; ++i) {
            // Adjacent and four-apart starts compete. A fifth slot opens
            // exactly at distance five. Later the eight-slot cap is binding.
            const bool moving = i % 5 == 0 || i == 1 || i == 4 || i == 9;
            const auto d = issue(account, i, base, moving ? small : base, 0);
            const auto prior = subsets(active, i - 5, 8, floor * unit);
            const Amount own = moving ? square(d.level, 100) : 0;
            check(d.settled == prior && d.reserved == prior + own, "wrong subset price");
            check(d.level == levels || (moving && prior + square(d.level + 1, 100) > cap),
                  "nonmaximal interpolation");
            if (moving)
                active.push_back({i, own});
        }
    }
}

void batch_boundary() {
    constexpr int n = 12, width = ages * classes;
    std::array<std::int64_t, n * width> a{}, b{};
    std::array<std::int32_t, n> labels{}, steps{};
    std::array<double, n * 2> health{};
    for (int i = 0; i < n; ++i) {
        const auto base = move_to_second(0), target = move_to_second(grid);
        std::copy(base.begin(), base.end(), a.begin() + width * i);
        std::copy(target.begin(), target.end(), b.begin() + width * i);
    }
    auto run = [&](int count, int floor) {
        return ticket(a.data(), b.data(), labels.data(), count, floor, steps.data(), health.data());
    };
    check(run(n, 100) == static_cast<int>(Status::invalid_config) &&
              run(max_starts + 1, 49) == static_cast<int>(Status::invalid_config),
          "batch configuration");
    labels[n - 2] = labels[n - 1] = -1;
    check(run(n, 49) == 0, "batch consumed a future outcome");
    Ticket stream(49);
    for (int i = 0; i < n; ++i) {
        const auto d = issue(stream, i, Input(a).subspan(i * width, width),
                             Input(b).subspan(i * width, width), 0);
        check(d.level == steps[i] && health[2 * i] == loss(d.settled) &&
                  health[2 * i + 1] == loss(d.reserved),
              "batch/stream mismatch");
    }
    steps.fill(-1);
    health.fill(-1);
    labels[3] = classes;
    b[5 * width] = -1;
    check(run(n, 49) == static_cast<int>(Status::invalid_class) && steps[4] >= 0 &&
              steps[5] == -1 && health[9] >= 0 && health[10] == -1,
          "batch wrote rejected output or checked forecast before label");
    labels[3] = 0;
    check(run(n, 49) == static_cast<int>(Status::invalid_forecast), "batch forecast error");
}
} // namespace

int main() {
    faults_and_retry();
    visibility();
    exact_boundary();
    spacing_and_capacity();
    batch_boundary();
    std::cout << "Ticket native checks passed\n";
}
