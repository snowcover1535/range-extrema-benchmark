#include "extrema.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string_view>

namespace {

enum class Pattern { walk, flat, shock };

Pattern parse_pattern(std::string_view value) {
    if (value == "walk") return Pattern::walk;
    if (value == "flat") return Pattern::flat;
    if (value == "shock") return Pattern::shock;
    throw std::invalid_argument("pattern must be walk, flat, or shock");
}

extrema::Method parse_method(std::string_view value) {
    if (value == "scan") return extrema::Method::scan;
    if (value == "deque") return extrema::Method::deque;
    if (value == "block") return extrema::Method::block;
    throw std::invalid_argument("method must be scan, deque, or block");
}

template <typename Int>
Int parse_uint(std::string_view value) {
    Int result = 0;
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, result);
    if (parsed.ec != std::errc{} || parsed.ptr != end) {
        throw std::invalid_argument("N, W, and SEED must be unsigned integers");
    }
    return result;
}

std::vector<extrema::Bar> generate(std::size_t n, Pattern pattern, std::uint64_t seed) {
    std::vector<extrema::Bar> result(n);
    std::mt19937_64 rng(seed);
    std::int64_t price = 1'000'000;
    for (std::size_t i = 0; i < n; ++i) {
        switch (pattern) {
            case Pattern::walk: {
                const auto step = static_cast<std::int64_t>(rng() % 41) - 20;
                price = std::clamp<std::int64_t>(price + step, 1'000, 2'000'000);
                const auto up = static_cast<std::int64_t>(rng() % 12) + 1;
                const auto down = static_cast<std::int64_t>(rng() % 12) + 1;
                result[i] = {price + up, price - down};
                break;
            }
            case Pattern::flat:
                result[i] = {1'000'004, 999'996};
                break;
            case Pattern::shock:
                price = 1'000'000 - 20 * static_cast<std::int64_t>(i % 127);
                result[i] = {price + 4, price - 4};
                break;
        }
    }
    return result;
}

// Stable 64-bit rolling checksum on two price words per bar.
std::uint64_t checksum(const std::vector<extrema::Bar>& bars) {
    std::uint64_t hash = 14695981039346656037ULL;
    constexpr std::uint64_t prime = 1099511628211ULL;
    for (const auto& bar : bars) {
        hash = (hash ^ static_cast<std::uint64_t>(bar.high)) * prime;
        hash = (hash ^ static_cast<std::uint64_t>(bar.low)) * prime;
    }
    return hash;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 7) {
        std::cerr << "Usage: benchmark METHOD N W PATTERN SEED {time|count}\n";
        return 2;
    }
    try {
        const auto method = parse_method(argv[1]);
        const auto n = parse_uint<std::size_t>(argv[2]);
        const auto w = parse_uint<std::size_t>(argv[3]);
        const auto pattern = parse_pattern(argv[4]);
        const auto seed = parse_uint<std::uint64_t>(argv[5]);
        const std::string_view mode(argv[6]);
        if (mode != "time" && mode != "count") {
            throw std::invalid_argument("mode must be time or count");
        }
        const auto q = extrema::output_size(n, w);
        const auto input = generate(n, pattern, seed);
        extrema::validate_bars(input);
        std::vector<extrema::Bar> output(q);

        const auto start = std::chrono::steady_clock::now();
        const auto stats = extrema::calculate(method, input, w, output, mode == "count");
        const auto duration = std::chrono::steady_clock::now() - start;
        const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(duration).count();

        std::cout << "{\"elapsed_ns\":" << ns
                  << ",\"scratch_bytes\":" << stats.scratch_bytes
                  << ",\"comparisons\":" << stats.comparisons
                  << ",\"expired\":" << stats.expired
                  << ",\"dominated\":" << stats.dominated
                  << ",\"q\":" << q
                  << ",\"input_checksum\":\"" << std::hex << std::setw(16) << std::setfill('0')
                  << checksum(input) << "\",\"output_checksum\":\"" << std::setw(16)
                  << checksum(output) << "\"}\n";
    } catch (const std::bad_alloc&) {
        std::cerr << "allocation failed\n";
        return 3;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
