// A deliberately narrow numeric inference kernel for the five forecasting models.
// The Python exporter checks the sklearn schema. No pickle, callbacks or model I/O.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using Triple = std::array<double, 3>;
constexpr int features = 28, heads = 5, steps = 75, trees = heads * steps * 3;
constexpr int outputs = 8;   // 3 intermediate and 5 final probability vectors
constexpr int snapshots = 5; // times for 10, 25, 50, 75 and the whole bundle
enum Mode { atomic, current_first, progressive };

struct Node {
    double value; // a split threshold, or the additive value of a leaf
    int feature, left, right;
};

int integer(double x, int a, int b) {
    if (!std::isfinite(x) || x < a || x > b || x != std::trunc(x))
        throw std::invalid_argument("out of range forest index");
    return static_cast<int>(x);
}

// Children have larger offsets and are in the same tree. These checks also
// preclude cycles. Rows have [value, feature (-1 for a leaf), left, right].
struct Forest {
    std::vector<Node> data;
    std::array<int, trees> starts;
    std::array<Triple, heads> base;
    Forest(const double* nodes, int n, const int* roots, const double* intercepts) {
        if (!nodes || !roots || !intercepts || n < trees || n > 500000 || roots[0] != 0)
            throw std::invalid_argument("invalid model");
        data.reserve(n);
        for (int h = 0; h < heads; ++h)
            for (int c = 0; c < 3; ++c) {
                double b = intercepts[3 * h + c];
                if (!std::isfinite(b) || std::abs(b) > 1e6)
                    throw std::invalid_argument("invalid base");
                base[h][c] = b;
            }
        for (int r = 0; r < trees; ++r) {
            int stop = r + 1 < trees ? roots[r + 1] : n;
            if (roots[r] < 0 || stop <= roots[r] || stop > n)
                throw std::invalid_argument("invalid root");
            starts[r] = roots[r];
            for (int j = roots[r]; j < stop; ++j) {
                const double* src = nodes + 4 * j;
                int f = integer(src[1], -1, features - 1);
                if (!std::isfinite(src[0]) || (f < 0 && std::abs(src[0]) > 1e6))
                    throw std::invalid_argument("invalid node");
                int left = f < 0 ? 0 : integer(src[2], j + 1, stop - 1);
                int right = f < 0 ? 0 : integer(src[3], j + 1, stop - 1);
                data.push_back({src[0], f, left, right});
            }
        }
    }

    double tree(int r, const float* row) const {
        auto at = starts[r];
        for (;;) {
            const auto& v = data[at];
            if (v.feature < 0)
                return v.value;
            at = row[v.feature] <= v.value ? v.left : v.right;
        }
    }

    static void save(const Triple& score, double* out) {
        double top = *std::max_element(score.begin(), score.end());
        double total = 0;
        for (int j = 0; j < 3; ++j) {
            out[j] = std::exp(score[j] - top);
            total += out[j];
        }
        for (int j = 0; j < 3; ++j)
            out[j] /= total;
    }

    template <Mode mode> void request(const float* row, double* out, std::int64_t* times) const {
        const auto start = Clock::now();
        auto mark = [&](int index) {
            times[index] =
                std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
        };
        for (int h = 0; h < heads; ++h) {
            auto score = base[h];
            for (int i = 0; i < steps; ++i) {
                const int offset = 3 * (h * steps + i);
                for (int j = 0; j < 3; ++j)
                    score[j] += tree(offset + j, row);
                if constexpr (mode == progressive) {
                    if (h == 0 && (i == 9 || i == 24 || i == 49)) {
                        int stage = i == 9 ? 0 : i == 24 ? 1 : 2;
                        save(score, out + 3 * stage);
                        mark(stage);
                    }
                }
            }
            save(score, out + 3 * (3 + h));
            if constexpr (mode != atomic) {
                if (h == 0)
                    mark(3);
            }
        }
        mark(4);
        if constexpr (mode == atomic)
            times[3] = times[4];
    }

    template <Mode mode> void run(const float* x, int n, double* out, std::int64_t* times) const {
        for (int i = 0; i < n; ++i)
            request<mode>(x + features * i, out + 3 * outputs * i, times + snapshots * i);
    }
};
} // namespace

extern "C" void* create_forest(const double* nodes, int n, const int* roots,
                               const double* biases) noexcept {
    try {
        return new Forest(nodes, n, roots, biases);
    } catch (...) {
        return nullptr;
    }
}
extern "C" void free_forest(void* h) noexcept {
    delete static_cast<Forest*>(h);
}
extern "C" int score_forest(const void* h, const float* x, int n, int mode, double* out,
                            std::int64_t* times) noexcept {
    if (!h || !x || !out || !times || n < 1 || n > 1000000)
        return 1;
    const Forest& model = *static_cast<const Forest*>(h);
    switch (mode) {
    case atomic:
        model.run<atomic>(x, n, out, times);
        break;
    case current_first:
        model.run<current_first>(x, n, out, times);
        break;
    case progressive:
        model.run<progressive>(x, n, out, times);
        break;
    default:
        return 1;
    }
    return 0;
}
