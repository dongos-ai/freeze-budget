// Worst tilted mean across all completions of the unknown labels. In units
// of 1/scale, a start has absolute excess <= scale. Even the weighted sum
// (10 * 100000 * scale) is below 2^98. Only the final diagnostics use doubles.
#include "reserve.hpp"
#include <algorithm>
#include <array>
#include <functional>
#include <iterator>
#include <set>

namespace {
using namespace freeze_budget;

constexpr int capacity = 100000;
constexpr Amount credit = 99 * (scale / 1000000);
constexpr Amount floor_cost = -10 * credit;
constexpr Amount absent = -(Amount{1} << 120);
static_assert(ages == 4 && classes == 3);

Amount worst(const Charges& row) noexcept {
    return std::max({row[0], row[1], row[2]});
}

struct Pending {
    Amount observed = 0;
    std::array<Charges, ages> by_age{};
};

// Expand each age's exact change in squared distance as A*k^2 + B[c]*k.
struct Proposal {
    std::array<Charges, ages> slope{};
    std::array<Amount, ages> curve{};
    Amount curvature = 0;

    bool prepare(const std::int64_t* base, const std::int64_t* target) noexcept {
        for (int h = 0; h < ages; ++h) {
            Amount sum_a = 0, sum_b = 0, common = 0;
            for (int c = 0; c < classes; ++c) {
                const Amount a = base[classes * h + c], b = target[classes * h + c];
                if (a < 0 || a > grid || b < 0 || b > grid)
                    return false;
                sum_a += a;
                sum_b += b;
                const Amount d = b - a;
                curve[h] += d * d;
                common += 2 * levels * a * d;
                slope[h][c] = -2 * denominator * d;
            }
            if (sum_a != grid || sum_b != grid)
                return false;
            for (auto& x : slope[h])
                x += common;
            curvature += curve[h];
        }
        return true;
    }

    Pending accept(Amount k) const noexcept {
        Pending row{};
        for (int h = 0; h < ages; ++h)
            for (int c = 0; c < classes; ++c)
                row.by_age[h][c] = k * (curve[h] * k + slope[h][c]);
        return row;
    }
};

// Only p <= 4 previous starts remain unresolved. Of the top u previous
// scores, u-p completed scores are guaranteed a place. The next p+1
// completed scores suffice to recover the cutoff and first excluded value.
struct Cut {
    Amount sum = 0;
    Amount minimum = scale;
    std::array<Amount, ages + 1> fringe{};
};

class History {
    using Tree = std::multiset<Amount, std::greater<Amount>>;
    Tree scores_;
    Tree::const_iterator first_out_ = scores_.end();
    int kept_ = 0;
    Amount sum_ = 0;

  public:
    void insert(Amount value) {
        // Insertion without a hint puts ties after all equivalent entries.
        const bool enters = first_out_ == scores_.end() || value > *first_out_;
        scores_.insert(value);
        if (enters) {
            --first_out_;
            sum_ += value - *first_out_;
        }
    }

    bool select(int keep, Cut& cut) noexcept {
        // The required count either stays fixed or rises by one.
        if (keep == kept_ + 1 && first_out_ != scores_.end()) {
            sum_ += *first_out_++;
            ++kept_;
        }
        if (keep != kept_)
            return false;
        cut.sum = sum_;
        if (keep)
            cut.minimum = *std::prev(first_out_);
        auto it = first_out_;
        for (auto& score : cut.fringe)
            score = it == scores_.end() ? absent : *it++;
        return true;
    }
};

// Keep descending order with five compare/exchanges. The extra sentinel
// allows a look ahead after all four pending scores have been consumed.
using Scores = std::array<Amount, ages + 1>;

void order(Amount& a, Amount& b) noexcept {
    if (a < b)
        std::swap(a, b);
}

struct Branch {
    Amount slope = 0;
    Amount full = absent;
    Amount partial = absent;
};

// For a fixed completion, the new score x can be excluded, carry weight
// 11, or carry the fractional weight v. The maximum over these three
// placements is exact. The last two intercepts depend on the completion.
struct Tail {
    const int u, v, p;
    const Amount curvature;
    Amount excluded = absent;
    std::array<Branch, 27> branches{};
    int count = 0;

    void add(Branch& branch, const Cut& cut, Scores& a) noexcept {
        order(a[0], a[1]);
        order(a[2], a[3]);
        order(a[0], a[2]);
        order(a[1], a[3]);
        order(a[1], a[2]);

        int x = 0, y = 0;
        Amount sum = cut.sum, last = cut.minimum;
        for (int j = 0; j < p; ++j) {
            const Amount value = a[x] > cut.fringe[y] ? a[x++] : cut.fringe[y++];
            sum += value;
            last = std::min(last, value);
        }
        const Amount next = std::max(a[x], cut.fringe[y]);
        const Amount total = 11 * sum;
        if (!v || next != absent)
            excluded = std::max(excluded, total + v * next);
        if (u)
            branch.full = std::max(branch.full, total - (11 - v) * last);
        if (v)
            branch.partial = std::max(branch.partial, total);
    }

