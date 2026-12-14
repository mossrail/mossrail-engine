#include "author/io.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <zlib.h>

namespace pixel::author {
namespace {
constexpr std::array<uint8_t,8> signature{137,80,78,71,13,10,26,10};
uint32_t be32(std::span<const uint8_t> bytes) {
    return (uint32_t(bytes[0])<<24)|(uint32_t(bytes[1])<<16)|(uint32_t(bytes[2])<<8)|bytes[3];
}
void append32(Bytes& bytes,uint32_t n) {
    for (int shift=24;shift>=0;shift-=8) bytes.push_back((n>>shift)&255);
}
void chunk(Bytes& file,std::string_view type,std::span<const uint8_t> bytes) {
    append32(file,bytes.size());
    size_t pos=file.size();
    file.insert(file.end(),type.begin(),type.end());
    file.insert(file.end(),bytes.begin(),bytes.end());
    append32(file,crc32(0,file.data()+pos,bytes.size()+4));
}
int paeth(int l,int u,int ul) {
    int p=l+u-ul, a=std::abs(p-l), b=std::abs(p-u), c=std::abs(p-ul);
    return a<=b && a<=c ? l : b<=c ? u : ul;
}
struct Pass { int x,y,dx,dy,w{},h{}; };

std::vector<Pass> passes(int w,int h,int interlace) {
    if (!interlace) return {{0,0,1,1,w,h}};
    std::vector<Pass> result;
    for (auto p : std::array<Pass,7>{{{0,0,8,8},{4,0,8,8},{0,4,4,8},{2,0,4,4},
                                    {0,2,2,4},{1,0,2,2},{0,1,1,2}}}) {
        if (w<=p.x || h<=p.y) continue;
        p.w=(w-p.x+p.dx-1)/p.dx;
        p.h=(h-p.y+p.dy-1)/p.dy;
        result.push_back(p);
    }
    return result;
}
}
Image readPng(const Path& path) {
    return decodePng(readBytes(path));
}
Image decodePng(std::span<const uint8_t> file) {
    if (file.size()<8 || !std::equal(signature.begin(),signature.end(),file.begin())) throw Error("invalid PNG signature");
    int w=0,h=0,depth=0,kind=-1, interlace=0,channels=0;
    Bytes compressed,palette,alpha;
    bool end=false;
    for (size_t pos=8;pos+12<=file.size();) {
        auto block=std::span(file).subspan(pos);
        size_t length=be32(block);
        if (length>block.size()-12) throw Error("truncated PNG chunk");
        std::string_view type(reinterpret_cast<const char*>(block.data()+4),4);
        auto data=block.subspan(8,length);
        if (crc32(0,block.data()+4,length+4)!=be32(block.subspan(8+length))) throw Error("invalid PNG CRC");
        if (type=="IHDR") {
            if (pos!=8 || length!=13 || be32(data)>16384 || be32(data.subspan(4))>16384) throw Error("invalid PNG header");
            w=be32(data); h=be32(data.subspan(4)); depth=data[8]; kind=data[9]; interlace=data[12];
            if (!w || !h || data[10] || data[11] || interlace>1) throw Error("unsupported PNG header");
            constexpr std::array counts{1,0,3,1,2,0,4};
            if (kind>6 || !(channels=counts[kind]) ||
                (depth!=8 && !((kind==0 || kind==3) && (depth==1 || depth==2 || depth==4))))
                throw Error("strict import needs PNG with 8-bit channels or 1/2/4-bit indexed/grayscale samples");
        } else if (w==0) throw Error("missing PNG header");
        else if (type=="PLTE") palette.assign(data.begin(),data.end());
        else if (type=="tRNS") alpha.assign(data.begin(),data.end());
        else if (type=="IDAT") compressed.insert(compressed.end(),data.begin(),data.end());
        else if (type=="IEND") {
            if (length || pos+12!=file.size()) throw Error("invalid PNG end");
            end=true;
            break;
        } else if ((type[0]&32)==0) throw Error("unknown critical PNG chunk");
        pos+=length+12;
    }
    if (!end || compressed.empty()) throw Error("incomplete PNG");
    if (kind==3 && (palette.empty() || palette.size()%3 || palette.size()/3 > (1u<<depth) || alpha.size()>palette.size()/3))
        throw Error("invalid indexed PNG palette");
    if (!alpha.empty() && kind!=3 && !((kind==0 && alpha.size()==2) || (kind==2 && alpha.size()==6)))
        throw Error("invalid PNG transparency");
    Image result(w,h);
    auto layout=passes(w,h,interlace);
    auto stride=[&](Pass pass){ return (pass.w*channels*depth+7)/8; };
    size_t expected=0;
    for (auto pass:layout) expected+=size_t(stride(pass)+1)*pass.h;
    if (expected>72*1024*1024) throw Error("inflated PNG exceeds limit");
    Bytes raw(expected);
    uLongf decoded=expected;
    if (uncompress(raw.data(),&decoded,compressed.data(),compressed.size())!=Z_OK || decoded!=expected)
        throw Error("invalid PNG compressed data");
    size_t offset=0;
    int bpp=std::max(1,channels*depth/8);
    auto match=[&](int slot,int value){
        return alpha.size()>=size_t((slot+1)*2) && ((alpha[slot*2]<<8)|alpha[slot*2+1])==value;
    };
    for (auto pass:layout) {
        Bytes previous(stride(pass)),row(stride(pass));
        for (int y=0;y<pass.h;++y) {
            int filter=raw[offset++];
            if (filter>4) throw Error("invalid PNG filter");
            for (int i=0;i<stride(pass);++i) {
                int l=i>=bpp?row[i-bpp]:0, u=previous[i], ul=i>=bpp?previous[i-bpp]:0;
                int predicted=0;
                if (filter==1) predicted=l;
                if (filter==2) predicted=u;
                if (filter==3) predicted=(l+u)/2;
                if (filter==4) predicted=paeth(l,u,ul);
                row[i]=uint8_t(raw[offset++]+predicted);
            }
            for (int x=0;x<pass.w;++x) {
                int sample=(row[(x*channels*depth)/8] >> (8-depth-(x*depth)%8)) & ((1<<depth)-1);
                int i=x*channels;
                Pixel p{};
                switch (kind) {
                case 0: {
                    uint8_t gray=sample*255/((1<<depth)-1);
                    p={gray,gray,gray,uint8_t(match(0,sample)?0:255)};
                    break;
                }
                case 2: p={row[i],row[i+1],row[i+2],uint8_t(match(0,row[i]) && match(1,row[i+1]) && match(2,row[i+2])?0:255)}; break;
                case 3:
                    if (size_t(sample)*3+2>=palette.size()) throw Error("PNG index outside palette");
                    p={palette[sample*3],palette[sample*3+1],palette[sample*3+2],size_t(sample)<alpha.size()?alpha[sample]:uint8_t(255)};
                    break;
                case 4: p={row[i],row[i],row[i],row[i+1]}; break;
                case 6: p={row[i],row[i+1],row[i+2],row[i+3]}; break;
                }
                result.at(pass.x+x*pass.dx,pass.y+y*pass.dy)=p;
            }
            previous.swap(row);
        }
    }
    return result;
}

Json pngColorMetadata(std::span<const uint8_t> file) {
    Json chunks=Json::array();
    for (size_t pos=8;pos+12<=file.size();) {
        auto block=file.subspan(pos);
        size_t n=be32(block);
        if (n>block.size()-12) throw Error("truncated PNG color record");
        std::string kind(reinterpret_cast<const char*>(block.data()+4),4);
        if (kind=="sRGB" || kind=="iCCP" || kind=="gAMA" || kind=="cHRM" || kind=="cICP")
            chunks.push_back({{"kind",kind},{"length",n},{"sha256",hash(block.subspan(8,n))}});
        pos+=12+n;
    }
    return {{"alpha","straight"},{"source_chunks",chunks},{"preview_space","sRGB"},
            {"policy",chunks.empty()?"sRGB assumed for display":"original declarations archived; derivative does not convert samples or retain profile"}};
}

void rgbaPng(const Path& path,const Image& image,int scale) {
    int w=image.w*scale,h=image.h*scale;
    if (scale<1 || scale>4 || int64_t(w)*h>16777216 || w>16384 || h>16384) throw Error("export exceeds image budget");
    Bytes file(signature.begin(),signature.end()),header;
    append32(header,w); append32(header,h);
    header.insert(header.end(),{8,6,0,0,0});
    chunk(file,"IHDR",header);
    Bytes raw(size_t(h)*(size_t(w)*4+1));
    auto out=raw.begin();
    for (int y=0;y<h;++y) {
        *out++=0;
        for (int x=0;x<w;++x) {
            auto p=image.at(x/scale,y/scale);
            *out++=p.r; *out++=p.g; *out++=p.b; *out++=p.a;
        }
    }
    uLongf size=compressBound(raw.size());
    Bytes compressed(size);
    if (compress2(compressed.data(),&size,raw.data(),raw.size(),3)!=Z_OK) throw Error("PNG compression failed");
    compressed.resize(size);
    chunk(file,"IDAT",compressed);
    chunk(file,"IEND",{});
    std::ofstream stream(path,std::ios::binary);
    stream.write(reinterpret_cast<const char*>(file.data()),file.size());
    stream.close();
    if (!stream) throw Error("failed to write "+path.string());
}
}
