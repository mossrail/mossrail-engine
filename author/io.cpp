#include "author/io.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cerrno>
#include <charconv>
#include <cmath>
#include <fstream>
#include <memory>
#include <system_error>
#include <unistd.h>
#include <linux/fs.h>
#include <sys/syscall.h>
#include <fcntl.h>

namespace pixel::author {
Image::Image(int width, int height) : w(width), h(height) {
    if (w < 1 || h < 1 || w > 16384 || h > 16384 || int64_t(w) * h > 16777216)
        throw Error("image outside dimension or pixel budget");
    pixels.resize(size_t(w) * h);
}
void Image::put(int x, int y, Pixel p) {
    if (x >= 0 && y >= 0 && x < w && y < h) at(x,y) = p;
}
Error::Error(std::string message, std::string field, std::string assetId, int at)
    : runtime_error(std::move(message)), pointer(std::move(field)), asset(std::move(assetId)), tick(at) {}
Bytes readBytes(const Path& path, size_t cap) {
    std::ifstream stream(path, std::ios::binary | std::ios::ate);
    auto size = stream.tellg();
    if (!stream || size < 0 || uint64_t(size) > cap) throw Error("cannot read file within byte limit: " + path.string());
    Bytes result(static_cast<size_t>(size));
    stream.seekg(0);
    if (!stream.read(reinterpret_cast<char*>(result.data()), size)) throw Error("cannot read " + path.string());
    return result;
}

std::string hash(std::span<const uint8_t> bytes) {
    constexpr std::array<uint32_t,64> constants{
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    std::array<uint32_t,8> state{0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    uint64_t bits = uint64_t(bytes.size()) * 8;
    size_t padded = ((bytes.size() + 9 + 63) / 64) * 64;
    auto byte = [&](size_t i) -> uint8_t {
        if (i < bytes.size()) return bytes[i];
        if (i == bytes.size()) return 0x80;
        if (i >= padded - 8) return uint8_t(bits >> ((padded - 1 - i) * 8));
        return 0;
    };
    for (size_t base = 0; base < padded; base += 64) {
        std::array<uint32_t,64> words{};
        for (size_t n = 0; n < 16; ++n)
            for (size_t b = 0; b < 4; ++b) words[n] = (words[n] << 8) | byte(base + 4*n+b);
        for (size_t n = 16; n < words.size(); ++n) {
            uint32_t a = words[n-15], b = words[n-2];
            words[n] = words[n-16] + (std::rotr(a,7)^std::rotr(a,18)^(a>>3)) + words[n-7] +
                       (std::rotr(b,17)^std::rotr(b,19)^(b>>10));
        }
        auto [a,b,c,d,e,f,g,h] = state;
        for (size_t n = 0; n < words.size(); ++n) {
            uint32_t t = h + (std::rotr(e,6)^std::rotr(e,11)^std::rotr(e,25)) +
                         ((e&f)^(~e&g)) + constants[n] + words[n];
            uint32_t u = (std::rotr(a,2)^std::rotr(a,13)^std::rotr(a,22)) + ((a&b)^(a&c)^(b&c));
            h=g; g=f; f=e; e=d+t; d=c; c=b; b=a; a=t+u;
        }
        std::array end{a,b,c,d,e,f,g,h};
        for (size_t n=0;n<end.size();++n) state[n] += end[n];
    }
    std::string result;
    for (auto word : state)
        for (int shift=28;shift>=0;shift-=4) result += "0123456789abcdef"[(word>>shift)&15];
    return result;
}
std::string hash(std::string_view data) {
    return hash({reinterpret_cast<const uint8_t*>(data.data()),data.size()});
}

namespace {
Path parent(const Path& path) { return path.has_parent_path() ? path.parent_path() : Path("."); }
std::vector<char> tempName(const Path& path) {
    auto text = (parent(path) / ("." + path.filename().string() + ".XXXXXX")).string();
    std::vector<char> result(text.begin(),text.end());
    result.push_back(0);
    return result;
}
[[noreturn]] void osError(std::string what) {
    throw std::system_error(errno,std::generic_category(),std::move(what));
}
}
void atomicFile(const Path& path, std::string_view data, bool replace) {
    auto name = tempName(path);
    int fd = mkstemp(name.data());
    if (fd < 0) osError("create temporary file");
    try {
        while (!data.empty()) {
            ssize_t n = ::write(fd,data.data(),data.size());
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) osError("write temporary file");
            data.remove_prefix(size_t(n));
        }
        if (fsync(fd) < 0) osError("flush temporary file");
        int closed = ::close(fd);
        fd = -1;
        if (closed < 0) osError("close temporary file");
        if (replace) {
            if (::rename(name.data(),path.c_str()) < 0) osError("replace file " + path.string());
        } else if (link(name.data(),path.c_str()) < 0) osError("publish new file " + path.string());
    } catch (...) {
        if (fd >= 0) ::close(fd);
        unlink(name.data());
        throw;
    }
    unlink(name.data());
}
void bundle(const Path& path, const std::function<void(const Path&)>& produce) {
    auto name = tempName(path);
    if (!mkdtemp(name.data())) osError("create temporary directory");
    try {
        produce(name.data());
        if (syscall(SYS_renameat2,AT_FDCWD,name.data(),AT_FDCWD,path.c_str(),RENAME_NOREPLACE) < 0)
            osError("publish new bundle " + path.string());
    } catch (...) {
        std::error_code ignored;
        std::filesystem::remove_all(name.data(),ignored);
        throw;
    }
}

Image crop(const Image& source, int x, int y, int w, int h) {
    if (x<0 || y<0 || w<1 || h<1 || int64_t(x)+w>source.w || int64_t(y)+h>source.h)
        throw Error("region exceeds source bounds");
    Image result(w,h);
    for (int row=0;row<h;++row)
        std::copy_n(source.pixels.begin()+size_t(y+row)*source.w+x,w,result.pixels.begin()+size_t(row)*w);
    return result;
}
void blit(Image& dest, const Image& source, int x, int y) {
    for (int row=0;row<source.h;++row)
        for (int col=0;col<source.w;++col) if (auto c=source.at(col,row);c.a) dest.put(x+col,y+row,c);
}
Pixel sourceOver(Pixel fg,Pixel bg) {
    if (!fg.a) return bg;
    if (fg.a==255 || !bg.a) return fg;
    int a=fg.a*255+bg.a*(255-fg.a);
    auto channel=[&](int f,int b){return uint8_t((f*fg.a*255+b*bg.a*(255-fg.a)+a/2)/a);};
    return {channel(fg.r,bg.r),channel(fg.g,bg.g),channel(fg.b,bg.b),uint8_t((a+127)/255)};
}
void compositeOver(Image& dest,const Image& source,int x,int y) {
    int left=std::max(0,-x), top=std::max(0,-y);
    int right=std::min(source.w,dest.w-x), bottom=std::min(source.h,dest.h-y);
    for (int row=top;row<bottom;++row)
        for (int col=left;col<right;++col)
            dest.at(x+col,y+row)=sourceOver(source.at(col,row),dest.at(x+col,y+row));
}
Pixel color(std::string_view hex) {
    if ((hex.size()!=7 && hex.size()!=9) || hex.front()!='#') throw Error("expected #RRGGBB or #RRGGBBAA");
    uint32_t n{};
    auto [end,err] = std::from_chars(hex.data()+1,hex.data()+hex.size(),n,16);
    if (err!=std::errc{} || end!=hex.data()+hex.size()) throw Error("invalid hexadecimal color");
    if (hex.size()==7) n=(n<<8)|255;
    return {uint8_t(n>>24),uint8_t(n>>16),uint8_t(n>>8),uint8_t(n)};
}
std::string hex(Pixel c) {
    std::string value="#";
    for (auto n : {c.r,c.g,c.b,c.a}) {
        value += "0123456789abcdef"[n>>4];
        value += "0123456789abcdef"[n&15];
    }
    return value;
}

int integer(const Json& value,int low,int high,std::string_view p) {
    if (!value.is_number_integer() || value.get<double>()<low || value.get<double>()>high)
        throw Error("expected integer in ["+std::to_string(low)+","+std::to_string(high)+"]",std::string(p));
    return value.get<int>();
}
double real(const Json& value,double low,double high,std::string_view p) {
    if (!value.is_number() || !std::isfinite(value.get<double>()) || value.get<double>()<low || value.get<double>()>high)
        throw Error("number outside supported range",std::string(p));
    return value.get<double>();
}
std::string string(const Json& value,std::string_view p) {
    if (!value.is_string() || value.get_ref<const std::string&>().empty())
        throw Error("expected non-empty string",std::string(p));
    return value.get<std::string>();
}
Point point(const Json& value,std::string_view p) {
    list(value,2,2,p);
    return {integer(value[0],-8192,8192,p),integer(value[1],-8192,8192,p)};
}
void only(const Json& value,std::initializer_list<std::string_view> keys,std::string_view p) {
    if (!value.is_object()) throw Error("expected object",std::string(p));
    for (const auto& [key,node] : value.items())
        if (std::ranges::find(keys,key)==keys.end()) throw Error("unknown key: "+key,std::string(p)+"/"+key);
}
const Json& required(const Json& value,std::string_view key,std::string_view p) {
    if (!value.contains(key)) throw Error("required key: "+std::string(key),std::string(p)+"/"+std::string(key));
    return value.at(key);
}
void list(const Json& value,size_t min,size_t max,std::string_view p) {
    if (!value.is_array() || value.size()<min || value.size()>max) throw Error("array outside supported length",std::string(p));
}
Path dependencyPath(const Path& root,std::string_view name) {
    Path path(name);
    if (path.empty() || path.is_absolute()) throw Error("expected relative dependency path");
    for (auto& part : path) if (part=="..") throw Error("dependency path contains '..'");
    auto base=std::filesystem::weakly_canonical(root.empty()?Path("."):root);
    auto resolved=std::filesystem::weakly_canonical(base/path);
    auto relative=resolved.lexically_relative(base);
    if (relative.empty() || *relative.begin()=="..") throw Error("dependency resolves outside its root");
    return resolved;
}
}
