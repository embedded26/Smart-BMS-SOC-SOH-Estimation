CC      ?= cc
PYTHON  ?= python3
export OPENBLAS_NUM_THREADS = 1
BUILD   ?= build
WARN     = -Wall -Wextra -Wpedantic -Wconversion -Wdouble-promotion -Wshadow \
           -Werror
CFLAGS  ?= -O2
CSTD     = -std=c99 -Icore/include $(WARN)
SRC      = core/src/sbms.c core/src/sbms_audit.c
HDR      = core/include/sbms.h core/include/sbms_audit.h

.PHONY: all test test-c test-py sanitize lint arm qemu data benchmark tune clean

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
ARM_FLAGS = $(CSTD) -mcpu=cortex-m4 -mthumb \
            -mfloat-abi=hard -mfpu=fpv4-sp-d16 -Os -ffunction-sections

arm: | $(BUILD)
	cd $(BUILD) && $(ARM_CC) $(ARM_FLAGS:-Icore/%=-I../core/%) \
	  -fstack-usage -c $(SRC:%=../%)
	arm-none-eabi-size $(BUILD)/sbms.o $(BUILD)/sbms_audit.o
	@sort -t"$$(printf '\t')" -k2 -n -r $(BUILD)/sbms.su $(BUILD)/sbms_audit.su | head -4

ARM_LINK  = --specs=rdimon.specs -T firmware/mps2_an386.ld -nostartfiles \
            -Wl,--gc-sections firmware/startup.c
QEMU      = qemu-system-arm -M mps2-an386 -nographic -semihosting \
            -icount shift=0

# The unit tests must pass on the target, and a two-hour replay must print the
# same digits as on the host.
qemu: | $(BUILD)
	$(ARM_CC) $(ARM_FLAGS) $(ARM_LINK) core/test/test_sbms.c $(SRC) \
	  -o $(BUILD)/test_m4.elf -lm
	$(ARM_CC) $(ARM_FLAGS) -Iparams $(ARM_LINK) firmware/replay.c $(SRC) \
	  -o $(BUILD)/replay_m4.elf -lm
	$(CC) $(CSTD) $(CFLAGS) -Iparams firmware/replay.c $(SRC) \
	  -o $(BUILD)/replay_host -lm
	$(QEMU) -kernel $(BUILD)/test_m4.elf
	$(BUILD)/replay_host > $(BUILD)/replay_host.txt
	$(QEMU) -kernel $(BUILD)/replay_m4.elf > $(BUILD)/replay_m4.txt
	cat $(BUILD)/replay_m4.txt
	diff $(BUILD)/replay_host.txt $(BUILD)/replay_m4.txt

# ---- Benchmark -----------------------------------------------------------
data:
	PYTHONPATH=bench $(PYTHON) -m sbms_bench fetch

benchmark: $(BUILD)/libsbms.so
	PYTHONPATH=bench $(PYTHON) -m sbms_bench all

tune: $(BUILD)/libsbms.so
	PYTHONPATH=bench $(PYTHON) -m sbms_bench tune

clean:
	rm -rf $(BUILD)
