CXX = g++
CXXFLAGS = -std=c++17 -O2 -Wall -Wextra -Wpedantic
CPPFLAGS = -Isrc
PYTHON = python3

.PHONY: all test sanitize smoke benchmark charts
all: build/benchmark build/test_extrema

build:
	mkdir -p build

build/benchmark: src/benchmark.cpp src/extrema.cpp src/extrema.hpp | build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) src/benchmark.cpp src/extrema.cpp -o $@

build/test_extrema: tests/test_extrema.cpp src/extrema.cpp src/extrema.hpp | build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) tests/test_extrema.cpp src/extrema.cpp -o $@

test: build/test_extrema
	./build/test_extrema

sanitize: | build
	$(CXX) $(CPPFLAGS) -std=c++17 -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined tests/test_extrema.cpp src/extrema.cpp -o build/test_extrema_sanitized
	./build/test_extrema_sanitized

smoke: build/benchmark
	$(PYTHON) scripts/run_experiment.py --profile smoke --output build/smoke
	$(PYTHON) scripts/plot_results.py --profile smoke --results build/smoke

benchmark: build/benchmark
	$(PYTHON) scripts/run_experiment.py --profile full --output results

charts:
	$(PYTHON) scripts/plot_results.py --profile full --results results
