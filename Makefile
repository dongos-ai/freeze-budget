CXX ?= g++
CXXFLAGS := -std=c++20 -O3 -DNDEBUG -Wall -Wextra -Werror -pedantic
.PHONY: all test demo
all: build/grid build/slots.so build/forest.so build/channel.so build/reserve.so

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
build/reserve.so: src/reserve.cpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
test: all
	python -m unittest discover -s tests -v
demo: all
	python demo.py
