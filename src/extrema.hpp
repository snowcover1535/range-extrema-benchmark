#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace extrema {

struct Bar {
    std::int64_t high;
    std::int64_t low;
};

inline bool operator==(const Bar& left, const Bar& right) {
    return left.high == right.high && left.low == right.low;
}

enum class Method { scan, deque, block };

struct Stats {
    std::size_t scratch_bytes = 0;
    std::uint64_t comparisons = 0;
    std::uint64_t expired = 0;
    std::uint64_t dominated = 0;
};

std::size_t output_size(std::size_t input_count, std::size_t window);
void validate_bars(const std::vector<Bar>& input);

// Validate prices separately before timing. The output is preallocated by the caller.
Stats calculate(Method method, const std::vector<Bar>& input, std::size_t window,
                std::vector<Bar>& output, bool count_operations = false);

}  // namespace extrema
