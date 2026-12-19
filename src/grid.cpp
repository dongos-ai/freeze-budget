// Resample one normalized Deribit quote tape on a half-second receipt clock.
// Input is decompressed CSV on stdin. Rows at exactly t belong to [t, t+dt).
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
using i64 = std::int64_t;

namespace {
constexpr std::string_view header =
    "exchange,symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount";
constexpr i64 dt = 500'000;
struct Quote {
    i64 at = -1;
    double ask_size = 0, ask = 0, bid = 0, bid_size = 0;
};

template <typename T> T number(std::string_view str) {
    T out{};
    auto [end, code] = std::from_chars(str.data(), str.data() + str.size(), out);
    if (code != std::errc{} || end != str.data() + str.size() || !std::isfinite(out) || out <= 0)
        throw std::runtime_error("invalid numeric field");
    return out;
}
std::string_view pop(std::string_view& line) {
    auto end = line.find(',');
    if (end == std::string_view::npos)
        throw std::runtime_error("truncated CSV");
    auto field = line.substr(0, end);
    line.remove_prefix(end + 1);
    return field;
}
std::string_view clean(std::string_view s) {
    if (!s.empty() && s.back() == '\r')
        s.remove_suffix(1);
    return s;
}
struct Grid {
    std::string_view symbol = "BTC-PERPETUAL";
    Quote last;
    i64 count = 0;
    double travel = 0;
    i64 index = 0, backward = 0, ties = 0, gaps = 0, prev_ex = -1, max_gap = 0;
    void emit(i64 t) {
        const std::array<double, 7> row = {last.ask_size,
                                           last.ask,
                                           last.bid,
                                           last.bid_size,
                                           last.at < 0 ? -1.0 : static_cast<double>(t - last.at),
                                           static_cast<double>(count),
                                           travel};
        std::cout.write(reinterpret_cast<const char*>(row.data()), sizeof(row));
        count = 0;
        travel = 0;
    }
    void update(std::string_view row, i64 t0, i64 t1, i64& edge) {
        if (pop(row) != "deribit" || pop(row) != symbol)
            throw std::runtime_error("unexpected exchange or product");
        const auto ex = number<i64>(pop(row));
        Quote q;
        q.at = number<i64>(pop(row));
        q.ask_size = number<double>(pop(row));
        q.ask = number<double>(pop(row));
        q.bid = number<double>(pop(row));
        q.bid_size = number<double>(row);
        if (q.ask <= q.bid)
            throw std::runtime_error("locked or crossed quote");
        if (q.at < t0 || q.at >= t1 || q.at < last.at)
            throw std::runtime_error("receipt outside day or out of order");
        while (edge <= q.at) {
            emit(edge);
            edge += dt;
        }
        if (last.at >= 0) {
            ties += q.at == last.at;
            gaps += q.at - last.at > 30'000'000;
            max_gap = std::max(max_gap, q.at - last.at);
            travel += std::abs((q.ask + q.bid) - (last.ask + last.bid)) / 2;
        }
        backward += ex < prev_ex;
        prev_ex = ex;
        last = q;
        count++;
        index++;
    }
};
} // namespace
int main(int argc, char** argv) {
    std::ios_base::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Grid grid;
    try {
        if (argc != 3 && argc != 4)
            throw std::runtime_error("usage: grid day_start_us bins [contract]");
        if (argc == 4)
            grid.symbol = argv[3];
        if (grid.symbol != "BTC-PERPETUAL" && grid.symbol != "ETH-PERPETUAL")
            throw std::runtime_error("unexpected contract");
        const auto start = number<i64>(argv[1]), bins = number<i64>(argv[2]);
        if (bins > 172800 || start > std::numeric_limits<i64>::max() - (bins + 1) * dt)
            throw std::runtime_error("invalid grid");
        const i64 finish = start + dt * bins;
        i64 edge = start + dt;
        std::string line;
        if (!std::getline(std::cin, line) || clean(line) != header)
            throw std::runtime_error("unexpected CSV header");
        while (std::getline(std::cin, line))
            grid.update(clean(line), start, finish, edge);
        if (!std::cin.eof() || grid.index == 0)
            throw std::runtime_error("short input");
        while (edge <= finish) {
            grid.emit(edge);
            edge += dt;
        }
        if (!std::cout)
            throw std::runtime_error("short write");
        std::cerr << grid.index << " " << grid.ties << " " << grid.backward << " " << grid.gaps
                  << " " << grid.max_gap << "\n";
    } catch (const std::exception& err) {
        std::cerr << "quote " << grid.index + 1 << ": " << err.what() << "\n";
        return 1;
    }
}
