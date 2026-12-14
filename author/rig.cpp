#include "author/rig.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <set>

namespace pixel::author {
namespace {
constexpr double rad=std::numbers::pi/180;
Vec add(Vec a,Vec b) {return {a.x+b.x,a.y+b.y};}
Vec sub(Vec a,Vec b) {return {a.x-b.x,a.y-b.y};}
Vec rotate(Vec p,double angle) {
    auto c=std::cos(angle*rad),s=std::sin(angle*rad);
    return {c*p.x-s*p.y,s*p.x+c*p.y};
}
Vec coords(const Json& value,std::string_view path) {
    list(value,2,2,path);
    return {real(value[0],-8192,8192,path),real(value[1],-8192,8192,path)};
}
double cross(Vec a,Vec b) {return a.x*b.y-a.y*b.x;}
Point screen(Vec p,Point camera={}) {return {int(std::lround(p.x))-camera.x,int(std::lround(p.y))-camera.y};}
int effective(const Json& clip,int f) {
    int count=clip.at("ticks").get<int>();
    return clip.value("loop",false)?f%count:std::min(f,count-1);
}
void keysValid(const Json& keys,int count,std::string_view path) {
    list(keys,1,256,path);
    int previous=-1;
    for (const auto& k:keys) {
        int t=integer(required(k,"tick",path),0,count-1,path);
        if (t<=previous) throw Error("keys must be strictly increasing",std::string(path));
        previous=t;
        auto curve=k.value("curve",std::string("linear"));
        if (curve!="step" && curve!="linear" && curve!="ease") throw Error("unknown curve",std::string(path));
    }
}
Json rigDefinition(const Path& path,Json& sources,std::set<Path>& visiting) {
    auto key=std::filesystem::canonical(path);
    if (visiting.size()>=16 || !visiting.insert(key).second) throw Error("cyclic or too deep rig inheritance","/extends");
    auto node=readJson(path);
    integer(required(node,"version",""),1,1,"/version");
    Json merged=Json::object();
    if (node.contains("extends")) {
        auto parent=Path(string(node["extends"],"/extends"));
        if (parent.has_parent_path() || parent=="." || parent=="..") throw Error("rig inheritance requires a sibling filename","/extends");
        merged=rigDefinition(dependencyPath(path.parent_path(),parent.generic_string()),sources,visiting);
        node.erase("extends");
    }
    auto patches=node.value("part_overrides",Json::object());
    node.erase("part_overrides");
    merged.update(node,true);
    if (!patches.is_object()) throw Error("expected part override map","/part_overrides");
    for (const auto& [id,patch]:patches.items()) {
        auto& parts=merged.at("parts");
        auto part=std::ranges::find_if(parts,[&](const auto& part){return part.at("id")==id;});
        if (part==parts.end()) throw Error("unknown inherited rig part","/part_overrides/"+id);
        if (!patch.is_object() || patch.contains("id")) throw Error("invalid rig part override","/part_overrides/"+id);
        part->update(patch,true);
    }
    sources.push_back({{"file",path.filename().string()},{"sha256",hash(readBytes(path))}});
    visiting.erase(key);
    return merged;
}

void line(Canvas& canvas,Point a,Point b,int color) {
    int steps=std::max({1,std::abs(a.x-b.x),std::abs(a.y-b.y)});
    for (int i=0;i<=steps;++i) canvas.put(std::lround(std::lerp(a.x,b.x,double(i)/steps)),
                                           std::lround(std::lerp(a.y,b.y,double(i)/steps)),color);
}
}
Json interpolate(const Json& keys,int tick,std::string_view field,Json fallback) {
    const Json* old=nullptr;
    const Json* next=nullptr;
    for (const auto& key:keys) {
        if (!key.contains(field)) continue;
        if (key.at("tick").get<int>()>tick) {next=&key;break;}
        old=&key;
    }
    if (!old) return fallback;
    const auto& value=old->at(field);
    if (!next || old->value("curve",std::string("linear"))=="step") return value;
    int a=old->at("tick"),b=next->at("tick");
    double fraction=double(tick-a)/(b-a);
    if (old->value("curve",std::string{})=="ease") fraction*=fraction*(3-2*fraction);
    auto blend=[&](const Json& x,const Json& y){return x.is_number() && y.is_number()?Json(std::lerp(x.get<double>(),y.get<double>(),fraction)):x;};
    if (value.is_array()) {
        auto result=value;
        const auto& other=next->at(field);
        if (other.is_array() && other.size()==value.size())
            for (size_t i=0;i<value.size();++i) result[i]=blend(value[i],other[i]);
        return result;
    }
    return blend(value,next->at(field));
}

Rig::Rig(const Path& path) {
    sources=Json::array();
    std::set<Path> visiting;
    auto data=rigDefinition(path,sources,visiting);
    only(data,{"version","family","assets","bones","parts","anchors","boxes","clips"},"");
    integer(required(data,"version",""),1,1,"/version");
    const auto& family=string(required(data,"family",""),"/family");
    if (family!="biped" && family!="quadruped" && family!="bird" && family!="serpent") throw Error("unknown rig family","/family");
    const auto& assets=required(data,"assets","");
    if (!assets.is_object() || assets.empty() || assets.size()>32) throw Error("invalid asset map","/assets");
    for (const auto& [id,file]:assets.items()) {
        auto source=dependencyPath(path.parent_path(),string(file,"/assets"));
        auto& asset=artwork.emplace(id,loadAsset(source)).first->second;
        size_t total=asset.frames().size()*asset.size.x*asset.size.y;
        for (const auto& [key,existing]:images)
            if (!existing.empty()) total+=existing.size()*size_t(existing[0].w)*existing[0].h;
        if (total>4*1024*1024) throw Error("rig artwork exceeds pixel budget","/assets");
        sources.push_back({{"id",id},{"file",file},{"revision",asset.revision()}});
        auto frames=asset.frames();
        for (const auto& frame:frames) images[id].push_back(asset.composite(frame));
        poseNames[id]=std::move(frames);
    }
    const auto& definition=required(data,"bones","");
    list(definition,1,32,"/bones");
    std::set<std::string> ids;
    for (const auto& b:definition) {
        only(b,{"id","parent","offset","limits"},"/bones");
        auto name=string(required(b,"id","/bones"),"/bones/id");
        if (!ids.insert(name).second) throw Error("duplicate bone: "+name,"/bones/id");
        if (!b.contains("parent") && !bones.empty()) throw Error("only the first bone may be root","/bones/parent");
        Bone bone{name,b.contains("parent")?joint(string(b["parent"],"/bones/parent")):-1,
                  coords(required(b,"offset","/bones"),"/bones/offset")};
        if (b.contains("limits")) {
            list(b["limits"],2,2,"/bones/limits");
            bone.minimum=real(b["limits"][0],-360,360,"/bones/limits");
            bone.maximum=real(b["limits"][1],bone.minimum,360,"/bones/limits");
        }
        bind.push_back(bone.parent<0?bone.offset:add(bind.at(bone.parent),bone.offset));
        bones.push_back(bone);
    }
    const auto& artworkParts=required(data,"parts","");
    list(artworkParts,1,64,"/parts");
    ids.clear();
    for (const auto& p:artworkParts) {
        only(p,{"id","asset","frame","bone","order","offset","mesh"},"/parts");
        auto id=string(required(p,"id","/parts"),"/parts/id");
        if (!ids.insert(id).second) throw Error("duplicate rig part: "+id,"/parts/id");
        auto asset=string(required(p,"asset","/parts"),"/parts/asset");
        if (!artwork.contains(asset)) throw Error("unknown rig asset: "+asset,"/parts/asset");
        auto frame=p.value("frame",poseNames.at(asset).front());
        artwork.at(asset).frame(frame);
        parts.push_back({id,asset,frame,joint(string(required(p,"bone","/parts"),"/parts/bone")),
            integer(p.value("order",Json(0)),-100,100,"/parts/order"),coords(p.value("offset",Json::array({0,0})),"/parts/offset"),std::nullopt});
        if (p.contains("mesh")) {
            const auto& mesh=p["mesh"];
            only(mesh,{"frame","corrective","vertices","triangles"},"/parts/mesh");
            MeshAttachment attachment;
            attachment.frame=string(required(mesh,"frame","/parts/mesh"),"/parts/mesh/frame");
            attachment.corrective=string(required(mesh,"corrective","/parts/mesh"),"/parts/mesh/corrective");
            artwork.at(asset).frame(attachment.frame);
            artwork.at(asset).frame(attachment.corrective);
            const auto& vertices=required(mesh,"vertices","/parts/mesh");
            list(vertices,3,24,"/parts/mesh/vertices");
            for (const auto& vertex:vertices) {
                only(vertex,{"uv","weights"},"/parts/mesh/vertices");
                auto uv=coords(vertex.at("uv"),"/parts/mesh/vertices/uv");
                auto size=artwork.at(asset).size;
                if (uv.x<-.5||uv.x>size.x-.5||uv.y<-.5||uv.y>size.y-.5)
                    throw Error("vertex outside source bounds","/parts/mesh/vertices/uv",id);
                MeshVertex out{uv,{}};
                auto& weights=required(vertex,"weights","/parts/mesh/vertices");
                if (!weights.is_object()||weights.empty()||weights.size()>4) throw Error("expected 1..4 weights","/parts/mesh/weights",id);
                double sum=0;
                for (const auto& [bone,value]:weights.items()) {
                    double w=real(value,0,1,"/parts/mesh/weights");
                    sum+=w;
                    out.weights.emplace_back(joint(bone),w);
                }
                if (std::abs(sum-1)>1e-6) throw Error("vertex weights must sum to one","/parts/mesh/weights",id);
                attachment.vertices.push_back(std::move(out));
            }
            const auto& triangles=required(mesh,"triangles","/parts/mesh");
            list(triangles,1,40,"/parts/mesh/triangles");
            std::set<std::array<int,3>> seen;
            for (const auto& triangle:triangles) {
                list(triangle,3,3,"/parts/mesh/triangles");
                std::array<int,3> indices{};
                for (size_t i=0;i<3;++i) indices[i]=integer(triangle[i],0,int(vertices.size())-1,"/parts/mesh/triangles");
                const auto a=attachment.vertices[indices[0]].uv,b=attachment.vertices[indices[1]].uv,c=attachment.vertices[indices[2]].uv;
                auto normalized=indices;std::ranges::sort(normalized);
                if (std::abs(cross(sub(b,a),sub(c,a)))<1e-5 || !seen.insert(normalized).second)
                    throw Error("degenerate or duplicate triangle","/parts/mesh/triangles",id);
                attachment.triangles.push_back(indices);
            }
            parts.back().mesh=std::move(attachment);
        }
    }
    auto sockets=data.value("anchors",Json::object());
    if (!sockets.is_object() || sockets.size()>32) throw Error("invalid rig anchors","/anchors");
    for (const auto& [name,p]:sockets.items()) {
        only(p,{"bone","offset"},"/anchors");
        anchors.emplace(name,std::pair(joint(string(required(p,"bone","/anchors"),"/anchors/bone")),
                                       coords(required(p,"offset","/anchors"),"/anchors/offset")));
    }
    boxes=data.value("boxes",Json::array());
    list(boxes,0,32,"/boxes");
    for (const auto& box:boxes) {
        only(box,{"id","bone","rect","type"},"/boxes");
        string(required(box,"id","/boxes"),"/boxes/id");
        joint(string(required(box,"bone","/boxes"),"/boxes/bone"));
        list(required(box,"rect","/boxes"),4,4,"/boxes/rect");
        for (size_t i=0;i<4;++i) integer(box["rect"][i],i<2?-128:1,128,"/boxes/rect");
        auto type=box.value("type",std::string("collision"));
        if (type!="collision" && type!="hurt" && type!="hit") throw Error("unknown rig box type","/boxes/type");
    }
    clips=required(data,"clips","");
    if (!clips.is_object() || clips.empty() || clips.size()>64) throw Error("invalid clips","/clips");
    for (const auto& [name,c]:clips.items()) {
        std::string prefix="/clips/"+name;
        only(c,{"ticks","loop","bones","parts","contacts","events"},prefix);
        int count=integer(required(c,"ticks",prefix),1,3600,prefix+"/ticks");
        c.value("loop",false);
        if (c.contains("bones")) {
            if (!c["bones"].is_object()) throw Error("expected track map",prefix+"/bones");
            for (const auto& [id,keys]:c["bones"].items()) {
                joint(id);keysValid(keys,count,prefix+"/bones/"+id);
                for (const auto& key:keys) {
                    only(key,{"tick","curve","angle","offset"},prefix+"/bones");
                    if (key.contains("angle")) real(key["angle"],-360,360,prefix+"/bones/angle");
                    if (key.contains("offset")) {
                        if (joint(id)!=0) throw Error("bone length is fixed; animate only the root offset",prefix+"/bones/offset");
                        coords(key["offset"],prefix+"/bones/offset");
                    }
                }
            }
        }
        if (c.contains("parts")) {
            if (!c["parts"].is_object()) throw Error("expected track map",prefix+"/parts");
            for (const auto& [id,keys]:c["parts"].items()) {
                auto part=std::ranges::find(parts,id,&RigPart::id);
                if (part==parts.end()) throw Error("unknown rig part",prefix+"/parts/"+id);
                keysValid(keys,count,prefix+"/parts/"+id);
                for (const auto& key:keys) {
                    only(key,{"tick","frame","order","squash"} ,prefix+"/parts");
                    if (key.contains("frame")) artwork.at(part->asset).frame(string(key["frame"],prefix+"/parts/frame"));
                    if (key.contains("squash")) {
                        if (part->mesh) throw Error("mesh parts use mesh deformation","/clips/parts/squash");
                        integer(key["squash"],-4,4,prefix+"/parts/squash");
                    }
                    if (key.contains("order")) integer(key["order"],-100,100,prefix+"/parts/order");
                }
            }
        }
        auto events=c.value("events",Json::array());
        list(events,0,64,prefix+"/events");
        ids.clear();
        for (const auto& e:events) {
            only(e,{"id","tick","type","data","once"},prefix+"/events");
            auto id=string(required(e,"id",prefix),prefix+"/events/id");
            if (!ids.insert(id).second) throw Error("duplicate event id",prefix+"/events/id");
            integer(required(e,"tick",prefix),0,count-1,prefix+"/events/tick");
            string(required(e,"type",prefix),prefix+"/events/type");
            e.value("once",true);
        }
        auto contacts=c.value("contacts",Json::array());
        list(contacts,0,8,prefix+"/contacts");
        for (const auto& contact:contacts) {
            only(contact,{"id","bones","from","until","target","space","bend"},prefix+"/contacts");
            string(required(contact,"id",prefix),prefix+"/contacts/id");
            const auto& chain=required(contact,"bones",prefix);
            list(chain,3,3,prefix+"/contacts/bones");
            int a=joint(chain[0].get<std::string>()),b=joint(chain[1].get<std::string>()),d=joint(chain[2].get<std::string>());
            if (bones[b].parent!=a || bones[d].parent!=b || std::hypot(bones[b].offset.x,bones[b].offset.y)<.001 ||
                std::hypot(bones[d].offset.x,bones[d].offset.y)<.001) throw Error("IK needs two nonzero adjacent links",prefix+"/contacts/bones");
            int from=integer(required(contact,"from",prefix),0,count-1,prefix+"/contacts/from");
            integer(required(contact,"until",prefix),from,count-1,prefix+"/contacts/until");
            coords(required(contact,"target",prefix),prefix+"/contacts/target");
            auto space=contact.value("space",std::string("world"));
            if (space!="world" && space!="root") throw Error("contact space must be world or root",prefix+"/contacts/space");
            int bend=integer(contact.value("bend",Json(1)),-1,1,prefix+"/contacts/bend");
            if (!bend) throw Error("bend must be -1 or 1",prefix+"/contacts/bend");
        }
    }
}
int Rig::joint(std::string_view name) const {
    auto entry=std::ranges::find(bones,name,&Bone::id);
    if (entry==bones.end()) throw Error("unknown bone or parent listed after its child: "+std::string(name),"/bones");
    return entry-bones.begin();
}
const Json& Rig::clip(std::string_view name) const {
    if (!clips.contains(name)) throw Error("unknown rig clip: "+std::string(name),"/clips");
    return clips.at(name);
}
RigPose Rig::pose(std::string_view name,int localTick,Vec origin) const {
    const auto& definition=clip(name);
    int tick=effective(definition,localTick);
    RigPose result{std::vector<Transform>(bones.size()),parts,Json::array(),tick};
    std::vector<double> angles(bones.size());
    for (size_t i=0;i<bones.size();++i) angles[i]=std::clamp(0.,bones[i].minimum,bones[i].maximum);
    Vec root=bones.front().offset;
    if (definition.contains("bones")) {
        for (const auto& [id,keys]:definition["bones"].items()) {
            int index=joint(id);
            const auto& b=bones[index];
            angles[index]=std::clamp(interpolate(keys,tick,"angle",0).get<double>(),b.minimum,b.maximum);
            if (index==0) root=add(root,coords(interpolate(keys,tick,"offset",Json::array({0,0})),"/offset"));
        }
    }
    auto forward=[&] {
        for (size_t index=0;index<bones.size();++index) {
            const auto& b=bones[index];
            if (b.parent<0) result.joints[index]={add(origin,root),angles[index]};
            else {
                auto parent=result.joints[b.parent];
                result.joints[index]={add(parent.position,rotate(b.offset,parent.angle)),parent.angle+angles[index]};
            }
        }
    };
    forward();
    const auto contacts=definition.value("contacts",Json::array());
    for (const auto& contact:contacts) {
        if (tick<contact["from"].get<int>() || tick>contact["until"].get<int>()) continue;
        auto& chain=contact["bones"];
        int a=joint(chain[0].get<std::string>()),b=joint(chain[1].get<std::string>()),c=joint(chain[2].get<std::string>());
        Vec target=coords(contact["target"],"/target");
        if (contact.value("space",std::string("world"))=="root") target=add(origin,target);
        auto delta=sub(target,result.joints[a].position);
        auto u=bones[b].offset,v=bones[c].offset;
        double l1=std::hypot(u.x,u.y),l2=std::hypot(v.x,v.y);
        double d=std::clamp(std::hypot(delta.x,delta.y),std::max(.00001,std::abs(l1-l2)),l1+l2);
        double bend=std::acos(std::clamp((d*d-l1*l1-l2*l2)/(2*l1*l2),-1.,1.))*contact.value("bend",1);
        double first=std::atan2(delta.y,delta.x)-std::atan2(l2*std::sin(bend),l1+l2*std::cos(bend));
        double parent=bones[a].parent<0?0:result.joints[bones[a].parent].angle;
        angles[a]=std::clamp(std::remainder((first-std::atan2(u.y,u.x))/rad-parent,360.),bones[a].minimum,bones[a].maximum);
        angles[b]=std::clamp(std::remainder((bend+std::atan2(u.y,u.x)-std::atan2(v.y,v.x))/rad,360.),bones[b].minimum,bones[b].maximum);
        forward();
    }
    for (const auto& c:contacts) {
        if (tick<c["from"].get<int>() || tick>c["until"].get<int>()) continue;
        Vec target=coords(c["target"],"/target");
        if (c.value("space",std::string("world"))=="root") target=add(origin,target);
        auto actual=result.joints[joint(c["bones"][2].get<std::string>())].position;
        double error=std::hypot(target.x-actual.x,target.y-actual.y);
        auto p=screen(actual), expected=screen(target);
        result.contacts.push_back({{"id",c["id"]},{"target",{target.x,target.y}},{"actual",{actual.x,actual.y}},
                                   {"error",error},{"within_one_pixel",std::max(std::abs(p.x-expected.x),std::abs(p.y-expected.y))<=1}});
    }
    if (definition.contains("parts"))
        for (auto& part:result.parts) if (definition["parts"].contains(part.id)) {
            const auto& keys=definition["parts"][part.id];
            part.frame=interpolate(keys,tick,"frame",part.frame).get<std::string>();
            part.squash=int(std::lround(interpolate(keys,tick,"squash",0).get<double>()));
            const auto* selected=&keys.front();
            for (const auto& key:keys) if (key["tick"].get<int>()<=tick && key.contains("order")) selected=&key;
            if (selected->contains("order") && selected->at("tick").get<int>()<=tick) part.order=selected->at("order");
        }
    std::ranges::stable_sort(result.parts,{},&RigPart::order);
    return result;
}
Point Rig::anchor(const RigPose& pose,std::string_view name) const {
    auto item=anchors.find(std::string(name));
    if (item==anchors.end()) throw Error("unknown rig anchor: "+std::string(name),"/anchors");
    const auto& [bone,offset]=item->second;
    auto t=pose.joints[bone];
    return screen(add(t.position,rotate(offset,t.angle)));
}
Rig::MeshGeometry Rig::geometry(const RigPart& part,const RigPose& pose) const {
    MeshGeometry result;
    const auto& mesh=*part.mesh;
    auto pivot=point(artwork.at(part.asset).frame(mesh.frame)["pivot"],"/pivot");
    for (auto& vertex:mesh.vertices) {
        auto world=add(add(bind.at(part.joint),part.offset),{vertex.uv.x-pivot.x,vertex.uv.y-pivot.y});
        Vec transformed{};
        for (auto [joint,weight]:vertex.weights) {
            auto t=pose.joints.at(joint);
            auto mapped=add(t.position,rotate(sub(world,bind.at(joint)),t.angle));
            transformed.x+=mapped.x*weight;
            transformed.y+=mapped.y*weight;
        }
        result.vertices.push_back(transformed);
    }
    for (const auto& triangle:mesh.triangles) {
        auto [a,b,c]=triangle;
        double uv=cross(sub(mesh.vertices[b].uv,mesh.vertices[a].uv),sub(mesh.vertices[c].uv,mesh.vertices[a].uv));
        double to=cross(sub(result.vertices[b],result.vertices[a]),sub(result.vertices[c],result.vertices[a]));
        if (to/uv<.12 || to/uv>3) {result.corrective=true;break;}
    }
    return result;
}
Json Rig::report(const RigPose& pose) const {
    Json joints=Json::object(),sockets=Json::object(),order=Json::array(),meshes=Json::array();
    for (size_t i=0;i<bones.size();++i) {
        auto j=pose.joints[i];
        joints[bones[i].id]={{"at",{j.position.x,j.position.y}},{"angle",j.angle}};
    }
    for (const auto& [name,value]:anchors) {auto p=anchor(pose,name);sockets[name]={p.x,p.y};}
    for (const auto& part:pose.parts) {
        order.push_back(part.id);
        if (part.mesh && part.frame==part.mesh->frame) {
            auto skin=geometry(part,pose);
            Json vertices=Json::array();
            for (auto vertex:skin.vertices) vertices.push_back({vertex.x,vertex.y});
            meshes.push_back({{"part",part.id},{"vertices",vertices},{"corrective",skin.corrective}});
        }
    }
    Json result{{"cursor",pose.cursor},{"bones",joints},{"anchors",sockets},{"contacts",pose.contacts},
                {"draw_order",order},{"boxes",boxes}};
    if (!meshes.empty()) result["meshes"]=std::move(meshes);
    return result;
}
void Rig::draw(Canvas& canvas,const Palette& palette,const RigPose& pose,Point camera,bool debug) const {
    for (const auto& part:pose.parts) {
        const auto& names=poseNames.at(part.asset);
        bool deform=part.mesh && part.frame==part.mesh->frame;
        auto skin=deform?geometry(part,pose):MeshGeometry{};
        auto frame=skin.corrective?part.mesh->corrective:part.frame;
        auto index=std::ranges::find(names,frame)-names.begin();
        const auto& image=images.at(part.asset).at(index);
        auto pivot=point(artwork.at(part.asset).frame(frame)["pivot"],"/pivot");
        auto t=pose.joints[part.joint];
        auto at=add(t.position,rotate(part.offset,t.angle));
        int radius=int(std::ceil(std::hypot(image.w,image.h*(1+part.squash/16.))));
        int x0=std::max(0,int(std::floor(at.x))-camera.x-radius),x1=std::min(width,int(std::ceil(at.x))-camera.x+radius+1);
        int y0=std::max(0,int(std::floor(at.y))-camera.y-radius),y1=std::min(height,int(std::ceil(at.y))-camera.y+radius+1);
        std::map<Pixel,int> colorMap;
        for (const auto& c:artwork.at(part.asset).palette) {
            auto found=std::ranges::find(palette.colors,Rgb{c.r,c.g,c.b});
            if (c.a==255 && found!=palette.colors.end()) colorMap.emplace(c,found-palette.colors.begin());
        }
        auto put=[&](int x,int y,int sx,int sy) {
            if (sx<0 || sy<0 || sx>=image.w || sy>=image.h) return;
            auto pixel=image.at(sx,sy);
            if (!pixel.a) return;
            auto found=colorMap.find(pixel);
            if (found==colorMap.end()) throw Error("rig color not representable in scene palette","/palette",part.asset,pose.cursor);
            canvas.put(x,y,found->second);
        };
        if (deform && !skin.corrective) {
            for (auto [ia,ib,ic]:part.mesh->triangles) {
                auto a=skin.vertices[ia],b=skin.vertices[ib],c=skin.vertices[ic];
                auto uvA=part.mesh->vertices[ia].uv,uvB=part.mesh->vertices[ib].uv,uvC=part.mesh->vertices[ic].uv;
                int left=std::max(0,int(std::floor(std::min({a.x,b.x,c.x})))-camera.x);
                int right=std::min(width-1,int(std::ceil(std::max({a.x,b.x,c.x})))-camera.x);
                int top=std::max(0,int(std::floor(std::min({a.y,b.y,c.y})))-camera.y);
                int bottom=std::min(height-1,int(std::ceil(std::max({a.y,b.y,c.y})))-camera.y);
                double area=cross(sub(b,a),sub(c,a));
                for (int y=top;y<=bottom;++y) for (int x=left;x<=right;++x) {
                    Vec delta=sub({double(x+camera.x),double(y+camera.y)},a);
                    double v=cross(delta,sub(c,a))/area,w=cross(sub(b,a),delta)/area,u=1-v-w;
                    if (std::min({u,v,w})>=-1e-8)
                        put(x,y,std::lround(u*uvA.x+v*uvB.x+w*uvC.x),std::lround(u*uvA.y+v*uvB.y+w*uvC.y));
                }
                if (debug) for (auto [head,tail]:std::array<std::pair<Vec,Vec>,3>{{{a,b},{b,c},{c,a}}})
                    line(canvas,screen(head,camera),screen(tail,camera),palette.colors.size()-1);
            }
            continue;
        }
        double cosine=std::cos(t.angle*rad),sine=std::sin(t.angle*rad);
        for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
            double dx=x+camera.x-at.x,dy=y+camera.y-at.y;
            int sx=std::lround(cosine*dx+sine*dy)+pivot.x,sy=std::lround((-sine*dx+cosine*dy)/(1+part.squash/16.))+pivot.y;
            put(x,y,sx,sy);
        }
    }
    if (!debug) return;
    int ink=palette.colors.size()-1;
    for (size_t i=0;i<bones.size();++i) {
        auto p=screen(pose.joints[i].position,camera);
        if (bones[i].parent>=0) line(canvas,p,screen(pose.joints[bones[i].parent].position,camera),ink);
        canvas.rect(p.x-1,p.y-1,3,3,ink);
    }
    for (const auto& [name,value]:anchors) {auto p=anchor(pose,name);canvas.rect(p.x-camera.x-2,p.y-camera.y-2,5,1,ink);}
    for (const auto& box:boxes) {
        auto t=pose.joints[joint(box["bone"].get<std::string>())];
        auto b=box["rect"];
        double x=b[0],y=b[1],w=b[2],h=b[3];
        std::array<Vec,4> corners{{{x,y},{x+w,y},{x+w,y+h},{x,y+h}}};
        for (int n=0;n<4;++n) line(canvas,screen(add(t.position,rotate(corners[n],t.angle)),camera),
                               screen(add(t.position,rotate(corners[(n+1)%4],t.angle)),camera),ink);
    }
}
}
