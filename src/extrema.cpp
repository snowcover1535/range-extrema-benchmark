#include "extrema.hpp"

#include <algorithm>
#include <stdexcept>

namespace extrema {
namespace {

template <bool Count>
Bar combine(Bar left, Bar right, Stats& stats) {
    if constexpr (Count) {
        stats.comparisons += 2;
    }
    return {std::max(left.high, right.high), std::min(left.low, right.low)};
}

template <bool Count>
Stats scan(const std::vector<Bar>& input, std::size_t window, std::vector<Bar>& output) {
    Stats stats;
    for (std::size_t start = 0; start < output.size(); ++start) {
        auto result = input[start];
        for (auto i = start + 1; i < start + window; ++i) {
            result = combine<Count>(result, input[i], stats);
        }
        output[start] = result;
    }
    return stats;
}

class IndexRing {
public:
    explicit IndexRing(std::size_t capacity) : indices_(capacity) {}

    bool empty() const { return size_ == 0; }
    std::size_t front() const { return indices_[head_]; }
    std::size_t back() const { return indices_[wrap(head_ + size_ - 1)]; }
    std::size_t bytes() const { return indices_.capacity() * sizeof(std::size_t); }

    void pop_front() {
        head_ = wrap(head_ + 1);
        --size_;
    }

    void pop_back() { --size_; }

    void push_back(std::size_t value) {
        indices_[wrap(head_ + size_)] = value;
        ++size_;
    }

private:
    std::size_t wrap(std::size_t i) const {
        return i < indices_.size() ? i : i - indices_.size();
    }

    std::vector<std::size_t> indices_;
    std::size_t head_ = 0;
    std::size_t size_ = 0;
};

template <bool Count, bool High>
void insert_candidate(IndexRing& candidates, const std::vector<Bar>& input,
                      std::size_t i, std::size_t window, Stats& stats) {
    if (i >= window && !candidates.empty() && candidates.front() <= i - window) {
        candidates.pop_front();
        if constexpr (Count) {
            ++stats.expired;
        }
    }
    while (!candidates.empty()) {
        const auto previous = input[candidates.back()];
        const auto current = input[i];
        if constexpr (Count) {
            ++stats.comparisons;
        }
        const bool dominated = High ? previous.high <= current.high
                                    : previous.low >= current.low;
        if (!dominated) {
            break;
        }
        candidates.pop_back();
        if constexpr (Count) {
            ++stats.dominated;
        }
    }
    candidates.push_back(i);
}

template <bool Count>
Stats deque(const std::vector<Bar>& input, std::size_t window, std::vector<Bar>& output) {
    Stats stats;
    IndexRing highs(window);
    IndexRing lows(window);
    stats.scratch_bytes = highs.bytes() + lows.bytes();

    for (std::size_t i = 0; i < input.size(); ++i) {
        insert_candidate<Count, true>(highs, input, i, window, stats);
        insert_candidate<Count, false>(lows, input, i, window, stats);
        if (i >= window - 1) {
            output[i - (window - 1)] = {input[highs.front()].high, input[lows.front()].low};
        }
    }
    return stats;
}

template <bool Count>
Stats block(const std::vector<Bar>& input, std::size_t window, std::vector<Bar>& output) {
    Stats stats;
    std::vector<Bar> suffix(window);
    stats.scratch_bytes = suffix.capacity() * sizeof(Bar);

    for (std::size_t base = 0; base < input.size();) {
        const auto length = std::min(window, input.size() - base);
        auto prefix = input[base];
        for (std::size_t offset = 0; offset < length; ++offset) {
            if (offset != 0) {
                prefix = combine<Count>(prefix, input[base + offset], stats);
            }
            if (offset == window - 1) {
                output[base] = prefix;
            } else if (base != 0) {
                // The previous block is full. Its suffix starts one position after
                // the current prefix's end offset.
                output[base - (window - 1) + offset] =
                    combine<Count>(suffix[offset + 1], prefix, stats);
            }
        }
        if (base + length < input.size()) {
            suffix[length - 1] = input[base + length - 1];
            for (auto offset = length - 1; offset > 0; --offset) {
                suffix[offset - 1] =
                    combine<Count>(input[base + offset - 1], suffix[offset], stats);
            }
        }
        base += length;
    }
    return stats;
}

template <bool Count>
Stats dispatch(Method method, const std::vector<Bar>& input, std::size_t window,
               std::vector<Bar>& output) {
    switch (method) {
        case Method::scan: return scan<Count>(input, window, output);
        case Method::deque: return deque<Count>(input, window, output);
        case Method::block: return block<Count>(input, window, output);
    }
    throw std::invalid_argument("unknown method");
}

}  // namespace

std::size_t output_size(std::size_t input_count, std::size_t window) {
    if (window == 0 || window > input_count) {
        throw std::invalid_argument("require 1 <= W <= N");
    }
    return input_count - window + 1;
}

void validate_bars(const std::vector<Bar>& input) {
    for (const auto& bar : input) {
        if (bar.high < bar.low) {
            throw std::invalid_argument("each bar requires high >= low");
        }
    }
}

Stats calculate(Method method, const std::vector<Bar>& input, std::size_t window,
                std::vector<Bar>& output, bool count_operations) {
    if (output.size() != output_size(input.size(), window) || &input == &output) {
        throw std::invalid_argument("output must be distinct and have N-W+1 entries");
    }
    if (count_operations) {
        return dispatch<true>(method, input, window, output);
    }
    return dispatch<false>(method, input, window, output);
}

}  // namespace extrema
