#include <chrono>
#include <cstdio>
#include <cstring>
#include <system_error>
#include <thread>

#include <fcntl.h>
#include <linux/gpio.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include "blink.h"
#include "pins.h"

namespace {
int checked(int result, const char* operation) {
  if (result < 0) throw std::system_error(errno, std::generic_category(), operation);
  return result;
}

class File {
 public:
  explicit File(int fd) : fd(fd) {}
  ~File() { close(fd); }
  File(const File&) = delete;
  File& operator=(const File&) = delete;
  const int fd;
};

File gpio_line(int chip, unsigned int offset, std::uint64_t flags) {
  gpio_v2_line_request request{};
  request.offsets[0] = offset;
  request.num_lines = 1;
  request.config.flags = flags;
  std::snprintf(request.consumer, sizeof(request.consumer), "evv-blink");
  checked(ioctl(chip, GPIO_V2_GET_LINE_IOCTL, &request), "request GPIO line");
  return File(request.fd);
}

bool read(const File& line) {
  gpio_v2_line_values values{};
  values.mask = 1;
  checked(ioctl(line.fd, GPIO_V2_LINE_GET_VALUES_IOCTL, &values), "read button");
  return values.bits != 0;
}

void write(const File& line, bool high) {
  gpio_v2_line_values values{};
  values.mask = 1;
  values.bits = high;
  checked(ioctl(line.fd, GPIO_V2_LINE_SET_VALUES_IOCTL, &values), "write LED");
}

void log(const char* text) {
  std::puts(text);
  std::fflush(stdout);
}
}

int main(int argc, char** argv) {
  const bool override_chip = argc == 3 && std::strcmp(argv[1], "--gpiochip") == 0;
  if (argc != 1 && !override_chip) {
    const bool help = argc == 2 && std::strcmp(argv[1], "--help") == 0;
    std::fputs("Usage: blink [--gpiochip /dev/gpiochipN]\n", help ? stdout : stderr);
    return help ? 0 : 2;
  }

  try {
    const char* device = override_chip ? argv[2] : pins::device;
    const File chip(checked(open(device, O_RDONLY | O_CLOEXEC), device));
    gpiochip_info info{};
    checked(ioctl(chip.fd, GPIO_GET_CHIPINFO_IOCTL, &info), "read GPIO chip identity");
    const bool physical = std::strcmp(info.label, pins::label) == 0;
    const bool simulated = override_chip && std::strcmp(info.label, "evv-sim") == 0;
    if (!physical && !simulated) {
      std::fprintf(stderr, "%s: unexpected GPIO label %s\n", device, info.label);
      return 1;
    }

    const File button = gpio_line(chip.fd, pins::button, GPIO_V2_LINE_FLAG_INPUT | GPIO_V2_LINE_FLAG_BIAS_PULL_UP);
    const File led = gpio_line(chip.fd, pins::led, GPIO_V2_LINE_FLAG_OUTPUT);
    Blink app;
    using Clock = std::chrono::steady_clock;
    const auto start = Clock::now();
    app.log_interval_if_changed(log);
    for (;;) {
      const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - start).count();
      if (app.update(!read(button), static_cast<std::uint32_t>(elapsed))) {
        write(led, app.led_on());
      }
      app.log_interval_if_changed(log);
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
  } catch (const std::system_error& error) {
    std::fprintf(stderr, "%s\n", error.what());
    return 1;
  }
}
