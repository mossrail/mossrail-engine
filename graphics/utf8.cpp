#include "graphics/utf8.hpp"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>

namespace pixel {
namespace {
[[noreturn]] void invalid(const char* message) {
#if defined(__cpp_exceptions)
    throw std::runtime_error(message);
#else
    // Runtime export loads only Unicode validated by the desktop project parser.
    (void)message;
    std::abort();
#endif
}
char32_t next(std::string_view text,size_t& offset) {
    unsigned c=static_cast<unsigned char>(text[offset++]);
    if (c<128) return c;
    int additional=c>=0xc2 && c<=0xdf?1:c>=0xe0 && c<=0xef?2:c>=0xf0 && c<=0xf4?3:0;
    if (!additional || offset+additional>text.size()) invalid("invalid UTF-8");
    char32_t point=c & ((1<<(6-additional))-1);
    for (int i=0;i<additional;++i) {
        auto byte=static_cast<unsigned char>(text[offset++]);
        if ((byte&0xc0)!=0x80) invalid("invalid UTF-8 continuation");
        point=(point<<6)|(byte&63);
    }
    if ((additional==2 && point<0x800) || (additional==3 && point<0x10000) ||
        (point>=0xd800 && point<=0xdfff) || point>0x10ffff) invalid("invalid Unicode scalar");
    return point;
}
}
std::vector<char32_t> utf8(std::string_view text) {
    std::vector<char32_t> points;
    for (size_t i=0;i<text.size();) points.push_back(next(text,i));
    return points;
}
namespace {
bool extending(char32_t c) {
    return (c>=0x0300 && c<=0x036f) || (c>=0xfe00 && c<=0xfe0f) || (c>=0x1f3fb && c<=0x1f3ff);
}
size_t cluster(std::string_view text,size_t offset) {
    auto previous=next(text,offset);
    while (offset<text.size()) {
        auto look=offset;
        auto c=next(text,look);
        if (!extending(c) && c!=0x200d && previous!=0x200d && !(previous==U'\r' && c==U'\n')) break;
        offset=look;
        previous=c;
    }
    return offset;
}
}
std::string_view graphemePrefix(std::string_view text,int count) {
    size_t end=0;
    while (count-->0 && end<text.size()) end=cluster(text,end);
    return text.substr(0,end);
}
int graphemeCount(std::string_view text) {
    int n=0;
    for (size_t i=0;i<text.size();i=cluster(text,i)) ++n;
    return n;
}
std::string normalizePortuguese(std::string_view text) {
    constexpr std::array marks{U'\u0300',U'\u0301',U'\u0302',U'\u0303',U'\u0308',U'\u0327'};
    constexpr std::u32string_view bases=U"aeioucnAEIOUCN";
    constexpr std::array<std::u32string_view,6> forms{U"àèìòù..ÀÈÌÒÙ..",U"áéíóú..ÁÉÍÓÚ..",
        U"âêîôû..ÂÊÎÔÛ..",U"ã..õ..ñÃ..Õ..Ñ",U"äëïöü..ÄËÏÖÜ..",U".....ç......Ç."};
    std::string result;
    for (size_t i=0;i<text.size();) {
        size_t start=i;
        auto c=next(text,i);
        auto base=bases.find(c);
        if (base!=bases.npos && i<text.size()) {
            auto look=i;
            auto mark=next(text,look);
            auto it=std::ranges::find(marks,mark);
            if (it!=marks.end()) {
                auto combined=forms[it-marks.begin()][base];
                if (combined!=U'.') {
                    result.push_back(char(0xc0|(combined>>6)));
                    result.push_back(char(0x80|(combined&63)));
                    i=look;
                    continue;
                }
            }
        }
        result+=text.substr(start,i-start);
    }
    return result;
}
int characterCount(std::string_view text) {
    int count=0;
    for (size_t i=0;i<text.size();++count) next(text,i);
    return count;
}
std::string_view characterPrefix(std::string_view text,int count) {
    size_t offset=0;
    for (int i=0;i<count && offset<text.size();++i) next(text,offset);
    return text.substr(0,offset);
}
}
