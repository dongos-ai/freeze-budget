// The fixture is parsed and verified before either timing pass. The API is
// linked from a separate translation unit. No forecast generation is timed.
#include "../src/reserve.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using namespace freeze_budget;
using Clock = std::chrono::steady_clock;
using Ticks = std::int64_t;
constexpr int sessions = 3, starts = 3597;

struct Request {
    int sequence;
    std::optional<Label> label;
    Forecast base, proposal;
};

struct Expected {
    int level;
    double settled, reserved;
};

struct Session {
    std::string date;
    std::vector<Request> requests;
    std::vector<Expected> expected;
    Ticks level_sum = 0;
};

using Tape = std::array<Session, sessions>;

void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}

Tape read(const char* path) {
    std::ifstream input(path);
    std::string tag, previous;
    int days, count;
    require((input >> tag >> days >> count) && tag == "FBR1" && days == sessions && count == starts,
            "invalid fixture header");
    Tape tape;
    for (auto& day : tape) {
        require((input >> day.date) && day.date.size() == 10 && day.date > previous &&
                    day.date.find_first_not_of("0123456789-") == std::string::npos,
                "invalid date order");
        previous = day.date;
        day.requests.resize(starts);
        day.expected.resize(starts);
        for (int i = 0; i < starts; ++i) {
            auto& r = day.requests[i];
            auto& e = day.expected[i];
            int slot, value;
            require((input >> r.sequence >> slot >> value) && r.sequence == i, "invalid sequence");
            if (i >= 2)
                r.label = Label{slot, value};
            else
                require(slot == -1 && value == -1, "early observation");
            for (auto& tick : r.base)
                input >> tick;
            for (auto& tick : r.proposal)
                input >> tick;
            require((input >> e.level >> e.settled >> e.reserved) && e.level >= 0 &&
                        e.level <= levels,
                    "invalid forecast or reference output");
            day.level_sum += e.level;
        }
    }
    input >> std::ws;
    require(input.eof(), "trailing fixture data");
    return tape;
}

void validate(const Tape& tape) {
    for (const auto& day : tape) {
        Reserve account;
        for (const auto& r : day.requests) {
            const auto result = account.advance(r.sequence, r.base, r.proposal, r.label);
            const auto& e = day.expected[r.sequence];
            require(result.decision && result.decision->level == e.level &&
                        std::abs(loss(result.decision->settled) - e.settled) <= 1e-12 &&
                        std::abs(loss(result.decision->reserved) - e.reserved) <= 1e-12,
                    "stream disagrees with archived certificate");
        }
    }
}

Ticks ns(Clock::time_point start, Clock::time_point stop) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start).count();
}

// Nearest-rank percentiles. Keep clock overhead in the reported distribution.
Ticks percentile(const std::vector<Ticks>& sorted, int percent) {
    return sorted[(sorted.size() * percent + 99) / 100 - 1];
}

void measure(const Tape& tape, int repeats) {
    const int calls = sessions * starts * repeats;
    std::vector<Ticks> latency(calls), overhead(10001);
    for (auto& value : overhead) {
        const auto begin = Clock::now();
        const auto end = Clock::now();
        value = ns(begin, end);
    }
    int index = 0;
    for (int pass = 0; pass < repeats; ++pass) {
        for (const auto& day : tape) {
            Reserve account;
            Ticks total = 0;
            for (const auto& r : day.requests) {
                const auto begin = Clock::now();
                const auto result = account.advance(r.sequence, r.base, r.proposal, r.label);
                const auto end = Clock::now();
                latency[index++] = ns(begin, end);
                require(result.decision.has_value(), "latency pass failed");
                total += result.decision->level;
            }
            require(total == day.level_sum, "latency checksum failed");
        }
    }
    // One clock pair per session for throughput. The timed loop includes a
    // success check and consumption of the level, but no per-call clocks.
    Ticks elapsed = 0, checksum = 0;
    for (int pass = 0; pass < repeats; ++pass) {
        for (const auto& day : tape) {
            Reserve account;
            Ticks total = 0;
            const auto begin = Clock::now();
            for (const auto& r : day.requests) {
                const auto result = account.advance(r.sequence, r.base, r.proposal, r.label);
                require(result.decision.has_value(), "throughput pass failed");
                total += result.decision->level;
            }
            const auto end = Clock::now();
            elapsed += ns(begin, end);
            require(total == day.level_sum, "throughput checksum failed");
            checksum += total;
        }
    }
    require(index == calls && elapsed > 0, "invalid timing");
    std::sort(latency.begin(), latency.end());
    std::sort(overhead.begin(), overhead.end());
    std::cout << "{\n"
              << "  \"dates\": [\"" << tape[0].date << "\", \"" << tape[1].date << "\", \""
              << tape[2].date << "\"],\n"
              << "  \"repetitions\": " << repeats << ",\n"
              << "  \"calls_per_pass\": " << calls << ",\n"
              << "  \"account_bytes\": " << sizeof(Reserve) << ",\n"
              << "  \"clock_pair_p50_ns\": " << percentile(overhead, 50) << ",\n"
              << "  \"p50_ns\": " << percentile(latency, 50) << ",\n"
              << "  \"p99_ns\": " << percentile(latency, 99) << ",\n"
              << "  \"throughput_ns\": " << elapsed << ",\n"
              << "  \"calls_per_second\": " << 1000000000LL * calls / elapsed << ",\n"
              << "  \"level_sum\": " << checksum << "\n}\n";
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 3, "usage: bench_reserve build/reserve.txt {--check|repetitions}");
        const auto tape = read(argv[1]);
        validate(tape); // One complete unmeasured warm-up.
        const std::string option = argv[2];
        if (option == "--check") {
            std::cout << "Checked " << sessions * starts << " archived stream decisions\n";
            return 0;
        }
        std::size_t used = 0;
        const int repeats = std::stoi(option, &used);
        require(used == option.size() && repeats >= 1 && repeats <= 200, "expected 1..200 passes");
        measure(tape, repeats);
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "reserve benchmark: " << e.what() << '\n';
        return 1;
    }
}
