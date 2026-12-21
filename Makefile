CXX ?= g++
CXXFLAGS := -std=c++20 -O3 -DNDEBUG -Wall -Wextra -Werror -pedantic
.PHONY: all test test-reserve bench-reserve test-ticket bench-ticket test-late demo
all: build/grid build/slots.so build/forest.so build/channel.so build/reserve.so build/tilt.so build/ticket.so build/late.so

build:
	mkdir -p $@
build/grid: src/grid.cpp | build
	$(CXX) $(CXXFLAGS) $< -o $@
build/slots.so: src/slots.cpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
build/forest.so: src/forest.cpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
build/channel.so: src/channel.cpp src/forest.cpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared -pthread $< -o $@
build/reserve.so: src/reserve.cpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
build/tilt.so: src/tilt.cpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@

build/ticket.so: src/ticket.cpp src/ticket.hpp src/ticket_curve.hpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
build/test_ticket: tests/test_ticket_native.cpp src/ticket.cpp src/ticket.hpp src/ticket_curve.hpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) -Isrc $< src/ticket.cpp -o $@
build/bench_ticket: scripts/bench_ticket.cpp src/ticket.cpp src/ticket.hpp src/ticket_curve.hpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) -Isrc $< src/ticket.cpp -o $@

build/late.so: src/late.cpp src/late.hpp src/reserve.hpp src/ticket_curve.hpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
build/test_late: tests/test_late_native.cpp src/late.hpp src/late.cpp src/ticket.cpp src/reserve.hpp src/ticket.hpp src/ticket_curve.hpp | build
	$(CXX) $(CXXFLAGS) -Isrc $< src/late.cpp src/ticket.cpp -o $@
build/late_example: examples/late_settlement.cpp src/late.hpp src/late.cpp src/ticket.cpp src/reserve.hpp src/ticket.hpp src/ticket_curve.hpp | build
	$(CXX) $(CXXFLAGS) $< src/late.cpp src/ticket.cpp -o $@
test-late: build/test_late build/late_example build/late.so build/ticket.so
	./build/test_late
	./build/late_example

build/test_reserve: tests/reserve_stream.cpp src/reserve.cpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) $< src/reserve.cpp -o $@
build/reserve_example: examples/reserve_stream.cpp src/reserve.cpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) $< src/reserve.cpp -o $@
build/bench_reserve: scripts/bench_reserve.cpp src/reserve.cpp src/reserve.hpp | build
	$(CXX) $(CXXFLAGS) $< src/reserve.cpp -o $@
build/reserve.txt: scripts/export_reserve.py verify_reserve.py results/reserve/reserve.json \
		results/reserve/reserve_days.csv results/reserve/reserve_paths.csv \
		$(wildcard results/reserve/certificates/*.json.gz) | build
	python -B -S -m scripts.export_reserve $@

test-reserve: build/test_reserve build/reserve_example build/bench_reserve build/reserve.txt
	./build/test_reserve
	./build/reserve_example
	./build/bench_reserve build/reserve.txt --check

bench-reserve: build/bench_reserve build/reserve.txt
	./build/bench_reserve build/reserve.txt 20

build/ticket.txt: scripts/export_ticket.py scripts/ticket_prices.py $(wildcard results/ticket/*/coverage_tilt.csv) \
		$(wildcard results/ticket/*/tapes/*.npz) | build
	python -B -S -m scripts.export_ticket $@
test-ticket: build/test_ticket build/bench_ticket build/ticket.txt
	./build/test_ticket
	./build/bench_ticket build/ticket.txt --check
bench-ticket: build/bench_ticket build/ticket.txt
	./build/bench_ticket build/ticket.txt 20

test: all test-reserve test-ticket test-late
	python -m unittest discover -s tests -v
demo: all
	python demo.py
