#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <span>

namespace freeze_budget {

using Amount = __int128_t; // Supported by the target GCC and Clang toolchains.
inline constexpr int ages = 4;
inline constexpr int classes = 3;
inline constexpr int levels = 16384;
inline constexpr int grid = 10000000;
inline constexpr int max_starts = 3000000;
inline constexpr Amount denominator = Amount{grid} * levels;
inline constexpr Amount scale = 2 * ages * denominator * denominator;
static_assert(scale % 1000000 == 0);

// Row major, four ages x three classes. Each row sums to grid integer ticks.
using Forecast = std::array<std::int64_t, ages * classes>;
using Input = std::span<const std::int64_t>;
using Charges = std::array<Amount, classes>;

struct Label {
    std::int64_t slot;
    int value;
};

enum class Mode { shared, separate };
enum class Status {
    ok = 0,
    invalid_config = 1,
    invalid_class = 2,
    invalid_forecast = 3,
    invariant_failure = 4,
    out_of_order,
    missing_label,
    unexpected_label,
    exhausted
};

struct Decision {
    std::int32_t level; // Interpolate from base to proposal by level / levels.
    Amount settled;
    Amount reserved; // Settled plus worst outstanding charges.
    Amount limit;
};

struct Result {
    Status status;
    std::optional<Decision> decision; // Engaged only for Status::ok.
};

// All amounts are signed multiples of 1/scale half-Brier. After start i,
// pending[0..4] represents targets i-1 through i+3, padding negative slots
// with zeros. Separate mode also tracks maxima per forecast in loose[].
struct Ledger {
    std::int64_t next = 0;
    Amount settled = 0;
    Amount reserved = 0;
    std::array<Charges, ages + 1> pending{};
    std::array<Amount, ages + 1> loose{};

    bool operator==(const Ledger&) const = default;
};

class Reserve {
  public:
    // One instance per session. The caller serializes access. Bad parameters
    // (ppm outside [0, 1'000'000] or unknown mode) fail on every advance.
    explicit Reserve(int ppm = 99, Mode mode = Mode::shared) noexcept : ppm_(ppm), mode_(mode) {}

    [[nodiscard]] const Ledger& state() const noexcept {
        return state_;
    }

    // Submit every potential start in order, beginning at 0. Omit the label
    // on starts 0 and 1, then provide exactly the label for target start-2.
    // No allocation, I/O, input retention or access to future labels. Any
    // error leaves the entire ledger unchanged. Retry the same start with
    // corrected inputs. Do not publish a new decision until it succeeds.
    [[nodiscard]] Result advance(std::int64_t start, Input base, Input proposal,
                                 std::optional<Label> label = std::nullopt) noexcept;

  private:
    int ppm_;
    Mode mode_;
    Ledger state_{};
};

inline double loss(Amount amount) noexcept {
    return static_cast<double>(amount) / static_cast<double>(scale);
}

} // namespace freeze_budget

// Existing batch ABI. On an error the preceding successful rows remain written.
extern "C" int reserve(const std::int64_t* base, const std::int64_t* target,
                       const std::int32_t* truth, int n, int ppm, int shared, std::int32_t* steps,
                       double* health) noexcept;
