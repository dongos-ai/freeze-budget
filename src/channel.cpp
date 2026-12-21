// Linux-only integration bench. Reuse the exact kernel in its own translation unit.
#include "forest.cpp"
#include <cerrno>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>

namespace {
using ns = std::chrono::nanoseconds;
using Stamp = std::int64_t;
struct Packet {
    int id;
    std::array<double, 15> forecasts;
};
struct Link {
    int fd[2]{-1, -1};
    Link() {
        if (::socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, fd) != 0)
            throw std::runtime_error("socketpair");
    }
    ~Link() {
        for (auto f : fd)
            ::close(f);
    }
};
} // namespace

// Each offset is relative to that row's scheduled availability. An expired
// request may be explicitly skipped in coalescing mode (all offsets -1).
extern "C" int publish_trace(const void* h, const float* x, int n, Stamp period, Stamp deadline,
                             Stamp pause, int skip, Stamp* offsets, double* received) noexcept {
    if (!h || !x || !offsets || !received || n <= 0 || n > 1000000 || period < 1000 ||
        period > 1000000000 || deadline < 1 || deadline > period || pause < 0 ||
        pause > 5000000000LL || (skip != 0 && skip != 1))
        return 1;
    try {
        const auto& model = *static_cast<const Forest*>(h);
        Link link;
        int receiver_error = 0;
        std::fill_n(offsets, n * 3, Stamp{-1});
        const auto epoch = Clock::now() + ns(2000000);
        auto offset = [&](int i) {
            return std::chrono::duration_cast<ns>(Clock::now() - epoch).count() - period * i;
        };
        std::thread reader([&] {
            int prev = -1;
            for (;;) {
                Packet packet{};
                ssize_t count = ::recv(link.fd[1], &packet, sizeof(packet), 0);
                if (count == 0)
                    break;
                if (count < 0 && errno == EINTR)
                    continue;
                if (count != static_cast<ssize_t>(sizeof(packet)) || packet.id <= prev ||
                    packet.id >= n) {
                    receiver_error = 2;
                    ::shutdown(link.fd[1], SHUT_RDWR);
                    break;
                }
                prev = packet.id;
                const auto when = offset(prev);
                std::copy(packet.forecasts.begin(), packet.forecasts.end(), received + 15 * prev);
                offsets[3 * prev + 2] = when;
            }
        });
        int rc = 0;
        try {
            for (int i = 0; i < n; ++i) {
                const auto at = epoch + ns(i * period);
                // Absolute open-loop releases. Sleep during long idle periods,
                // then spin briefly to avoid imposing one OS wakeup per tick.
                if (at - Clock::now() > ns(200000))
                    std::this_thread::sleep_until(at - ns(100000));
                while (Clock::now() < at) {
                }
                if (pause && i % 400 == 200)
                    std::this_thread::sleep_for(ns(pause));
                Stamp start = offset(i);
                if (skip && start > deadline)
                    continue;
                std::array<double, 3 * outputs> probs{};
                std::array<Stamp, snapshots> stages{};
                model.request<atomic>(x + features * i, probs.data(), stages.data());
                Packet packet{};
                packet.id = i;
                std::copy_n(probs.begin() + 9, 15, packet.forecasts.begin());
                offsets[3 * i] = start;
                offsets[3 * i + 1] = offset(i);
                ssize_t count;
                do {
                    count = ::send(link.fd[0], &packet, sizeof(packet), MSG_NOSIGNAL);
                } while (count < 0 && errno == EINTR);
                if (count != static_cast<ssize_t>(sizeof(packet))) {
                    rc = 3;
                    break;
                }
            }
        } catch (...) {
            rc = 4;
        }
        ::shutdown(link.fd[0], SHUT_WR);
        reader.join();
        return rc ? rc : receiver_error;
    } catch (...) {
        return 5;
    }
}
