#include "author/production.hpp"
#include "author/mix.hpp"
#include <algorithm>
#include <array>
#include <limits>

namespace pixel::author {
namespace {
class GifReader {
public:
    explicit GifReader(const Path& file) : bytes(readBytes(file)), image(1,1) {}
    Image final(int expected,int& elapsed);
private:
    Bytes bytes;
    size_t offset{};
    int w{},h{},delay{};
    std::vector<Pixel> palette;
    Image image;
    std::span<const uint8_t> take(size_t n) {
        if (n>bytes.size()-offset) throw Error("truncated GIF");
        auto data=std::span(bytes).subspan(offset,n);
        offset+=n;
        return data;
    }
    int byte() {return take(1)[0];}
    int word() {auto data=take(2);return data[0]+256*data[1];}
    void table(int config) {
        int count=2<<(config&7);
        palette.resize(count);
        for (auto& p:palette) {auto rgb=take(3);p={rgb[0],rgb[1],rgb[2],255};}
    }
    Bytes subblocks() {
        Bytes blocks;
        for (int size=byte();size;size=byte()) {
            auto block=take(size);
            blocks.insert(blocks.end(),block.begin(),block.end());
        }
        return blocks;
    }
    void frame();
};
void GifReader::frame() {
    int x=word(),y=word(),iw=word(),ih=word();
    int flags=byte();
    if (x!=0 || y!=0 || iw!=w || ih!=h || (flags&64)) throw Error("expected full noninterlaced GIF frames");
    auto global=palette;
    if (flags&128) table(flags);
    if (palette.empty()) throw Error("missing GIF color table");
    int minimum=byte();
    if (minimum<2 || minimum>8) throw Error("invalid GIF initial code width");
    auto data=subblocks();
    int clear=1<<minimum,end=clear+1,next=end+1,codeWidth=minimum+1,old=-1;
    size_t bit=0,written=0;
    std::array<int,4096> prefix{};
    std::array<int,4096> tail{};
    std::array<int,4097> stack{};
    bool stopped=false;
    while (bit+codeWidth<=data.size()*8) {
        int code=0;
        for (int b=0;b<codeWidth;++b,++bit) code|=((data[bit/8]>>(bit%8))&1)<<b;
        if (code==clear) {next=end+1;codeWidth=minimum+1;old=-1;continue;}
        if (code==end) {stopped=true;break;}
        if (code>next || (code==next && old<0)) throw Error("invalid GIF dictionary code");
        int slot=code,count=0;
        if (code==next) slot=old;
        while (slot>=clear) {
            if (slot<=end || slot>=next || count>=4096) throw Error("invalid GIF dictionary chain");
            stack[count++]=tail[slot];
            slot=prefix[slot];
        }
        stack[count++]=slot;
        int first=slot;
        auto put=[&](int index) {
            if (written>=image.pixels.size() || index>=int(palette.size())) throw Error("GIF pixel count or index out of range");
            image.pixels[written++]=palette[index];
        };
        for (int j=count-1;j>=0;--j) put(stack[j]);
        if (code==next) put(first);
        if (old>=0 && next<4096) {
            prefix[next]=old;
            tail[next++]=first;
            if (next==(1<<codeWidth) && codeWidth<12) ++codeWidth;
        }
        old=code;
    }
    if (!stopped || written!=image.pixels.size()) throw Error("incomplete GIF frame");
    palette=std::move(global);
}
Image GifReader::final(int expected,int& elapsed) {
    auto header=take(6);
    std::string_view version(reinterpret_cast<const char*>(header.data()),header.size());
    if (version!="GIF89a" && version!="GIF87a") throw Error("invalid GIF signature");
    w=word();h=word();
    image=Image(w,h);
    auto metadata=take(3);
    if (metadata[0]&128) table(metadata[0]);
    int count=0;
    for (;;) {
        int kind=byte();
        if (kind==0x3b) break;
        if (kind==0x21) {
            int ext=byte();
            auto data=subblocks();
            if (ext==0xf9) {
                if (data.size()!=4 || data[0]&1) throw Error("unsupported GIF graphics control");
                delay=data[1]+256*data[2];
            }
        } else if (kind==0x2c) {
            if (++count>expected) throw Error("too many GIF frames");
            frame();
            elapsed+=delay;
            delay=0;
        } else throw Error("unknown GIF record");
    }
    if (count!=expected || offset!=bytes.size()) throw Error("incorrect GIF frame count or trailer");
    return std::move(image);
}
}

Json verifyLegacy(const Path& path) {
    auto log=readJson(path/"telemetry.json");
    int frames=integer(log.at("frame_count"),1,3600,"/frame_count");
    int capture=frames-integer(log.at("gif_first_frame"),0,frames-1,"/gif_first_frame");
    if (log.at("frames").size()!=size_t(frames) || log.at("frames").back().at("frame")!=frames-1)
        throw Error("telemetry frame mismatch");
    int duration=0;
    auto png=readPng(path/"screenshot.png");
    auto gif=GifReader(path/"animation.gif").final(capture,duration);
    if (png.w!=gif.w || png.h!=gif.h || png.pixels!=gif.pixels || duration!=(capture*100+30)/60)
        throw Error("final screenshot differs from GIF or timebase");
    int scale=integer(log.at("scale"),1,4,"/scale");
    if (png.w!=320*scale || png.h!=180*scale) throw Error("screenshot resolution mismatch");
    auto pcm=readWav(path/"audio.wav");
    if (pcm.size()!=size_t(frames)*frameSamples || std::ranges::all_of(pcm,[](auto s){return s==0;}))
        throw Error("WAV length mismatch or unexpectedly silent smoke fixture");
    return {{"version",1},{"frames",frames},{"gif_frames",capture},{"pcm_samples",pcm.size()},
            {"resolution",{png.w,png.h}},{"goal",log.at("frames").back().at("goal")}};
}
}
