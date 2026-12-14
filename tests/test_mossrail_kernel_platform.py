"""Native hosted API and compile-only real AArch64 ELF platform facts."""
from pathlib import Path
import json
import os
import platform
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

HOSTED = r'''
#include "core/kernel_platform.hpp"
#include <cassert>
#include <iostream>
#include <limits>
using namespace pixel::kernel;
bool record(void*, std::string_view line) { std::cout << line; return bool(std::cout); }
int main() {
    static_assert(platform().linux_target && platform().hosted && platform().pointer_bits == 64);
    static_assert(capabilities().monotonic_clock && capabilities().host_files &&
        !capabilities().window_opened && !capabilities().gpu_context_opened &&
        !capabilities().audio_device_opened && !capabilities().input_device_opened);
    assert(MonotonicClock::is_steady);
    const auto cfg = parse_config("workers=4\nheadless=true\nlevel=info\n");
    assert(cfg.error == ConfigError::none && cfg.data.workers == 4 && cfg.data.headless);
    const auto dup = parse_config("workers=4\nworkers=5");
    assert(dup.error == ConfigError::duplicate && dup.data.workers == 1);
    assert(parse_config("headless=false").error == ConfigError::unsupported);
    assert(parse_config("workers=-1").error == ConfigError::invalid);
    Logger log{record, nullptr, cfg.data.level};
    assert(log.write(Level::debug, 9, "MR_DEBUG", "not logged") == LogResult::filtered);
    assert(log.write(Level::error, 9, "MR_LOG", "bad\nline") == LogResult::invalid);
    assert(log.write(Level::warn, std::numeric_limits<std::uint64_t>::max(),
                     "MR_READY", "ready \"quoted\" \\") == LogResult::written);
    assert((Logger{nullptr,nullptr}).write(Level::info, 0, "MR_SINK", "") == LogResult::sink_failed);
}
'''
ARM = r'''
#include "core/kernel_platform.hpp"
using namespace pixel::kernel;
static_assert(platform().architecture == Architecture::arm64);
static_assert(platform().pointer_bits == 64);
static_assert(platform().linux_target && !platform().hosted);
static_assert(!capabilities().host_files && !capabilities().audio_device_opened);
extern "C" int kernel_arm_compile() { return int(platform().pointer_bits); }
'''


class KernelPlatform(unittest.TestCase):
    def test_native_hosted(self):
        self.assertIn(platform.machine(), ("x86_64", "aarch64"))
        with tempfile.TemporaryDirectory(prefix="mossrail-kernel-platform-") as tmp:
            binary = Path(tmp) / "host"
            subprocess.run(["/usr/bin/g++", "-std=c++20", "-Wall", "-Wextra", "-pedantic", "-Werror",
                            "-I", str(ROOT), "-x", "c++", "-", "-o", str(binary)], input=HOSTED,
                           text=True, check=True, timeout=35)
            result = subprocess.check_output([binary], timeout=5, text=True)
        self.assertEqual(result.splitlines(), [
            '{"level":"warn","tick":18446744073709551615,"code":"MR_READY","message":"ready \\"quoted\\" \\\\"}'])
        self.assertEqual(json.loads(result)["message"], 'ready "quoted" \\')

    def test_arm64_object(self):
        compiler = os.environ.get("KERNEL_ARM_CLANG")
        if not compiler:
            self.skipTest("KERNEL_ARM_CLANG not set to installed trusted Clang; no ARM compile claim")
        with tempfile.TemporaryDirectory(prefix="mossrail-kernel-arm-") as tmp:
            artifact = Path(tmp) / "arm.o"
            subprocess.run([compiler, "--target=aarch64-linux-gnu", "-ffreestanding",
                            "-std=c++20", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT),
                            "-x", "c++", "-", "-c", "-o", str(artifact)], input=ARM,
                           text=True, check=True, timeout=30)
            elf = artifact.read_bytes()[:20]
        self.assertEqual(elf[:6], b"\x7fELF\x02\x01")
        self.assertEqual(struct.unpack_from("<HH", elf, 16), (1, 183))


if __name__ == "__main__":
    unittest.main()
