#include "navigation/grid.hpp"
#include <nlohmann/json.hpp>
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iterator>
#include <queue>
#include <stdexcept>
#include <tuple>
namespace pixel::navigation {
constexpr int limit=512, cardinal=1000, diagonalCost=1414;
Path findPath(const Map& map, Point start, Point goal, Diagonal diagonal, TieBreak tie) {
    if(map.empty() || map.size()>limit || map.front().empty() || map.front().size()>limit)
        throw std::invalid_argument("expected grid with 1..512 rows and columns");
    const int w=int(map.front().size()), h=int(map.size());
    for(const auto& row:map)
        if(int(row.size())!=w) throw std::invalid_argument("grid rows must have equal length");
    auto free=[&](int x,int y){return x>=0&&y>=0&&x<w&&y<h&&map[y][x]==0;};
    if(!free(start.x,start.y)||!free(goal.x,goal.y)) return {};
    const int source=start.y*w+start.x, target=goal.y*w+goal.x;
    auto heuristic=[&](int x,int y){
        int a=std::abs(goal.x-x), b=std::abs(goal.y-y);
        return diagonal==Diagonal::never ? cardinal*(a+b) :
            diagonalCost*std::min(a,b)+cardinal*std::abs(a-b);
    };
    // Among equal f, preferring larger g reduces expansions in open plateaus.
    // Keep the original order when called by existing scenes/replays.
    const int costSign=tie==TieBreak::preferGoal?-1:1;
    using Entry=std::tuple<int,int,int>; // f score, signed g, row-major tie break.
    std::priority_queue<Entry,std::vector<Entry>,std::greater<Entry>> open;
    std::vector<int> distance(w*h,1'000'000'000), parent(w*h,-1);
    distance[source]=0; open.emplace(heuristic(start.x,start.y),0,source);
    constexpr std::array<Point,8> directions={{{1,0},{0,1},{-1,0},{0,-1},{1,1},{-1,1},{1,-1},{-1,-1}}};
    while(!open.empty()) {
        auto [score,order,id]=open.top();open.pop();
        const int cost=order*costSign;
        if(cost!=distance[id]) continue;
        if(id==target) {
            Path result{{},cost};
            for(int n=target;n!=-1;n=parent[n]) result.cells.push_back({n%w,n/w});
            std::reverse(result.cells.begin(),result.cells.end());return result;
        }
        const int x=id%w,y=id/w;
        for(const auto [dx,dy]:directions) {
            const bool diag=dx!=0&&dy!=0;
            if(!free(x+dx,y+dy)) continue;
            if(diag&&(diagonal==Diagonal::never||!free(x+dx,y)||!free(x,y+dy))) continue;
            const int next=(y+dy)*w+x+dx, g=cost+(diag?diagonalCost:cardinal);
            if(g>=distance[next]) continue;
            distance[next]=g;parent[next]=id;open.emplace(g+heuristic(x+dx,y+dy),g*costSign,next);
        }
    }
    return {};
}
int main(int argc,char**argv) {
    using Json=nlohmann::json;
    if(argc==2 || (argc==3&&std::string_view(argv[2])=="--help")) {
        std::cout<<"engine navigation path GRID.json\n";return 0;
    }
    try {
        if(argc!=4 || std::string_view(argv[2])!="path") throw std::invalid_argument("expected navigation path GRID.json");
        std::ifstream file(argv[3],std::ios::binary|std::ios::ate);
        if(!file||file.tellg()>1024*1024) throw std::invalid_argument("expected readable JSON up to 1 MiB");
        file.seekg(0);
        auto j=Json::parse(file);
        const auto rows=j.at("grid").get<std::vector<std::string>>();
        if(rows.empty()||rows.size()>limit) throw std::invalid_argument("expected 1..512 rows");
        Map map;
        for(const auto& row:rows) {
            if(row.empty()||row.size()>limit) throw std::invalid_argument("expected 1..512 columns");
            auto& r=map.emplace_back();
            for(char c:row) {
                if(c!='.'&&c!='#') throw std::invalid_argument("grid symbols: . and #");
                r.push_back(c=='#');
            }
        }
        auto point=[&](const char* key) {
            const auto& p=j.at(key);
            if(!p.is_array()||p.size()!=2||!p[0].is_number_integer()||!p[1].is_number_integer())
                throw std::invalid_argument("expected point as [integer,integer]");
            for(const auto& n:p)
                if((n.is_number_unsigned()&&n.get<uint64_t>()>limit)||n.get<int64_t>()< -limit||n.get<int64_t>()>limit)
                    throw std::invalid_argument("point outside supported coordinate range");
            return Point{p[0].get<int>(),p[1].get<int>()};
        };
        const auto mode=j.value("diagonal",std::string("never"));
        if(mode!="never"&&mode!="no_corner_cut") throw std::invalid_argument("unknown diagonal mode");
        const auto tie=j.value("tie_break",std::string("legacy"));
        if(tie!="legacy"&&tie!="prefer_goal") throw std::invalid_argument("unknown tie break strategy");
        const auto path=findPath(map,point("start"),point("goal"),mode=="never"?Diagonal::never:Diagonal::noCornerCut,
                                 tie=="legacy"?TieBreak::legacy:TieBreak::preferGoal);
        Json cells=Json::array();
        for(auto [x,y]:path.cells) cells.push_back(Json::array({x,y}));
        std::cout<<Json{{"found",!path.cells.empty()},{"cost",path.cost},{"cells",cells}}.dump()<<'\n';
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<Json{{"code","navigation_input"},{"message",e.what()}}.dump()<<'\n';return 1;
    }
}
}
