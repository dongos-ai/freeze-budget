// Run with make test-reserve. These checks stay active with -DNDEBUG.
#include "../src/reserve.hpp"
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <random>
#include <type_traits>

namespace {
using namespace freeze_budget;
static_assert(std::is_trivially_copyable_v<Reserve>);
static_assert(std::is_nothrow_copy_assignable_v<Ledger>);

void check(bool ok, const char* message) {
    if (!ok) {
        std::cerr << "reserve stream failure: " << message << '\n';
        std::exit(1);
    }
}

Forecast constant(std::int64_t a, std::int64_t b) {
    Forecast f{};
    for (int i = 0; i < ages; ++i) {
        f[3 * i] = a;
        f[3 * i + 1] = b;
        f[3 * i + 2] = grid - a - b;
    }
    return f;
}

void errors_and_retry() {
    const Forecast base = constant(grid / 2, grid / 2);
    const Forecast up = constant(grid, 0), down = constant(0, grid);
    Reserve account(30000);
    auto refuse = [&](std::int64_t i, Input a, Input b, std::optional<Label> label,
                      Status expected) {
        const Ledger before = account.state();
        const auto response = account.advance(i, a, b, label);
        check(response.status == expected && !response.decision, "error was not fail-closed");
        check(account.state() == before, "failed request mutated ledger");
    };
    refuse(-1, base, up, {}, Status::out_of_order);
    refuse(1, base, up, {}, Status::out_of_order);
    refuse(0, base, up, Label{0, 0}, Status::unexpected_label);
    const auto first = account.advance(0, base, up);
    check(first.decision && first.decision->level == 955, "first known answer");
    refuse(0, base, up, {}, Status::out_of_order);
    refuse(1, base, down, Label{0, 1}, Status::unexpected_label);
    Reserve separate(30000, Mode::separate);
    check(separate.advance(0, base, up).decision.has_value(), "separate first");
    const auto loose = separate.advance(1, base, down);
    const auto shared = account.advance(1, base, down);
    check(loose.decision && loose.decision->level == 955, "separate second");
    check(shared.decision && shared.decision->level == 2259, "joint second");

    // A missing outcome must preserve even the charges that would settle now.
    Reserve control = account;
    refuse(2, base, up, {}, Status::missing_label);
    refuse(3, base, up, Label{1, 0}, Status::out_of_order);
    refuse(2, base, up, Label{-1, 0}, Status::unexpected_label);
    refuse(2, base, up, Label{1, 0}, Status::unexpected_label);
    refuse(2, base, up, Label{0, -1}, Status::invalid_class);
    refuse(2, base, up, Label{0, 3}, Status::invalid_class);
    const Label due{0, 1};
    refuse(2, {}, up, due, Status::invalid_forecast);
    refuse(2, base, Input(up).first(11), due, Status::invalid_forecast);
    auto invalid = up;
    invalid.back() = std::numeric_limits<std::int64_t>::max();
    refuse(2, base, invalid, due, Status::invalid_forecast);
    invalid.back() = -1;
    refuse(2, invalid, up, due, Status::invalid_forecast);
    invalid.back() = 1;
    refuse(2, base, invalid, due, Status::invalid_forecast);
    const auto retry = account.advance(2, base, up, due);
    const auto clean = control.advance(2, base, up, due);
    check(retry.decision && clean.decision && retry.decision->level == clean.decision->level &&
              account.state() == control.state(),
          "retry disagrees with uninterrupted sequence");
    refuse(3, base, up, due, Status::unexpected_label);
    for (auto bad : {Reserve(-1), Reserve(1000001), Reserve(99, static_cast<Mode>(9))}) {
        const auto result = bad.advance(0, base, up);
        check(result.status == Status::invalid_config && !result.decision &&
                  bad.state() == Ledger{},
              "invalid configuration");
    }
}

void compare_batch() {
    constexpr int count = 127;
    constexpr int width = ages * classes;
    std::array<std::int64_t, count * width> base{}, target{};
    std::array<std::int32_t, count + 3> labels{};
    std::array<std::int32_t, count> chosen{};
    std::array<double, count * 2> health{};
    std::minstd_rand random(735581);
    for (auto* rows : {&base, &target}) {
        for (int j = 0; j < count * width; j += classes) {
            auto a = random() % (grid + 1);
            auto b = random() % (grid + 1);
            (*rows)[j] = std::min(a, b);
            (*rows)[j + 1] = std::max(a, b) - std::min(a, b);
            (*rows)[j + 2] = grid - std::max(a, b);
        }
    }
    for (auto& c : labels)
        c = random() % classes;
    auto batch = [&](int n, int ppm, int shared) {
        return reserve(base.data(), target.data(), labels.data(), n, ppm, shared, chosen.data(),
                       health.data());
    };
    for (const int ppm : {0, 1, 99, 30000, 1000000}) {
        for (const int shared : {0, 1}) {
            check(batch(count, ppm, shared) == 0, "valid batch rejected");
            Reserve account(ppm, shared ? Mode::shared : Mode::separate);
            for (int i = 0; i < count; ++i) {
                std::optional<Label> due;
                if (i >= 2)
                    due = Label{i - 2, labels[i - 2]};
                const auto result = account.advance(i, Input(base).subspan(i * width, width),
                                                    Input(target).subspan(i * width, width), due);
                check(result.status == Status::ok && result.decision, "valid stream rejected");
                const auto& d = *result.decision;
                check(account.state().next == i + 1 && d.reserved <= d.limit &&
                          d.limit == (scale / 1000000) * ppm * (i + 1),
                      "prefix accounting");
                check(d.level == chosen[i] && loss(d.settled) == health[2 * i] &&
                          loss(d.reserved) == health[2 * i + 1],
                      "batch outputs differ");
                if (ppm == 1000000)
                    check(d.level == levels, "unit credit must allow every full step");
            }
        }
    }
    // Keep the C ABI's validation order and partial writes, including the
    // rule that unavailable terminal labels are never read.
    check(batch(count + max_starts, 0, 1) == 1 && batch(count, 0, 2) == 1, "batch options");
    labels[0] = -1;
    chosen.fill(-1);
    health.fill(-1.0);
    check(batch(count, 99, 1) == 2 && chosen[1] >= 0 && chosen[2] == -1 && health[4] == -1,
          "batch label boundary");
    check(batch(2, 99, 0) == 0, "read an unsettled label");
    target[2 * width + 1] = -1;
    check(batch(count, 99, 1) == 2, "batch error precedence");
    labels[0] = 0;
    check(batch(count, 99, 1) == 3, "batch endpoint error");
}
} // namespace

int main() {
    errors_and_retry();
    compare_batch();
    std::cout << "Reserve stream checks passed\n";
}