    // Group the 81 shared completions by the three labels i..i+2.
    // Changing i-1 changes only the prior intercepts. The last label i+3
    // affects only the proposal, and its largest slope is always worst.
    void build(const Proposal& proposal, const std::array<Pending, ages + 1>& ring, int i,
               bool shared, const Cut& cut) noexcept {
        const bool joint = shared && p > 0;
        count = joint ? 27 : 1;
        for (int id = 0; id < count; ++id) {
            const int future[3] = {id / 9, id / 3 % 3, id % 3};
            auto& branch = branches[id];
            branch.slope = worst(proposal.slope[3]);
            for (int h = 0; h < 3; ++h)
                branch.slope += joint ? proposal.slope[h][future[h]] : worst(proposal.slope[h]);

            std::array<Scores, classes> rows;
            for (auto& row : rows)
                row.fill(absent);
            for (int r = 0; r < p; ++r) {
                // Prior start i-1-r has its first unresolved age r at i-1.
                const auto& prev = ring[(i - 1 - r) % (ages + 1)];
                Amount rest = prev.observed;
                for (int h = r + 1; h < ages; ++h)
                    rest += joint ? prev.by_age[h][future[h - r - 1]] : worst(prev.by_age[h]);
                if (joint) {
                    for (int c = 0; c < classes; ++c)
                        rows[c][r] = std::max(floor_cost, rest + prev.by_age[r][c]);
                } else {
                    rows[0][r] = std::max(floor_cost, rest + worst(prev.by_age[r]));
                }
            }
            for (int c = 0; c < (joint ? classes : 1); ++c)
                add(branch, cut, rows[c]);
        }
    }

    // An early exit is valid for feasibility probes only. Return the exact
    // maximum for the chosen level and its successor, including failed ones.
    Amount upper(Amount k, Amount stop = -absent) const noexcept {
        const Amount quadratic = curvature * k * k;
        Amount result = excluded;
        for (int j = 0; j < count; ++j) {
            const auto& b = branches[j];
            const Amount x = std::max(floor_cost, quadratic + b.slope * k);
            result = std::max({result, b.full + 11 * x, b.partial + v * x});
            if (result > stop)
                break;
        }
        return result;
    }
};

int run(const std::int64_t* base, const std::int64_t* target, const std::int32_t* truth, int n,
        bool shared, std::int32_t* chosen, double* health) {
    constexpr int width = ages * classes;
    History completed;
    std::array<Pending, ages + 1> ring{};
    for (int i = 0; i < n; ++i) {
        if (i >= 2) {
            const int c = truth[i - 2];
            if (c < 0 || c >= classes)
                return 2;
            for (int j = std::max(0, i - 5); j <= i - 2; ++j) {
                auto& row = ring[j % (ages + 1)];
                row.observed += row.by_age[i - 2 - j][c];
            }
        }
        auto& slot = ring[i % (ages + 1)];
        if (i >= 5)
            completed.insert(std::max(floor_cost, slot.observed));

        Proposal proposal{};
        if (!proposal.prepare(base + width * i, target + width * i))
            return 3;
        const int weight = 10 * (i + 1);
        Tail tail{weight / 11, weight % 11, std::min(i, ages), proposal.curvature};
        Cut cut{};
        if (!completed.select(tail.u - tail.p, cut))
            return 4;
        tail.build(proposal, ring, i, shared, cut);

        // Clipping the negative tail preserves feasibility at level zero.
        // The maximum of the convex branches has an interval sublevel set.
        const Amount budget = credit * weight;
        if (tail.upper(0, budget) > budget)
            return 4;
        int lo = 0, hi = levels;
        while (lo < hi) {
            const int mid = (lo + hi + 1) / 2;
            if (tail.upper(mid, budget) <= budget)
                lo = mid;
            else
                hi = mid - 1;
        }
        const Amount accepted = tail.upper(lo);
        const Amount successor = lo < levels ? tail.upper(lo + 1) : 0;
        if (accepted > budget || (lo < levels && successor <= budget))
            return 4;

        slot = proposal.accept(lo);
        chosen[i] = lo;
        const double units = static_cast<double>(scale * weight);
        health[2 * i] = static_cast<double>(accepted) / units;
        health[2 * i + 1] = lo < levels ? static_cast<double>(successor) / units : -1.0;
    }
    return 0;
}

} // namespace

// The caller provides n*4*3 ticks per endpoint, one label per outcome,
// n output levels and n pairs of tilt diagnostics. Only truth[0..n-3] can
// affect a decision. No output row is written until its checks pass.
extern "C" int tilt(const std::int64_t* base, const std::int64_t* target, const std::int32_t* truth,
                    int n, int shared, std::int32_t* levels, double* health) noexcept {
    if (!base || !target || !truth || !levels || !health || n < 1 || n > capacity ||
        (shared != 0 && shared != 1))
        return 1;
    try {
        return run(base, target, truth, n, shared != 0, levels, health);
    } catch (...) {
        // Tree allocation may fail. Never propagate exceptions across the C ABI.
        return 5;
    }
}
