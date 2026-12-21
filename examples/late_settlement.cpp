// g++ -std=c++20 -O2 examples/late_settlement.cpp src/ticket.cpp src/late.cpp -o demo_late
// A replay fault and two ways of handling the uncertain label at slot 3.
#include "../src/ticket.hpp"
#include "../src/late.hpp"
#include <array>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string_view>

using namespace freeze_budget;

template<class Account>
bool run(std::string_view name, Account account, int delay, int report_at_three) {
    Forecast base{};
    for (int h = 0; h < ages; ++h) base[h * classes] = grid;
    std::array<int,2> moves{};
    for (int i = 0; i <= 40; ++i) {
        auto proposal = base;
        if (i == 0 || i == 5) {
            constexpr std::array shift{14,6,0,42};
            for (int h = 0; h < ages; ++h) {
                const int moved = shift[h] * (grid / 1000);
                proposal[h * classes] -= moved;
                proposal[h * classes + 1] = moved;
            }
        }
        const int due = i - 2 - delay;
        std::optional<Label> final;
        if (due >= 0) final = Label{due, due == 3 ? report_at_three : 0};
        const auto result = account.advance(i, base, proposal, final);
        if (!result.decision) throw std::runtime_error("unexpected refusal");
        if (i == 0 || i == 5) moves[i/5] = result.decision->level;
    }
    // All 44 actual outcomes are zero. The sole legal schedule takes both moves.
    const auto a = std::int64_t{moves[0]}, b = std::int64_t{moves[1]};
    const auto numerator = 499 * (a*a + b*b);
    constexpr auto divisor = std::int64_t{9} * levels * levels;
    std::cout << name << "  levels " << a << ", " << b << "  "
              << std::fixed << std::setprecision(3)
              << static_cast<double>(numerator) / divisor << " millionths\n";
    return numerator <= 99 * divisor;
}

int main() {
    const bool wrong = run("Provisional accepted as final",Ticket{},0,1);
    const bool on_time = run("Final before the deadline",Ticket{},0,0);
    const bool late = run("Final one slot later",LateTicket{49,1},1,0);
    const bool missing = run("Explicitly unavailable",LateTicket{49,0},0,-1);
    return wrong || !on_time || !late || !missing;
}
