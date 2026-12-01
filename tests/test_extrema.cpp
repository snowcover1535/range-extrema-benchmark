#include "extrema.hpp"

#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>

using extrema::Bar;
using extrema::Method;

void require(bool pass, const std::string& label) {
    if (!pass) {
        throw std::runtime_error(label);
    }
}

template <typename Call>
void require_invalid(Call call, const std::string& label) {
    try {
        call();
    } catch (const std::invalid_argument&) {
        return;
    }
    throw std::runtime_error(label);
}

void check(const std::vector<Bar>& bars, std::size_t w, const std::vector<Bar>& expected,
           const std::string& label) {
    extrema::validate_bars(bars);
    std::vector<Bar> actual(expected.size());
    for (Method method : {Method::scan, Method::deque, Method::block}) {
        const auto stats = extrema::calculate(method, bars, w, actual, true);
        require(actual == expected, label + " counted output, method "
                                    + std::to_string(static_cast<int>(method)));
        const auto timed_stats = extrema::calculate(method, bars, w, actual);
        require(actual == expected && timed_stats.comparisons == 0, label + " timed output");
        require(timed_stats.scratch_bytes == stats.scratch_bytes, label + " scratch bytes");
        if (method == Method::scan) {
            require(stats.comparisons == 2 * expected.size() * (w - 1), label + " comparisons");
        }
    }
}

int main() {
    try {
        const std::vector<Bar> bars{{5, 4}, {7, 5}, {6, 5}, {8, 3}, {10, 7}};
        check(bars, 3, {{7, 4}, {8, 3}, {10, 3}}, "hand example with partial block");
        check(bars, 1, bars, "W=1");
        check(bars, 5, {{10, 3}}, "W=N");
        check({{3, 3}, {3, 3}, {3, 3}, {3, 3}}, 2, {{3, 3}, {3, 3}, {3, 3}}, "ties");
        check({{8, 7}, {6, 5}, {4, 3}, {19, -8}, {2, 1}, {1, 0}}, 3,
              {{8, 3}, {19, -8}, {19, -8}, {19, -8}}, "jump on block boundary");
        const auto min = std::numeric_limits<std::int64_t>::min();
        const auto max = std::numeric_limits<std::int64_t>::max();
        check({{min, min}, {0, 0}, {max, max}}, 2, {{0, min}, {max, 0}}, "64-bit extremes");
        require_invalid([] { extrema::output_size(0, 1); }, "empty");
        require_invalid([] { extrema::output_size(5, 0); }, "W=0");
        require_invalid([] { extrema::output_size(5, 6); }, "W>N");
        require_invalid([] { extrema::validate_bars({{2, 3}}); }, "inverted prices");
        require_invalid([&] {
            std::vector<Bar> wrong(2);
            extrema::calculate(Method::scan, bars, 3, wrong);
        }, "wrong output size");
        require_invalid([] {
            std::vector<Bar> same{{1, 1}};
            extrema::calculate(Method::scan, same, 1, same);
        }, "input/output alias");
        std::cout << "PASS 6 hand-derived cases and 6 invalid-input checks\n";

        std::mt19937_64 rng(42);
        std::size_t cases = 0;
        for (std::size_t n = 1; n <= 64; ++n) {
            for (const auto mode : {0, 1, 2}) {
                std::vector<Bar> input(n);
                for (std::size_t i = 0; i < n; ++i) {
                    auto value = static_cast<std::int64_t>(rng() % 31) - 15;
                    if (mode == 1) {
                        value = static_cast<std::int64_t>(i);
                    }
                    if (mode == 2) {
                        value = -static_cast<std::int64_t>(i);
                    }
                    input[i] = {value + static_cast<std::int64_t>(rng() % 5), value};
                }
                for (std::size_t w = 1; w <= n; ++w) {
                    std::vector<Bar> reference(n - w + 1);
                    extrema::calculate(Method::scan, input, w, reference);
                    check(input, w, reference, "N=" + std::to_string(n) + ", W=" + std::to_string(w));
                    ++cases;
                }
            }
        }
        std::cout << "PASS " << cases << " differential cases across all methods and both build paths\n";
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return 1;
    }
}
