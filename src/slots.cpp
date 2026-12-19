// Exact number of equal, separated outages on the integer grid.
// All costs are signed integers. Counts at a penalty form a closed integer interval.
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <limits>
#include <stdexcept>
#include <vector>

namespace {
using i64 = std::int64_t;
using u8 = std::uint8_t;
constexpr i64 limit = 1'000'000'000;
constexpr i64 neg_inf = -(i64{1} << 61);
struct End {
    i64 score;
    int count;
};

void validate(const i64* w, const u8* ok, int n, int gap, int k) {
    if (!w || !ok || n < 1 || n > 3'000'000 || gap <= 0 || gap > n + 1 || k < 0 || k > n)
        throw std::invalid_argument("bad shape");
    int available = 0, next = 0;
    for (int i = 0; i < n; ++i) {
        if (w[i] < -limit || w[i] > limit || ok[i] > 1)
            throw std::invalid_argument("bad cost");
        if (i >= next && ok[i]) {
            ++available;
            next = i + gap;
        }
    }
    if (k > available)
        throw std::invalid_argument("infeasible");
}

// Slow, independent cardinality recurrence. O(n*k) time and O(n) memory.
i64 cardinality(const i64* w, const u8* ok, int n, int gap, int k) {
    std::vector<i64> prev(n + 1), cur(n + 1);
    for (int c = 1; c <= k; ++c) {
        cur[0] = neg_inf;
        for (int i = 0; i < n; ++i) {
            i64 take = prev[std::max(0, i + 1 - gap)];
            cur[i + 1] = ok[i] && take != neg_inf ? std::max(cur[i], take + w[i]) : cur[i];
        }
        std::swap(prev, cur);
    }
    return prev[n];
}

// The chosen cardinality decreases monotonically with the per-interval tax.
// At ties prefer more intervals. Only a gap-sized history is needed for pricing.
End priced(const i64* w, const u8* ok, int n, int gap, i64 tax, std::vector<End>& ring) {
    End best{0, 0};
    int cursor = 0;
    std::fill(ring.begin(), ring.end(), best);
    for (int i = 0; i < n; ++i) {
        End old = ring[cursor];
        i64 candidate = old.score + w[i] - tax;
        if (ok[i] &&
            (candidate > best.score || (candidate == best.score && old.count + 1 > best.count)))
            best = {candidate, old.count + 1};
        ring[cursor] = best;
        if (++cursor == gap)
            cursor = 0;
    }
    return best;
}

i64 exact(const i64* w, const u8* ok, int n, int gap, int k, int* witness, i64* certificate) {
    if (k == 0) {
        certificate[0] = limit;
        certificate[1] = 0;
        certificate[2] = 0;
        return 0;
    }
    // Marginal value can be more negative than -max|w| when k forces a rearrangement.
    const auto range = std::minmax_element(w, w + n);
    i64 lo = std::min<i64>(*range.first, 0), hi = *range.second + 1;
    std::vector<End> ring(gap);
    int passes = 0;
    auto quote = [&](i64 p) {
        ++passes;
        return priced(w, ok, n, gap, p, ring);
    };
    if (quote(lo).count < k) {
        lo = std::max(-(2 * static_cast<i64>(n) * limit + 1),
                      -std::numeric_limits<i64>::max() / (n + 1) + limit);
        if (quote(lo).count < k)
            throw std::overflow_error("unsafe dual range");
    }
    while (lo + 1 < hi) {
        i64 mid = lo + (hi - lo) / 2;
        if (quote(mid).count >= k)
            lo = mid;
        else
            hi = mid;
    }
    // lo = kth marginal. Rebuild all optimal count ranges at that one tax.
    std::vector<i64> v(n + 1);
    std::vector<int> least(n + 1), most(n + 1);
    for (int i = 0; i < n; ++i) {
        int j = std::max(0, i + 1 - gap);
        i64 take = ok[i] ? v[j] + w[i] - lo : neg_inf;
        v[i + 1] = std::max(v[i], take);
        least[i + 1] = take > v[i]   ? least[j] + 1
                       : take < v[i] ? least[i]
                                     : std::min(least[i], least[j] + 1);
        most[i + 1] = take > v[i]   ? most[j] + 1
                      : take < v[i] ? most[i]
                                    : std::max(most[i], most[j] + 1);
    }
    int c = k;
    i64 sum = 0;
    for (int i = n - 1; c > 0;) {
        if (i < 0)
            throw std::logic_error("bad trace");
        if (v[i] == v[i + 1] && least[i] <= c && c <= most[i]) {
            --i;
            continue;
        }
        int j = std::max(0, i + 1 - gap);
        if (!ok[i] || v[i + 1] != v[j] + w[i] - lo || least[j] > c - 1 || c - 1 > most[j])
            throw std::logic_error("incompatible trace");
        sum += w[i];
        witness[--c] = i;
        i = j - 1;
    }
    if (sum != v[n] + k * lo)
        throw std::logic_error("nonzero primal-dual gap");
    certificate[0] = lo;
    certificate[1] = v[n];
    certificate[2] = passes;
    return sum;
}
} // namespace
extern "C" int solve_slots(const i64* w, const u8* ok, int n, int gap, int k, int* path,
                           i64* result, int method) noexcept {
    try {
        if (!result || !path || (method != 0 && method != 1))
            return 1;
        validate(w, ok, n, gap, k);
        result[0] =
            method == 0 ? exact(w, ok, n, gap, k, path, result + 1) : cardinality(w, ok, n, gap, k);
        return 0;
    } catch (const std::invalid_argument&) {
        return 1;
    } catch (...) {
        return 2;
    }
}
