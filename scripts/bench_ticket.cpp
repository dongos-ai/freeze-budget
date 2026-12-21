// Parse, independently verify and warm up before the two timing passes.
// Build with -std=c++20 -Isrc scripts/bench_ticket.cpp src/ticket.cpp
#include "ticket.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using namespace freeze_budget;
using Clock = std::chrono::steady_clock;
using Ticks = std::int64_t;
constexpr Amount unit = scale / 1000000;
constexpr Amount cap = 891 * unit;

struct Request {
    int start, expected;
    std::optional<Label> due;
    Forecast base, proposal;
};

struct Session {
    int floor = 0;
    std::vector<Request> rows;
    Ticks level_sum = 0;
};

struct Tape {
    std::vector<Session> sessions;
    std::size_t rows = 0;
};

void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}

constexpr std::string_view spaces = " \t\r\v\f";

template <typename T> T number(std::string_view& row) {
    const auto start = row.find_first_not_of(spaces);
    require(start != row.npos, "missing field");
    row.remove_prefix(start);
    T value{};
    const auto result = std::from_chars(row.data(), row.data() + row.size(), value);
    require(result.ec == std::errc{}, "invalid integer");
    row.remove_prefix(result.ptr - row.data());
    require(row.empty() || spaces.find(row.front()) != spaces.npos, "invalid field separator");
    return value;
}

void read_forecast(std::string_view& row, Forecast& forecast) {
    for (int age = 0; age < ages; ++age) {
        Ticks sum = 0;
        for (int c = 0; c < classes; ++c) {
            const auto tick = number<Ticks>(row);
            require(tick >= 0 && tick <= grid, "forecast tick out of range");
            forecast[age * classes + c] = tick;
            sum += tick;
        }
        require(sum == grid, "forecast row off simplex");
    }
}

// Headerless. A start of zero always creates a new account, even at the same floor.
Tape read_tape(const char* path) {
    std::ifstream input(path);
    require(input.is_open(), "cannot open fixture");
    Tape tape;
    std::string line;
    std::size_t line_number = 0;
    try {
        while (std::getline(input, line)) {
            ++line_number;
            std::string_view row(line);
            if (row.find_first_not_of(spaces) == row.npos)
                continue;
            const int floor = number<int>(row);
            require(floor >= 0 && floor <= 99, "invalid floor");
            Request r{};
            r.start = number<int>(row);
            if (r.start == 0) {
                tape.sessions.emplace_back();
                tape.sessions.back().floor = floor;
            }
            require(!tape.sessions.empty(), "first start must be zero");
            auto& s = tape.sessions.back();
            require(floor == s.floor, "floor changed mid-session");
            require(r.start >= 0 && r.start < max_starts &&
                        static_cast<std::size_t>(r.start) == s.rows.size(),
                    "missing or misordered start");
            const int label = number<int>(row);
            if (r.start < 2) {
                require(label == -1, "early observation");
            } else {
                require(label >= 0 && label < classes, "invalid or missing observation");
                r.due = Label{r.start - 2, label};
            }
            r.expected = number<int>(row);
            require(r.expected >= 0 && r.expected <= levels, "invalid expected level");
            read_forecast(row, r.base);
            read_forecast(row, r.proposal);
            require(row.find_first_not_of(spaces) == row.npos, "trailing field");
            s.rows.push_back(r);
            s.level_sum += r.expected;
            ++tape.rows;
        }
    } catch (const std::runtime_error& error) {
        throw std::runtime_error("line " + std::to_string(line_number) + ": " + error.what());
    }
    require(input.eof() && !input.bad() && tape.rows > 0, "empty or unreadable fixture");
    return tape;
}

// Evaluate the original squared distances directly on the common integer grid.
// The factor 1/(2 * ages) is already in scale. No production pricing helpers.
Amount change(const Request& r, int level, int age, int label) {
    Amount sum = 0;
    for (int c = 0; c < classes; ++c) {
        const int at = classes * age + c;
        const Amount truth = c == label ? denominator : 0;
        const Amount before = Amount{r.base[at]} * levels - truth;
        const Amount after = before + Amount{level} * (r.proposal[at] - r.base[at]);
        sum += after * after - before * before;
    }
    return sum;
}

Amount worst(const Request& r, int level) {
    Amount sum = 0;
    for (int age = 0; age < ages; ++age) {
        Amount high = change(r, level, age, 0);
        for (int label = 1; label < classes; ++label)
            high = std::max(high, change(r, level, age, label));
        sum += high;
    }
    return sum;
}

