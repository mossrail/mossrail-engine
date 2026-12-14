#include "author/io.hpp"
#include "author/asset.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <limits>
#include <map>
#include <numbers>
#include <optional>
#include <set>

namespace pixel::author {
namespace {
constexpr int SW=320,SH=180;
struct V {double x{},y{},z{};};
V operator+(V a,V b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
V operator-(V a,V b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
V operator*(V a,double s){return {a.x*s,a.y*s,a.z*s};}
double dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
V unit(V a){return a*(1/std::sqrt(dot(a,a)));}
Json jv(V a){return {a.x,a.y,a.z};}
V vec(const Json& value,std::string_view path) {
    list(value,3,3,path);
    return {real(value[0],-100,100,path),real(value[1],-100,100,path),real(value[2],-100,100,path)};
}
struct Box {std::string id;V lo,hi;uint8_t material;bool solid;};
struct Billboard {V at;double width,height;Point size,pivot;std::vector<std::vector<int>> cels;int period,phase;};
bool sep(double min1,double max1,double min2,double max2){return max1<=min2+1e-8 || max2<=min1+1e-8;}
bool overlap(const Box& a,const Box& b){
    return !sep(a.lo.x,a.hi.x,b.lo.x,b.hi.x)&&!sep(a.lo.y,a.hi.y,b.lo.y,b.hi.y)&&!sep(a.lo.z,a.hi.z,b.lo.z,b.hi.z);
}
struct PixelFrame {
    std::vector<uint8_t> index;
    std::vector<double> depth;
    std::vector<uint8_t> normals;
    std::vector<uint16_t> overdraw;
    explicit PixelFrame(uint8_t i,bool debug=false):index(SW*SH,i),
        depth(SW*SH,std::numeric_limits<double>::infinity()),
        normals(debug?SW*SH*3:0),overdraw(debug?SW*SH:0){}
    bool debugging() const {return !overdraw.empty();}
    void fragment(size_t i,double z,uint8_t ink,V normal) {
        if(debugging()&&overdraw[i]<std::numeric_limits<uint16_t>::max()) ++overdraw[i];
        if(z<depth[i]-1e-9) {
            depth[i]=z;index[i]=ink;
            if(debugging()) {
                auto channel=[](double n){return uint8_t(std::lround((std::clamp(n,-1.,1.)+1.)*127.5));};
                normals[i*3]=channel(normal.x);normals[i*3+1]=channel(normal.y);normals[i*3+2]=channel(normal.z);
            }
        }
    }
};
struct Screen {double x,y,depth;};
double cross2(Screen a,Screen b,double x,double y){return (b.x-a.x)*(y-a.y)-(b.y-a.y)*(x-a.x);}
constexpr double nearZ=.17;
struct Camera {
    V eye,x,y,z;
    bool ortho;
    double f;
    V local(V v) const {auto p=v-eye;return {dot(p,x),dot(p,y),dot(p,z)};}
    Screen screen(V v) const {
        double weight=ortho?1.0:1.0/v.z;
        return {SW*.5+f*v.x*weight,SH*.5-f*v.y*weight,ortho?v.z:-weight};
    }
    void primitive(PixelFrame& frame,Screen a,Screen b,Screen c,uint8_t ink,V normal) const {
        const double total=cross2(a,b,c.x,c.y);
        if(std::abs(total)<1e-12) return;
        int left=std::max(0,int(std::floor(std::min({a.x,b.x,c.x}))));
        int right=std::min(SW,int(std::ceil(std::max({a.x,b.x,c.x}))));
        int top=std::max(0,int(std::floor(std::min({a.y,b.y,c.y}))));
        int bottom=std::min(SH,int(std::ceil(std::max({a.y,b.y,c.y}))));
        for(int y=top;y<bottom;++y) for(int x=left;x<right;++x) {
            double u=cross2(b,c,x+.5,y+.5)/total, v=cross2(c,a,x+.5,y+.5)/total, w=1-u-v;
            if(std::min({u,v,w})<-1e-9) continue;
            double depth=u*a.depth+v*b.depth+w*c.depth;
            auto i=size_t(y)*SW+x;
            frame.fragment(i,depth,ink,normal);
        }
    }
    void face(PixelFrame& frame,const std::array<V,4>& verts,uint8_t ink) const {
        std::vector<V> polygon;
        for(size_t i=0;i<4;++i) {
            V a=local(verts[i]),b=local(verts[(i+1)%4]);
            const bool first=a.z>=nearZ,second=b.z>=nearZ;
            if(first)polygon.push_back(a);
            if(first!=second)polygon.push_back(a+(b-a)*((nearZ-a.z)/(b.z-a.z)));
        }
        V normal{};
        if(frame.debugging()) {
            const auto n=cross(verts[1]-verts[0],verts[2]-verts[0]);
            if(dot(n,n)>0) normal=unit(n);
        }
        for(size_t i=1;i+1<polygon.size();++i) primitive(frame,screen(polygon[0]),screen(polygon[i]),screen(polygon[i+1]),ink,normal);
    }
};
struct CameraView {
    Camera camera;
    bool hidePlayer;
    Json normalized;
};

CameraView requestCamera(const Json& spec) {
    constexpr std::string_view path="/session/camera_view";
    only(spec,{"eye","target","projection","fov","span","hide_player"},path);
    const auto position=[&](const char* key) {
        const auto& value=required(spec,key,path);
        list(value,3,3,path);
        return V{real(value[0],-256,256,path),real(value[1],-256,256,path),
                 real(value[2],-256,256,path)};
    };
    const auto positive=[&](const char* key,double low,double high) {
        const auto& value=required(spec,key,path);
        if(!value.is_number()) throw Error("external view requires numeric fov and span",std::string(path));
        const auto n=value.get<double>();
        if(!std::isfinite(n)||n<=0) throw Error("external view requires finite positive fov and span",std::string(path));
        return std::clamp(n,low,high);
    };
    const auto eye=position("eye"),target=position("target");
    const auto delta=target-eye;
    if(dot(delta,delta)<.01*.01) throw Error("eye and target are too close",std::string(path));
    const auto projection=string(required(spec,"projection",path),path);
    if(projection!="perspective"&&projection!="orthographic")
        throw Error("unknown external view projection",std::string(path));
    const auto fov=positive("fov",25,95),span=positive("span",.25,200);
    const auto& hidden=required(spec,"hide_player",path);
    if(!hidden.is_boolean()) throw Error("hide_player must be boolean",std::string(path));
    const bool ortho=projection=="orthographic",hidePlayer=hidden.get<bool>();
    constexpr double rad=std::numbers::pi/180.;
    const auto forward=unit(delta);
    auto side=cross(V{0,1,0},forward);
    if(dot(side,side)<1e-12) side=cross(V{0,0,1},forward);
    const auto right=unit(side);
    return {{eye,right,cross(forward,right),forward,ortho,ortho?SH/span:SH*.5/std::tan(fov*.5*rad)},
            hidePlayer,{{"eye",jv(eye)},{"target",jv(target)},{"projection",projection},
                        {"fov",fov},{"span",span},{"hide_player",hidePlayer}}};
}
class Space {
public:
    std::vector<Pixel> palette;
    std::vector<std::array<uint8_t,3>> materials;
    std::vector<Box> boxes;
    std::vector<Billboard> sprites;
    std::optional<Billboard> actorSprite;
    uint8_t sky{},avatarInk{};
    int maxTicks{},tick{};
    V feet,velocity;
    double yaw=0,pitch=32,distance=7,half=.30,height=1.20,speed=4.0,jump=5.4,gravity=16.;
    bool grounded{},jumpHeld{},ortho{};
    double fov=58;
    std::string revision;
    explicit Space(const Json& root,const Path& folder) {
        only(root,{"version","palette","materials","sky","camera","boxes","player","ticks","sprites"},"");
        integer(root.at("version"),1,1,"/version");
        maxTicks=integer(root.value("ticks",Json(1800)),1,3600,"/ticks");
        const auto& source=root.at("palette");list(source,3,64,"/palette");
        for(const auto& c:source) {
            auto px=color(string(c,"/palette"));
            if(px.a!=255) throw Error("3D world palette must be opaque","/palette");
            palette.push_back(px);
        }
        sky=integer(root.value("sky",Json(0)),0,int(palette.size())-1,"/sky");
        std::map<std::string,uint8_t> ids;
        const auto& mats=root.at("materials");
        if(!mats.is_object()||mats.empty()||mats.size()>32) throw Error("expected named material ramps","/materials");
        for(const auto& [k,m]:mats.items()) {
            list(m,3,3,"/materials/"+k);
            ids[k]=uint8_t(materials.size());
            materials.push_back({uint8_t(integer(m[0],0,int(palette.size())-1,k)),uint8_t(integer(m[1],0,int(palette.size())-1,k)),
                                 uint8_t(integer(m[2],0,int(palette.size())-1,k))});
        }
        auto mat=[&](const Json& k){
            auto id=string(k,"/material");
            if(!ids.contains(id)) throw Error("unknown material","/material",id);
            return ids.at(id);
        };
        const auto& bs=root.at("boxes");list(bs,1,128,"/boxes");
        std::set<std::string> names;
        for(const auto& b:bs) {
            only(b,{"id","min","max","material","solid"},"/boxes");
            auto id=string(b.at("id"),"/boxes/id"); V lo{},hi{};
            lo=vec(b.at("min"),"/boxes/min");hi=vec(b.at("max"),"/boxes/max");
            if(!names.insert(id).second||lo.x>=hi.x||lo.y>=hi.y||lo.z>=hi.z) throw Error("duplicate id or invalid 3D bounds","/boxes",id);
            boxes.push_back({id,lo,hi,mat(b.at("material")),b.value("solid",true)});
        }
        Json sources=Json::array();
        int area=0;
        auto billboard=[&](const Json& item,V pos) {
            only(item,{"file","asset","frames","at","size","pivot","period","phase"},"/sprites");
            if(item.contains("file")==item.contains("asset"))
                throw Error("billboard requires exactly one file or asset","/sprites");
            const auto& size=item.at("size");list(size,2,2,"/sprites/size");
            int period=integer(item.value("period",Json(6)),1,600,"/sprites/period");
            int phase=integer(item.value("phase",Json(0)),0,3600,"/sprites/phase");
            std::optional<Point> artPivot;
            std::vector<Image> frames;
            if(item.contains("file")) {
                if(item.contains("frames")) throw Error("frames require an editable asset","/sprites/frames");
                auto file=dependencyPath(folder,string(item.at("file"),"/sprites/file"));
                const auto bytes=readBytes(file);
                sources.push_back(hash(bytes));
                frames.push_back(decodePng(bytes));
            } else {
                auto file=dependencyPath(folder,string(item.at("asset"),"/sprites/asset"));
                auto asset=loadAsset(file);
                sources.push_back(asset.revision());
                const auto& names=item.at("frames");list(names,1,16,"/sprites/frames");
                if(asset.size.x>256||asset.size.y>256||area+asset.size.x*asset.size.y*int(names.size())>400000)
                    throw Error("billboard raster budget exceeded","/sprites");
                for(const auto& entry:names) {
                    auto name=string(entry,"/sprites/frames");
                    auto pivot=point(asset.frame(name).at("pivot"),"/sprites/frames/pivot");
                    if(artPivot&&(artPivot->x!=pivot.x||artPivot->y!=pivot.y)) throw Error("animated billboard frames need a stable pivot","/sprites/frames/pivot",name);
                    artPivot=pivot;
                    frames.push_back(asset.composite(name));
                }
            }
            int w=frames[0].w,h=frames[0].h;
            const Point pivot=item.contains("pivot")?point(item.at("pivot"),"/sprites/pivot"):artPivot.value_or(Point{w/2,h});
            if(pivot.x<0||pivot.x>w||pivot.y<0||pivot.y>h) throw Error("billboard pivot outside image","/sprites/pivot");
            std::vector<std::vector<int>> cels;
            for(const auto& image:frames) {
                if(image.w!=w||image.h!=h||w>256||h>256||area+w*h>400000)
                    throw Error("billboard raster budget exceeded or frame size changed","/sprites");
                area+=w*h;
                std::vector<int> inks;
                for(auto c:image.pixels) {
                    if(c.a<128){inks.push_back(-1);continue;}
                    c.a=255;
                    auto i=std::ranges::find(palette,c);
                    if(i==palette.end())throw Error("visible billboard color not in palette","/sprites");
                    inks.push_back(int(i-palette.begin()));
                }
                cels.push_back(std::move(inks));
            }
            return Billboard{pos,real(size[0],.10,12,"/sprites/size"),real(size[1],.10,12,"/sprites/size"),
                             {w,h},pivot,std::move(cels),period,phase};
        };
        if(root.contains("sprites")) {
            list(root.at("sprites"),0,64,"/sprites");
            for(const auto& item:root.at("sprites")) sprites.push_back(billboard(item,vec(item.at("at"),"/sprites/at")));
        }
        const auto& pl=root.at("player");
        only(pl,{"at","material","half","height","speed","jump","gravity","sprite"},"/player");
        feet=vec(pl.at("at"),"/player/at");avatarInk=mat(pl.at("material"));
        half=real(pl.value("half",Json(half)),.1,2,"/player/half");
        height=real(pl.value("height",Json(height)),.4,4,"/player/height");
        speed=real(pl.value("speed",Json(speed)),.1,12,"/player/speed");
        jump=real(pl.value("jump",Json(jump)),.3,10,"/player/jump");
        gravity=real(pl.value("gravity",Json(gravity)),.5,40,"/player/gravity");
        if(pl.contains("sprite")) actorSprite=billboard(pl.at("sprite"),feet);
        if(hit(feet)) throw Error("player starts inside a solid","/player/at");
        if(root.contains("camera")) {
            const auto& c=root.at("camera");
            only(c,{"projection","yaw","pitch","distance","fov"},"/camera");
            auto mode=c.value("projection",std::string("perspective"));
            if(mode!="perspective"&&mode!="orthographic") throw Error("unknown camera projection","/camera/projection");
            ortho=mode=="orthographic";
            yaw=real(c.value("yaw",Json(0)),-360,360,"/camera/yaw");
            pitch=real(c.value("pitch",Json(pitch)),12,78,"/camera/pitch");
            distance=real(c.value("distance",Json(distance)),2,30,"/camera/distance");
            fov=real(c.value("fov",Json(fov)),25,95,"/camera/fov");
        }
        revision=hash(root.dump()+sources.dump());
    }
    Box player(V p) const {return {"$player",p+V{-half,0,-half},p+V{half,height,half},avatarInk,true};}
    const Box* hit(V p) const {
        auto moving=player(p);
        for(const auto& level:boxes) if(level.solid&&overlap(moving,level)) return &level;
        return nullptr;
    }
    double slide(int axis,double delta,Json& hits) {
        if(delta==0) return 0;
        auto at=[&](double weight){
            V p=feet;
            (axis==0?p.x:axis==1?p.y:p.z)+=delta*weight;
            return p;
        };
        if(auto b=hit(at(1));b) {
            double lo=0,hi=1;
            for(int k=0;k<19;++k) {
                double mid=(lo+hi)*.5;
                if(hit(at(mid))) hi=mid;else lo=mid;
            }
            feet=at(lo);
            hits.push_back({{"axis",axis},{"box",b->id}});
            return delta*lo;
        }
        feet=at(1);return delta;
    }
    Json update(int sideways,int forward,bool press,double turn) {
        Json hits=Json::array();
        constexpr double dt=1.0/60.0,rad=std::numbers::pi/180.0;
        yaw=std::remainder(yaw+turn*dt,360.0);
        V dir{std::sin(yaw*rad),0,std::cos(yaw*rad)};
        double scale=sideways&&forward?std::numbers::sqrt2/2:1;
        V planar=(dir*forward+V{dir.z,0,-dir.x}*sideways)*(speed*scale);
        bool supported=hit(feet+V{0,-.002,0})!=nullptr;
        if(supported&&press&&!jumpHeld) velocity.y=jump;
        jumpHeld=press;
        velocity.y=std::max(-30.,velocity.y-gravity*dt);
        // Each substep is shorter than the player's thinnest body component.
        int sub=std::max(1,int(std::ceil(std::max({std::abs(planar.x),std::abs(planar.z),std::abs(velocity.y)})*dt/.09)));
        double movedX=0,movedZ=0;
        for(int i=0;i<sub;++i) {
            movedX+=slide(0,planar.x*dt/sub,hits);
            movedZ+=slide(2,planar.z*dt/sub,hits);
            double want=velocity.y*dt/sub;
            if(std::abs(slide(1,want,hits)-want)>1e-9) velocity.y=0;
        }
        velocity.x=movedX/dt;velocity.z=movedZ/dt;
        grounded=velocity.y<=0&&hit(feet+V{0,-.002,0})!=nullptr;
        bool lost=feet.y<-110 || std::abs(feet.x)>130 || std::abs(feet.z)>130;
        return {{"tick",tick++},{"position",jv(feet)},{"velocity",jv(velocity)},{"grounded",grounded},{"hits",hits},{"yaw",yaw},{"outside_world",lost}};
    }
    Camera camera() const {
        constexpr double rad=std::numbers::pi/180.0;
        V target=feet+V{0,height*.55,0};
        V dir{std::sin(yaw*rad)*std::cos(pitch*rad),-std::sin(pitch*rad),std::cos(yaw*rad)*std::cos(pitch*rad)};
        V xr=unit(cross(V{0,1,0},dir));
        return {target-dir*distance,xr,cross(dir,xr),dir,ortho,ortho?SH/distance:SH*.5/std::tan(fov*.5*rad)};
    }
    PixelFrame render(bool debug=false,const CameraView* view=nullptr) const {
        PixelFrame frame(sky,debug);auto c=view?view->camera:camera();
        auto draw=[&](const Box& b) {
            auto a=b.lo,z=b.hi;
            std::array<V,8> v={a,{z.x,a.y,a.z},{z.x,z.y,a.z},{a.x,z.y,a.z},{a.x,a.y,z.z},{z.x,a.y,z.z},z,{a.x,z.y,z.z}};
            constexpr int f[6][4]={{0,3,2,1},{4,5,6,7},{0,4,7,3},{1,2,6,5},{0,1,5,4},{3,7,6,2}};
            constexpr int shades[6]={1,0,1,0,0,2};
            for(int i=0;i<6;++i)c.face(frame,{v[f[i][0]],v[f[i][1]],v[f[i][2]],v[f[i][3]]},materials[b.material][shades[i]]);
        };
        for(const auto& b:boxes) draw(b);
        auto show=[&](const Billboard& sprite,V at) {
            const auto origin=c.local(at);
            if(origin.z<nearZ)return;
            auto anchor=c.screen(origin);
            const double multiplier=c.ortho?c.f:c.f/origin.z;
            const double w=sprite.width*multiplier,h=sprite.height*multiplier;
            const auto& cell=sprite.cels[(std::max(0,tick-1)+sprite.phase)/sprite.period%sprite.cels.size()];
            const double left=anchor.x-w*sprite.pivot.x/sprite.size.x,top=anchor.y-h*sprite.pivot.y/sprite.size.y;
            for(int y=std::max(0,int(std::floor(top)));y<std::min(SH,int(std::ceil(top+h)));++y)
                for(int x=std::max(0,int(std::floor(left)));x<std::min(SW,int(std::ceil(left+w)));++x) {
                    const double u=(x+.5-left)/w,v=(y+.5-top)/h;
                    if(u<0||u>=1||v<0||v>=1)continue;
                    int ink=cell[size_t(v*sprite.size.y)*sprite.size.x+size_t(u*sprite.size.x)];
                    size_t i=size_t(y)*SW+x;
                    if(ink>=0)frame.fragment(i,anchor.depth,uint8_t(ink),c.z*(-1));
                }
        };
        if(!view||!view->hidePlayer) {
            if(actorSprite)show(*actorSprite,feet);else draw(player(feet));
        }
        for(const auto& sprite:sprites)show(sprite,sprite.at);
        return frame;
    }
};
std::string base64_3d(const std::vector<uint8_t>& bytes) {
    constexpr std::string_view chars="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string answer;answer.reserve((bytes.size()+2)/3*4);
    for(size_t i=0;i<bytes.size();i+=3) {
        bool b=i+1<bytes.size(),c=i+2<bytes.size();
        unsigned v=(unsigned(bytes[i])<<16)|(b?unsigned(bytes[i+1])<<8:0)|(c?bytes[i+2]:0);
        answer+=chars[(v>>18)&63];answer+=chars[(v>>12)&63];answer+=b?chars[(v>>6)&63]:'=';answer+=c?chars[v&63]:'=';
    }
    return answer;
}
Json debugBuffers(const PixelFrame& frame,bool orthographic) {
    std::vector<uint8_t> depth(frame.depth.size()),overdraw(frame.depth.size());
    auto linear=[orthographic](double z){return orthographic?z:-1./z;};
    double lo=std::numeric_limits<double>::infinity(),hi=-lo;
    for(const double z:frame.depth) if(std::isfinite(z)) {
        const double value=linear(z);
        if(std::isfinite(value)){lo=std::min(lo,value);hi=std::max(hi,value);}
    }
    for(size_t i=0;i<frame.depth.size();++i) {
        if(std::isfinite(frame.depth[i])) {
            const double value=linear(frame.depth[i]);
            if(std::isfinite(value))depth[i]=uint8_t(hi>lo?1+std::lround(std::clamp((value-lo)/(hi-lo),0.,1.)*254):1);
        }
        overdraw[i]=uint8_t(std::min<uint16_t>(frame.overdraw[i],255));
    }
    return {{"size",{SW,SH}},{"depth_min",std::isfinite(lo)?Json(lo):Json(nullptr)},
            {"depth_max",std::isfinite(hi)?Json(hi):Json(nullptr)},{"depth_u8",base64_3d(depth)},
            {"normal_rgb8",base64_3d(frame.normals)},{"overdraw_u8",base64_3d(overdraw)}};
}
bool valid(std::string_view input){
    constexpr std::array<std::string_view,13> values={"idle","n","ne","e","se","s","sw","w","nw","jump","turn_left","turn_right","interact"};
    return std::ranges::find(values,input)!=values.end();
}
}
void runSpace(const Path& path,const Path& out) {
    Space world(readJson(path),path.parent_path());
    if(!out.empty()&&std::filesystem::exists(out)) throw Error("new output directory required","/out");
    auto output=[](const Json& text){std::cout<<text.dump()<<std::endl;};
    Json palette=Json::array(),history=Json::array(),inputs=Json::array();
    for(auto c:world.palette)palette.push_back({c.r,c.g,c.b});
    output({{"ok",true},{"protocol",1},{"size",{SW,SH}},{"palette",palette},{"tick_hz",60},{"audio_hz",48000},{"max_ticks",world.maxTicks},{"dimension",3}});
    bool finished=false;
    while(!finished) {
        std::string line;
        for(char c;std::cin.get(c)&&c!='\n';) {if(line.size()>=2048)throw Error("request too long","/session");line+=c;}
        if(line.empty()&&!std::cin)break;
        if(line.empty())continue;
        try {
            auto q=Json::parse(line);
            if(q.is_object()&&q.contains("action")&&q["action"]=="camera-view") {
                only(q,{"action","camera_view"},"/session");
                const auto view=requestCamera(required(q,"camera_view","/session"));
                const auto raster=world.render(false,&view);
                output({{"ok",true},{"indexed_frame",base64_3d(raster.index)},{"next_tick",world.tick},
                        {"camera",view.normalized}});
                continue;
            }
            only(q,{"action","ticks","frame","audio","end","turn","jump","debug"},"/session");
            if(q.value("end",false)){output({{"ok",true},{"end",true},{"tick",world.tick}});break;}
            auto action=string(q.at("action"),"/session/action");
            if(!valid(action))throw Error("unknown 3D action","/session/action");
            int ticks=integer(q.value("ticks",Json(1)),1,120,"/session/ticks");
            if(world.tick+ticks>world.maxTicks)throw Error("session tick budget exceeded","/session/ticks");
            const int x=(action.find('e')!=std::string::npos&&action.size()<=2)-(action.find('w')!=std::string::npos&&action.size()<=2),
                      z=(action.starts_with('n')?1:action.size()<=2&&action.starts_with('s')?-1:0);
            const bool jumping=q.value("jump",action=="jump");
            const double turn=real(q.value("turn",Json(action=="turn_left"?-95:action=="turn_right"?95:0)),-180,180,"/session/turn");
            const bool frame=q.value("frame",true),debug=q.value("debug",false);
            Json state;
            for(int i=0;i<ticks;++i) {
                state=world.update(x,z,jumping,turn);
                if(!out.empty())history.push_back(state);
                if(state.at("outside_world").get<bool>()) {finished=true;break;}
            }
            if(!out.empty())inputs.push_back(q);
            finished|=world.tick==world.maxTicks;
            Json result={{"ok",true},{"state",state},{"complete",finished},{"next_tick",world.tick}};
            if(frame||debug) {
                const auto raster=world.render(debug);
                if(frame)result["indexed_frame"]=base64_3d(raster.index);
                if(debug)result["debug_buffers"]=debugBuffers(raster,world.ortho);
            }
            output(result);
        } catch(const std::exception& e){output({{"ok",false},{"error",e.what()},{"next_tick",world.tick}});}
    }
    if(!out.empty())bundle(out,[&](const Path& dir){
        std::string trace,commands;
        for(const auto& row:history)trace+=row.dump()+"\n";
        for(const auto& row:inputs)commands+=row.dump()+"\n";
        atomicFile(dir/"trace.jsonl",trace);
        atomicFile(dir/"commands.jsonl",commands);
        atomicFile(dir/"session.json",Json{{"world_revision",world.revision},{"ticks",world.tick},{"projection",world.ortho?"orthographic":"perspective"}}.dump(2)+"\n");
        auto frame=world.render();
        Image img(SW,SH);
        for(size_t i=0;i<img.pixels.size();++i) img.pixels[i]=world.palette[frame.index[i]];
        rgbaPng(dir/"last.png",img);
    });
}
}

