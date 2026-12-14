#include "author/ui.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <set>

namespace pixel::author {
namespace {
std::string textValue(const Json& n,const Json& tokens) {
    if (!n.contains("bind")) return n.value("text",std::string{});
    auto key=n["bind"].get<std::string>();
    if (!tokens.contains(key)) return {};
    const auto& token=tokens[key];
    return token.is_string()?token.get<std::string>():token.dump();
}
int coordinate(int size,int extent,int delta,const Json& node,std::string_view field) {
    auto anchor=node.value(std::string(field),std::string("start"));
    if (anchor=="start") return delta;
    if (anchor=="center") return (size-extent)/2+delta;
    return size-extent+delta;
}
int tileAxis(int pos,int extent,int src,int start,int end) {
    if (pos<start) return pos;
    if (pos>=extent-end) return src-(extent-pos);
    return start+(pos-start)%(src-start-end);
}
struct Wrapped {std::vector<std::string> lines;bool clipped{};};
Wrapped wrap(const BitmapFont& font,std::string text,int width,int limit) {
    Wrapped result;
    auto& lines=result.lines;
    while (!text.empty() && int(lines.size())<limit) {
        size_t end=0, preferred=0;
        auto count=graphemeCount(text);
        for (int i=1;i<=count;++i) {
            auto prefix=graphemePrefix(text,i);
            if (prefix.back()=='\n' || font.measure(prefix)>width) break;
            end=prefix.size();
            if (prefix.back()==' ') preferred=end;
        }
        if (!end && text.front()!='\n') end=graphemePrefix(text,1).size();
        if (end<text.size() && text[end]!='\n' && preferred) end=preferred;
        auto line=text.substr(0,end);
        while (!line.empty()&&line.back()==' ') line.pop_back();
        result.clipped|=font.measure(line)>width;
        lines.push_back(std::move(line));
        text.erase(0,end);
        if (!text.empty() && text.front()=='\n') text.erase(0,1);
        while (!text.empty() && text.front()==' ') text.erase(0,1);
    }
    result.clipped|=!text.empty();
    return result;
}
}
Interface::Interface(const Path& file)
    :font([&]{
        auto d=readJson(file);
        return dependencyPath(file.parent_path(),string(required(d,"font",""),"/font"));
    }()) {
    auto d=readJson(file);
    only(d,{"version","font","colors","skins","images","views","safe_area"},"");
    integer(required(d,"version",""),1,1,"/version");
    auto palette=required(d,"colors","");
    if (!palette.is_object() || palette.size()>48) throw Error("invalid interface colors","/colors");
    for (const auto& [id,spec]:palette.items()) colors.emplace(id,color(string(spec,"/colors")));
    auto assets=d.value("images",Json::object());
    auto pieces=d.value("skins",Json::object());
    if (!assets.is_object()||assets.size()>32||!pieces.is_object()||pieces.size()>16)
        throw Error("too many or invalid interface resources","/images");
    for (const auto& [id,target]:assets.items()) art.emplace(id,readPng(dependencyPath(file.parent_path(),string(target,"/images"))));
    for (const auto& [id,skin]:pieces.items()) {
        only(skin,{"file","border"},"/skins");
        auto im=readPng(dependencyPath(file.parent_path(),string(skin.at("file"),"/skins/file")));
        const auto& border=skin.at("border");
        list(border,4,4,"/skins/border");
        int l=integer(border[0],0,im.w-1,"/skins/border"), t=integer(border[1],0,im.h-1,"/skins/border");
        int r=integer(border[2],0,im.w-l-1,"/skins/border"), b=integer(border[3],0,im.h-t-1,"/skins/border");
        skins.emplace(id,Skin{std::move(im),l,t,r,b});
    }
    if (d.contains("safe_area")) {
        list(d["safe_area"],4,4,"/safe_area");
        for (int i=0;i<4;++i) margins[i]=integer(d["safe_area"][i],0,96,"/safe_area");
    }
    views=required(d,"views","");
    if (!views.is_object()||views.empty()||views.size()>24) throw Error("invalid interface views","/views");
    for (const auto& [name,nodes]:views.items()) {
        list(nodes,1,80,"/views/"+name);
        std::set<std::string> ids;
        for (const auto& item:nodes) {
            only(item,{"id","kind","x","y","at","size","text","bind","color","skin","image","scale","lines",
                       "align","orientation","action","when","states","frames","reveal"},"/views/"+name);
            auto id=string(item.at("id"),"/views/id");
            if (!ids.insert(id).second) throw Error("duplicate interface id","/views/id",id);
            for (auto axis:{"x","y"}) {
                auto anchor=item.value(axis,std::string("start"));
                if (anchor!="start"&&anchor!="center"&&anchor!="end") throw Error("unknown interface anchor","/views",id);
            }
            auto orientation=item.value("orientation",std::string("both"));
            if (orientation!="both"&&orientation!="portrait"&&orientation!="landscape") throw Error("invalid orientation","/views",id);
            auto size=point(item.at("size"),"/views/size");point(item.at("at"),"/views/at");
            if (size.x<1||size.y<1||size.x>640||size.y>640) throw Error("interface element size outside budget","/views/size",id);
            auto kind=string(item.at("kind"),"/views/kind");
            if (item.contains("frames")) {
                if (kind!="image") throw Error("frames require an image node","/views/frames",id);
                list(item["frames"],1,32,"/views/frames");
                for (const auto& frame:item["frames"])
                    if (!art.contains(string(frame,"/views/frames"))) throw Error("unknown image frame","/views/frames",id);
            }
            if (item.contains("states")) {
                if (!item.contains("action") || !item["states"].is_object()) throw Error("states require action","/views/states",id);
                for (const auto& [state,variant]:item["states"].items()) {
                    if (state!="idle" && state!="hover" && state!="focus" && state!="confirm")
                        throw Error("unknown widget state","/views/states",id);
                    only(variant,{"skin","color","image"},"/views/states");
                    if (variant.contains("skin")) {
                        const auto& skin=skins.at(string(variant["skin"],"/views/states/skin"));
                        if (kind!="panel" || size.x<=skin.left+skin.right || size.y<=skin.top+skin.bottom)
                            throw Error("state skin does not fit panel","/views/states/skin",id);
                    }
                    if (variant.contains("color") && !colors.contains(string(variant["color"],"/views/states/color")))
                        throw Error("unknown state color","/views/states/color",id);
                    if (variant.contains("image") && !art.contains(string(variant["image"],"/views/states/image")))
                        throw Error("unknown state image","/views/states/image",id);
                }
            }
            if (kind=="image" && !art.contains(item.at("image").get<std::string>())) throw Error("unknown interface image","/views/image",id);
            else if (kind=="panel") {
                const auto& skin=skins.at(item.at("skin").get<std::string>());
                if (size.x<skin.left+skin.right+1||size.y<skin.top+skin.bottom+1)
                    throw Error("panel smaller than fixed borders","/views/size",id);
            } else if (kind=="text"||kind=="rule") {
                colors.at(item.at("color").get<std::string>());
                integer(item.value("scale",Json(1)),1,4,"/views/scale");
                integer(item.value("lines",Json(1)),1,12,"/views/lines");
                if (auto align=item.value("align",std::string("start"));align!="start"&&align!="center"&&align!="end")
                    throw Error("invalid text alignment","/views/align",id);
            } else if (kind!="image") throw Error("unknown interface node","/views/kind",id);
        }
    }
}
Json Interface::layout(std::string_view view,Point vp,const Json& tokens) const {
    Json result=Json::array();
    if (!views.contains(view)) return result;
    bool vertical=vp.y>vp.x;
    for (const auto& item:views.at(view)) {
        auto orientation=item.value("orientation",std::string("both"));
        if (orientation!="both" && (orientation=="portrait")!=vertical) continue;
        if (item.contains("when") && !tokens.value(item.at("when").get<std::string>(),false)) continue;
        auto size=point(item.at("size"),"/views/size");
        auto offset=point(item.at("at"),"/views/at");
        int x=margins[0]+coordinate(vp.x-margins[0]-margins[2],size.x,offset.x,item,"x");
        int y=margins[1]+coordinate(vp.y-margins[1]-margins[3],size.y,offset.y,item,"y");
        Json placed=item;
        placed["rect"]={x,y,size.x,size.y};
        if (item.contains("action")) {
            auto action=item["action"].get<std::string>();
            auto state=action==tokens.value("confirmed",std::string{})?"confirm":
                action==tokens.value("hover",std::string{})?"hover":
                action==tokens.value("focus",std::string{})?"focus":"idle";
            placed["state"]=state;
            if (item.contains("states") && item["states"].contains(state)) placed.update(item["states"][state]);
        }
        if (item.at("kind")=="image" && item.contains("frames")) {
            const auto& frames=item["frames"];
            int clock=integer(tokens.value("clock",Json(0)),0,2000000,"/tokens/clock");
            size_t i=tokens.value("reduced_motion",false)?0:(clock/8)%frames.size();
            placed["image"]=frames[i];
        }
        if (item.at("kind")=="text") {
            auto value=normalizePortuguese(textValue(item,tokens));
            if (item.value("reveal",false) && !tokens.value("skip",false)) {
                int limit=integer(tokens.value("visible",Json(16384)),0,16384,"/tokens/visible");
                value=std::string(graphemePrefix(value,limit));
            }
            auto scale=placed.value("scale",1);
            auto baseline=font.lineHeight()*scale;
            auto rendered=wrap(font,value,std::clamp(size.x/scale,1,width),
                               std::min(placed.value("lines",1),(size.y+baseline-1)/baseline));
            for (size_t i=0;i<rendered.lines.size();++i)
                rendered.clipped|=int(i)*baseline+font.inkHeight(rendered.lines[i])*scale>size.y;
            placed["resolved"]=value;
            placed["text_clipped"]=rendered.clipped;
            placed["text_lines"]=std::move(rendered.lines);
        }
        result.push_back(std::move(placed));
    }
    return result;
}
Json Interface::interact(std::string_view view,Point viewport,Json tokens,std::string_view input,Point touch) const {
    auto nodes=layout(view,viewport,tokens);
    std::vector<std::string> actions;
    std::string hit;
    for (const auto& node:nodes) if (node.contains("action")) {
        auto id=node["action"].get<std::string>();
        if (std::ranges::find(actions,id)==actions.end()) actions.push_back(id);
        auto r=node["rect"].get<std::array<int,4>>();
        if (touch.x>=r[0] && touch.y>=r[1] && touch.x<r[0]+r[2] && touch.y<r[1]+r[3]) hit=id;
    }
    tokens.erase("confirmed");
    auto selected=tokens.value("focus",std::string{});
    auto it=std::ranges::find(actions,selected);
    if ((input=="next" || input=="previous") && !actions.empty()) {
        int step=input=="next"?1:-1;
        int n=actions.size(), i=it==actions.end()?(step==1?-1:0):int(it-actions.begin());
        tokens["focus"]=actions[(i+step+n)%n];
    } else if (input=="touch" && !hit.empty()) {
        tokens["focus"]=hit;
        tokens["confirmed"]=hit;
    } else if (input=="hover") tokens["hover"]=hit;
    else if (input=="confirm" && it!=actions.end()) tokens["confirmed"]=selected;
    else if (input!="none" && input!="touch" && input!="confirm" && input!="next" && input!="previous")
        throw Error("unknown UI input","/input");
    return {{"focus_order",actions},{"tokens",tokens},{"nodes",layout(view,viewport,tokens)}};
}
bool Interface::safe(const Json& nodes,Point viewport) const {
    return !nodes.empty() && std::ranges::all_of(nodes,[&](const auto& n){
        auto r=n.at("rect").template get<std::array<int,4>>();
        return r[0]>=margins[0] && r[1]>=margins[1] && r[0]+r[2]<=viewport.x-margins[2] && r[1]+r[3]<=viewport.y-margins[3];
    });
}
void Interface::draw(Image& dest,std::string_view view,const Json& tokens) const {
    for (const auto& node:layout(view,{dest.w,dest.h},tokens)) {
        const auto rect=node.at("rect");
        int x=rect[0],y=rect[1],w=rect[2],h=rect[3];
        const auto kind=node.at("kind").get<std::string>();
        auto put=[&](int u,int v,Pixel color){
            int px=x+u,py=y+v;
            if (px>=0 && py>=0 && px<dest.w && py<dest.h && color.a)
                dest.at(px,py)=sourceOver(color,dest.at(px,py));
        };
        if (kind=="panel"||kind=="image"||kind=="rule") {
            const Skin* skin=kind=="panel"? &skins.at(node["skin"].get<std::string>()):nullptr;
            const Image* img=kind=="image"? &art.at(node["image"].get<std::string>()):nullptr;
            // Native-size images are centered with integer scaling. Panels tile the middle.
            int scale=img?std::max(1,std::min(w/img->w,h/img->h)):1;
            auto solid=kind=="rule"?colors.at(node["color"].get<std::string>()):Pixel{};
            for (int v=0;v<h;++v) for (int u=0;u<w;++u) {
                if (skin) put(u,v,skin->atlas.at(tileAxis(u,w,skin->atlas.w,skin->left,skin->right),
                                                 tileAxis(v,h,skin->atlas.h,skin->top,skin->bottom)));
                else if (img) {
                    int mx=u-(w-img->w*scale)/2,my=v-(h-img->h*scale)/2;
                    if (mx>=0&&my>=0&&mx<img->w*scale&&my<img->h*scale) put(u,v,img->at(mx/scale,my/scale));
                } else put(u,v,solid);
            }
            continue;
        }
        auto ink=colors.at(node["color"].get<std::string>());
        int scale=node.value("scale",1);
        int columns=std::clamp(w/scale,1,width);
        auto lines=node["text_lines"].get<std::vector<std::string>>();
        auto align=node.value("align",std::string("start"));
        int baseline=0;
        for (auto& line:lines) {
            if (baseline>=h) break;
            int measured=font.measure(line)*scale;
            int pad=align=="center"?(w-measured)/2:align=="end"?w-measured:0;
            Canvas mask(0);
            font.draw(mask,{0,0},line,1,columns,font.lineHeight());
            for (int v=0;v<font.lineHeight();++v) for (int u=0;u<columns;++u) {
                if (!mask.pixels[v*width+u]) continue;
                for (int j=0;j<scale;++j) for (int i=0;i<scale;++i) {
                    int dx=pad+u*scale+i,dy=baseline+v*scale+j;
                    if (dx>=0 && dx<w && dy<h) put(dx,dy,ink);
                }
            }
            baseline+=font.lineHeight()*scale;
        }
    }
}
}
