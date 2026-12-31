# Makefile — Cross-compile rooster_detect for RISC-V (LicheeRV Nano)
#
# Prerequisites:
#   1. musl.cc toolchain extracted to MUSL_TOOLCHAIN
#   2. TFLite Micro built for RISC-V (see README.md step 2)
#
# Usage:
#   make MUSL_TOOLCHAIN=/path/to/riscv64-linux-musl-cross TFLM_BUILD=/path/to/tflm-build TFLM_SRC=/path/to/tflite-micro

MUSL_TOOLCHAIN ?= /tmp/riscv64-linux-musl-cross
TFLM_BUILD     ?= /tmp/tflm-riscv-build
TFLM_SRC       ?= /tmp/tflite-micro

CXX      = $(MUSL_TOOLCHAIN)/bin/riscv64-linux-musl-g++
STRIP    = $(MUSL_TOOLCHAIN)/bin/riscv64-linux-musl-strip

CXXFLAGS = -std=c++17 -O2 -march=rv64gc -mabi=lp64d \
           -DNDEBUG -DTF_LITE_STATIC_MEMORY \
           -I$(TFLM_SRC) \
           -I$(TFLM_BUILD)/genfiles \
           -I$(TFLM_SRC)/tensorflow/lite/micro/tools/make/downloads/flatbuffers/include \
           -I$(TFLM_SRC)/tensorflow/lite/micro/tools/make/downloads/gemmlowp

LDFLAGS  = -static -no-pie -Wl,-z,notext \
           -L$(TFLM_BUILD) \
           -ltflm_micro -latomic -lstdc++ -lm

TARGET = rooster_detect

all: $(TARGET)

$(TARGET): rooster_detect.cc
	$(CXX) $(CXXFLAGS) -o $@ $< $(LDFLAGS)
	$(STRIP) $@
	@ls -lh $@
	@file $@

clean:
	rm -f $(TARGET)

.PHONY: all clean
