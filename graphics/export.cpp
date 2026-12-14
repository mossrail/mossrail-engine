#include "graphics/graphics.hpp"
#include <algorithm>
#include <bit>
#include <fstream>
#include <stdexcept>
#include <unordered_map>
#include <zlib.h>

namespace pixel {
namespace {
using Bytes = std::vector<uint8_t>;
void bytes(std::ofstream& file, std::span<const uint8_t> data) {
    file.write(reinterpret_cast<const char*>(data.data()), static_cast<std::streamsize>(data.size()));
}
void byte(std::ofstream& file, unsigned value) { file.put(static_cast<char>(value & 255)); }
void little16(std::ofstream& file, unsigned value) { byte(file, value); byte(file, value >> 8); }
void big32(Bytes& out, uint32_t n) {
    for (int shift = 24; shift >= 0; shift -= 8) out.push_back((n >> shift) & 255);
}
void chunk(std::ofstream& file, std::string_view kind, const Bytes& data) {
    Bytes length;
    big32(length, static_cast<uint32_t>(data.size()));
    bytes(file, length);
    file.write(kind.data(), 4);
    bytes(file, data);
    uLong crc = crc32(0, reinterpret_cast<const Bytef*>(kind.data()), 4);
    if (!data.empty()) crc = crc32(crc, data.data(), static_cast<uInt>(data.size()));
    length.clear();
    big32(length, static_cast<uint32_t>(crc));
    bytes(file, length);
}
Bytes table(const Palette& palette) {
    Bytes data;
    for (Rgb c : palette.colors) data.insert(data.end(), {c.r, c.g, c.b});
    return data;
}
std::ofstream output(const std::filesystem::path& path) {
    std::ofstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("cannot open " + path.string());
    file.exceptions(std::ios::badbit | std::ios::failbit);
    return file;
}

Bytes nearest(const Canvas& canvas, int scale, bool pngFilter) {
    int stride = width * scale + int(pngFilter);
    Bytes result(stride * height * scale);
    for (int y = 0; y < height; ++y) {
        auto row = result.begin() + y * scale * stride;
        for (int x = 0; x < width; ++x)
            std::fill_n(row + int(pngFilter) + x * scale, scale, canvas.pixels[y * width + x]);
        for (int repeat = 1; repeat < scale; ++repeat) std::copy_n(row, stride, row + repeat * stride);
    }
    return result;
}

Bytes gifLzw(const Bytes& colors, int minBits) {
    int clear = 1 << minBits, stop = clear + 1, next = stop + 1;
    int bits = minBits + 1;
    unsigned pending = 0;
    int buffered = 0;
    Bytes compressed;
    std::unordered_map<unsigned, int> dictionary;
    dictionary.reserve(4096);
    auto emit = [&](int code) {
        pending |= unsigned(code) << buffered;
        buffered += bits;
        while (buffered >= 8) {
            compressed.push_back(pending & 255);
            pending >>= 8;
            buffered -= 8;
        }
    };
    emit(clear);
    int prefix = colors.front();
    for (size_t i = 1; i < colors.size(); ++i) {
        int symbol = colors[i];
        unsigned key = (unsigned(prefix) << 8) | unsigned(symbol);
        auto entry = dictionary.find(key);
        if (entry != dictionary.end()) { prefix = entry->second; continue; }
        emit(prefix);
        if (next == 1 << bits) {
            if (bits == 12) {
                emit(clear);
                dictionary.clear();
                bits = minBits + 1;
                next = stop + 1;
                prefix = symbol;
                continue;
            }
            ++bits;
        }
        dictionary.emplace(key, next++);
        prefix = symbol;
    }
    emit(prefix);
    if (next == 1 << bits && bits < 12) ++bits;
    emit(stop);
    if (buffered) compressed.push_back(pending & 255);
    return compressed;
}
}

void writePng(const std::filesystem::path& path, const Palette& palette, const Canvas& canvas, int scale) {
    auto file = output(path);
    bytes(file, Bytes{137,80,78,71,13,10,26,10});
    Bytes header;
    big32(header, width * scale);
    big32(header, height * scale);
    header.insert(header.end(), {8,3,0,0,0});
    chunk(file, "IHDR", header);
    chunk(file, "PLTE", table(palette));
    auto raw = nearest(canvas, scale, true);
    uLongf size = compressBound(raw.size());
    Bytes compressed(size);
    if (compress2(compressed.data(), &size, raw.data(), raw.size(), 3) != Z_OK)
        throw std::runtime_error("PNG compression failed");
    compressed.resize(size);
    chunk(file, "IDAT", compressed);
    chunk(file, "IEND", {});
    file.close();
}

struct Gif::State {
    std::ofstream file;
    int scale, bits, frames{};
    State(const std::filesystem::path& path, const Palette& palette, int zoom)
        : file(output(path)), scale(zoom), bits(std::bit_width(palette.colors.size() - 1)) {
        file.write("GIF89a", 6);
        little16(file, width * scale);
        little16(file, height * scale);
        bytes(file, Bytes{static_cast<uint8_t>(0xf0 | (bits - 1)),0,0});
        bytes(file, table(palette));
        bytes(file, Bytes{0x21,0xff,11,'N','E','T','S','C','A','P','E','2','.','0',3,1,0,0,0});
    }
};
Gif::Gif(const std::filesystem::path& path, const Palette& palette, int scale) : state(new State(path, palette, scale)) {}
Gif::~Gif() { delete state; }
void Gif::add(const Canvas& canvas) {
    auto& file = state->file;
    int before = (state->frames * 100 + fps / 2) / fps;
    int after = (++state->frames * 100 + fps / 2) / fps;
    bytes(file, Bytes{0x21,0xf9,4,4,static_cast<uint8_t>(after - before),0,0,0,0x2c,0,0,0,0});
    little16(file, width * state->scale);
    little16(file, height * state->scale);
    byte(file, 0);
    byte(file, state->bits);
    auto compressed = gifLzw(nearest(canvas, state->scale, false), state->bits);
    for (size_t offset = 0; offset < compressed.size(); offset += 255) {
        size_t size = std::min<size_t>(255, compressed.size() - offset);
        byte(file, size);
        bytes(file, std::span(compressed).subspan(offset, size));
    }
    byte(file, 0);
}
void Gif::finish() {
    byte(state->file, 0x3b);
    state->file.close();
}
}
