#pragma once
#include "core/types.hpp"
#include "parsers/data.hpp"
#include <functional>
#include <span>

namespace pixel::author {
using Path = std::filesystem::path;
using Bytes = std::vector<uint8_t>;
struct Pixel {
    uint8_t r{}, g{}, b{}, a{};
    auto operator<=>(const Pixel&) const = default;
};
struct Image {
    int w{}, h{};
    std::vector<Pixel> pixels;
    Image(int width, int height);
    Pixel& at(int x, int y) { return pixels.at(size_t(y) * w + x); }
    Pixel at(int x, int y) const { return pixels.at(size_t(y) * w + x); }
    void put(int x, int y, Pixel p);
};
struct Error : std::runtime_error {
    std::string pointer;
    std::string asset;
    int tick;
    Json details = Json::object();
    Error(std::string message, std::string pointer = {}, std::string asset = {}, int tick = -1);
};
Bytes readBytes(const Path& path, size_t cap = 64 * 1024 * 1024);
std::string hash(std::span<const uint8_t> bytes);
std::string hash(std::string_view data);
void atomicFile(const Path& path, std::string_view data,bool replace=false);
void bundle(const Path& destination, const std::function<void(const Path&)>& produce);
Image readPng(const Path& path);
Image decodePng(std::span<const uint8_t> file);
void rgbaPng(const Path& path, const Image& image, int scale = 1);
Image crop(const Image& source, int x, int y, int w, int h);
void blit(Image& dest, const Image& source, int x, int y);
Pixel sourceOver(Pixel foreground, Pixel background);
void compositeOver(Image& dest, const Image& source, int x, int y);
Json pngColorMetadata(std::span<const uint8_t> data);
Pixel color(std::string_view hex);
std::string hex(Pixel color);
int integer(const Json& value, int low, int high, std::string_view pointer);
double real(const Json& value, double low, double high, std::string_view pointer);
std::string string(const Json& value, std::string_view pointer);
Point point(const Json& value, std::string_view pointer);
void only(const Json& value, std::initializer_list<std::string_view> keys, std::string_view pointer);
const Json& required(const Json& value, std::string_view key, std::string_view pointer);
void list(const Json& value, size_t min, size_t max, std::string_view pointer);
Path dependencyPath(const Path& root, std::string_view path);
}
