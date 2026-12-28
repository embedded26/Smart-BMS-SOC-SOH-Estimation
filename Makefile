CC      ?= cc
PYTHON  ?= python3
export OPENBLAS_NUM_THREADS = 1
BUILD   ?= build
WARN     = -Wall -Wextra -Wpedantic -Wconversion -Wdouble-promotion -Wshadow \
           -Werror
CFLAGS  ?= -O2
CSTD     = -std=c99 -Icore/include $(WARN)
SRC      = core/src/sbms.c
HDR      = core/include/sbms.h

.PHONY: all test test-c test-py sanitize lint arm qemu data benchmark clean

all: $(BUILD)/libsbms.so

$(BUILD):
	mkdir -p $@

$(BUILD)/libsbms.so: $(SRC) $(HDR) bench/batch.c | $(BUILD)
	$(CC) $(CSTD) $(CFLAGS) -fPIC -shared $(SRC) bench/batch.c -o $@ -lm

$(BUILD)/test_sbms: core/test/test_sbms.c $(SRC) $(HDR) | $(BUILD)
	$(CC) $(CSTD) $(CFLAGS) core/test/test_sbms.c $(SRC) -o $@ -lm

test: test-c test-py

test-c: $(BUILD)/test_sbms
	$<

sanitize: | $(BUILD)
	$(CC) $(CSTD) -g -O1 -fsanitize=address,undefined \
	  -fno-sanitize-recover=all core/test/test_sbms.c $(SRC) \
	  -o $(BUILD)/test_sanitize -lm
	$(BUILD)/test_sanitize

test-py: $(BUILD)/libsbms.so
	PYTHONPATH=bench $(PYTHON) -m pytest -q tests

lint:
	cppcheck --enable=warning,performance,portability --error-exitcode=1 \
	  -q -Icore/include core/src
	$(PYTHON) -m ruff check bench tests
	$(PYTHON) -m ruff format --check bench tests

# ---- Cortex-M ------------------------------------------------------------
ARM_CC    = arm-none-eabi-gcc
ARM_FLAGS = -std=c99 -Icore/include $(WARN) -mcpu=cortex-m4 -mthumb \
            -mfloat-abi=hard -mfpu=fpv4-sp-d16 -Os -ffunction-sections

arm: | $(BUILD)
	$(ARM_CC) $(ARM_FLAGS) -fstack-usage -c $(SRC) -o $(BUILD)/sbms_m4.o
	arm-none-eabi-size $(BUILD)/sbms_m4.o
	@sort -k2 -n -r $(BUILD)/sbms_m4.su | head -3

qemu: | $(BUILD)
	$(ARM_CC) $(ARM_FLAGS) --specs=rdimon.specs -T firmware/mps2_an386.ld \
	  -nostartfiles firmware/startup.c core/test/test_sbms.c $(SRC) \
	  -o $(BUILD)/test_m4.elf -lm
	qemu-system-arm -M mps2-an386 -nographic -semihosting \
	  -kernel $(BUILD)/test_m4.elf

# ---- Benchmark -----------------------------------------------------------
data:
	PYTHONPATH=bench $(PYTHON) -m sbms_bench fetch

benchmark: $(BUILD)/libsbms.so
	PYTHONPATH=bench $(PYTHON) -m sbms_bench all

clean:
	rm -rf $(BUILD)