void validate(const Session& s) {
    Ticket account(s.floor);
    // dp[n][k] prices up to k compatible starts among the first n, including
    // floor credit for each unused slot. Retain every prefix for this check.
    std::vector<std::array<Amount, 9>> dp(1);
    for (int k = 0; k <= 8; ++k)
        dp[0][k] = k * unit * s.floor;
    std::vector<int> seen;
    for (const auto& r : s.rows) {
        if (r.due)
            seen.push_back(r.due->value);
        if (r.start >= 5) {
            // This start's fourth and final label has just become observable.
            const int j = r.start - 5;
            const auto& prior = s.rows[j];
            Amount realized = 0;
            for (int age = 0; age < ages; ++age)
                realized += change(prior, prior.expected, age, seen.at(j + age));
            auto next = dp.back();
            const auto& compatible = dp[std::max(0, j - 4)];
            for (int k = 1; k <= 8; ++k)
                next[k] = std::max(next[k], compatible[k - 1] + realized);
            dp.push_back(next);
        }
        const auto result = account.advance(r.start, r.base, r.proposal, r.due);
        const auto settled = dp.back()[8];
        const auto reserved = settled + worst(r, r.expected);
        // The worst charge is convex in level, with a feasible zero endpoint.
        if (result.status != Status::ok || !result.decision ||
            result.decision->level != r.expected || result.decision->settled != settled ||
            result.decision->reserved != reserved || result.decision->limit != cap ||
            settled > cap || reserved > cap ||
            (r.expected < levels && settled + worst(r, r.expected + 1) <= cap)) {
            throw std::runtime_error("invalid decision or charge at start " +
                                     std::to_string(r.start) + ", floor " +
                                     std::to_string(s.floor));
        }
    }
}

Ticks ns(Clock::time_point begin, Clock::time_point end) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(end - begin).count();
}

// Nearest ranks. Per-call timings include the clock pair.
Ticks percentile(const std::vector<Ticks>& sorted, int percent) {
    return sorted[(sorted.size() * percent + 99) / 100 - 1];
}

void measure(const Tape& tape, int repeats) {
    require(tape.rows <= std::numeric_limits<std::size_t>::max() / 100 / repeats,
            "too many timed requests");
    const std::size_t calls = tape.rows * repeats;
    std::vector<Ticks> latency(calls), overhead(10001);
    for (auto& value : overhead) {
        const auto begin = Clock::now();
        const auto end = Clock::now();
        value = ns(begin, end);
    }
    std::size_t index = 0;
    for (int pass = 0; pass < repeats; ++pass) {
        for (const auto& s : tape.sessions) {
            Ticket account(s.floor);
            Ticks total = 0;
            for (const auto& r : s.rows) {
                const auto begin = Clock::now();
                const auto result = account.advance(r.start, r.base, r.proposal, r.due);
                const auto end = Clock::now();
                latency[index++] = ns(begin, end);
                require(result.decision.has_value(), "latency pass failed");
                total += result.decision->level;
            }
            require(total == s.level_sum, "latency checksum failed");
        }
    }
    // Measure throughput separately with one clock pair per session.
    Ticks elapsed = 0, checksum = 0;
    for (int pass = 0; pass < repeats; ++pass) {
        for (const auto& s : tape.sessions) {
            Ticket account(s.floor);
            Ticks total = 0;
            const auto begin = Clock::now();
            for (const auto& r : s.rows) {
                const auto result = account.advance(r.start, r.base, r.proposal, r.due);
                require(result.decision.has_value(), "throughput pass failed");
                total += result.decision->level;
            }
            const auto end = Clock::now();
            elapsed += ns(begin, end);
            require(total == s.level_sum, "throughput checksum failed");
            checksum += total;
        }
    }
    require(index == calls && elapsed > 0, "invalid timing");
    std::sort(latency.begin(), latency.end());
    std::sort(overhead.begin(), overhead.end());
    std::cout << "{\n"
              << "  \"sessions\": " << tape.sessions.size() << ",\n"
              << "  \"rows\": " << tape.rows << ",\n"
              << "  \"repetitions\": " << repeats << ",\n"
              << "  \"calls_per_pass\": " << calls << ",\n"
              << "  \"account_bytes\": " << sizeof(Ticket) << ",\n"
              << "  \"state_bytes\": " << sizeof(Ticket{}.state()) << ",\n"
              << "  \"clock_pair_p50_ns\": " << percentile(overhead, 50) << ",\n"
              << "  \"p50_ns\": " << percentile(latency, 50) << ",\n"
              << "  \"p99_ns\": " << percentile(latency, 99) << ",\n"
              << "  \"throughput_ns\": " << elapsed << ",\n"
              << "  \"calls_per_second\": " << static_cast<Ticks>(1e9L * calls / elapsed) << ",\n"
              << "  \"level_sum\": " << checksum << "\n}\n";
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 3, "usage: bench_ticket build/ticket.txt {--check|repetitions}");
        std::string_view option(argv[2]);
        const bool check = option == "--check";
        const int repeats = check ? 1 : number<int>(option);
        require(check || (option.empty() && repeats >= 1 && repeats <= 200),
                "expected --check or 1..200 repetitions");
        const auto tape = read_tape(argv[1]);
        for (const auto& session : tape.sessions)
            validate(session);
        if (check) {
            std::cout << "Checked " << tape.rows << " ticket decisions across "
                      << tape.sessions.size() << " sessions\n";
        } else {
            measure(tape, repeats);
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "ticket benchmark: " << error.what() << '\n';
        return 1;
    }
}
