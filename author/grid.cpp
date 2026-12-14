#include "author/io.hpp"
#include <array>
#include <algorithm>

namespace pixel::author {
namespace {
using Board=std::array<int,9>;
constexpr int positions=19683;
constexpr std::array<std::array<int,3>,8> lines{{{0,1,2},{3,4,5},{6,7,8},{0,3,6},{1,4,7},{2,5,8},{0,4,8},{2,4,6}}};
constexpr std::array<int,9> power{6561,2187,729,243,81,27,9,3,1};
int lineOf(const Board& b){
    for(size_t i=0;i<lines.size();++i) {
        auto [a,c,d]=lines[i];
        if(b[a] && b[a]==b[c] && b[c]==b[d]) return int(i);
    }
    return -1;
}
int threats(const Board& b,int mark) {
    int mask=0;
    for(const auto& line:lines){
        int n=0,e=-1;
        for(int i:line) if(b[i]==mark) ++n; else if(!b[i]) e=i;
        if(n==2 && e>=0) mask|=1<<e;
    }
    return mask;
}
Board decode(int key){
    Board b{};
    for(int i=8;i>=0;--i){b[i]=key%3;key/=3;}
    return b;
}
}
// Build-time compiler output is deterministic and usable offline by a browser.
Json compileGrid(const Path& config,const Path& out){
    const auto data=readJson(config);
    only(data,{"version","layout"},"");
    integer(data.at("version"),1,1,"/version");
    if(data.at("layout")!="3x3-v1")throw Error("unknown grid layout","/layout");
    struct Row {std::array<int,2> score{};int line{},x{},o{};};
    std::vector<Row> rows(positions);
    for(int k=positions-1;k>=0;--k){
        const auto b=decode(k);
        auto& row=rows[k];
        row.line=lineOf(b);
        row.x=threats(b,1);row.o=threats(b,2);
        if(row.line>=0){
            const int winner=b[lines[row.line][0]];
            row.score={winner==1?1:-1,winner==2?1:-1};
        } else if(std::ranges::find(b,0)!=b.end()){
            for(int m=1;m<=2;++m){
                int best=-1;
                for(int i=0;i<9;++i)if(!b[i])
                    best=std::max(best,-rows[k+m*power[i]].score[2-m]);
                row.score[m-1]=best;
            }
        }
    }
    // Deduplicate result tuples, then encode flat two-byte index per board.
    std::map<std::array<int,5>,int> lookup;
    Json dictionary=Json::array();
    constexpr std::string_view digits="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string keys;
    keys.reserve(rows.size()*3);
    for(const auto& row:rows){
        std::array k{row.line,row.x,row.o,row.score[0],row.score[1]};
        auto [entry,inserted]=lookup.try_emplace(k,int(dictionary.size()));
        if(inserted)dictionary.push_back(k);
        const int i=entry->second;
        if(i>=4096) throw Error("grid dictionary exceeds wire width");
        keys+=digits[i>>6];
        keys+=digits[i&63];
    }
    Json payload{{"version",1},{"layout","3x3-v1"},{"positions",positions},{"lines",lines},
                 {"alphabet",digits},{"dict",dictionary},{"keys",keys}};
    const std::string bytes=payload.dump()+"\n";
    atomicFile(out,bytes);
    return {{"positions",positions},{"dictionary",dictionary.size()},{"sha256",hash(bytes)}};
}
}
