#include "core/ecs.hpp"
#include "core/scene_graph.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace pixel::ecs {
namespace {

constexpr std::uint32_t maxSlots=100'000, maxRows=400'000, maxTypes=256;
constexpr std::size_t maxBytes=8*1024*1024;
using namespace std::string_view_literals;

struct Failure : std::runtime_error {
    const char* code;
    Failure(const char* c, const std::string& m):std::runtime_error(m),code(c){}
};
[[noreturn]] void fail(const char* c, const std::string& m){throw Failure(c,m);}
[[noreturn]] void bad(const std::string& m){fail("MR_ECS_INPUT",m);}

bool identifier(std::string_view s){
    if(s.empty()||s.size()>64)return false;
    for(unsigned char c:s)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='.'||c=='-'))return false;
    return true;
}
std::string name(const Json& j){
    if(!j.is_string())bad("Expected an identifier");
    auto s=j.get<std::string>();
    if(!identifier(s))bad("Identifier must have 1–64 ASCII letters, digits, ., _ or -");
    return s;
}
std::uint32_t uint(const Json& j,std::uint32_t maximum=std::numeric_limits<std::uint32_t>::max()){
    if(j.is_number_unsigned()){
        const auto i=j.get<std::uint64_t>();
        if(i<=maximum)return static_cast<std::uint32_t>(i);
    }else if(j.is_number_integer()){
        const auto i=j.get<std::int64_t>();
        if(i>=0&&static_cast<std::uint64_t>(i)<=maximum)return static_cast<std::uint32_t>(i);
    }
    bad("Expected a bounded unsigned integer");
}
const Json& list(const Json& j,std::size_t limit){
    if(!j.is_array()||j.size()>limit)bad("Expected a bounded array");
    return j;
}
void keys(const Json& j,std::initializer_list<std::string_view> allowed){
    if(!j.is_object())bad("Expected an object");
    for(const auto& [k,value]:j.items()){
        (void)value;
        bool found=false;
        for(auto key:allowed)found|=k==key;
        if(!found)bad("Unknown field: "+k);
    }
}
const Json& at(const Json& j,const char* k){
    auto it=j.find(k);if(it==j.end())bad(std::string("Missing field: ")+k);
    return *it;
}
const std::map<std::string_view,Field> fieldTypes={{"boolean",Field::boolean},{"integer",Field::integer},{"number",Field::number},{"string",Field::string}};
World::Schema readSchema(const Json& j){
    if(!j.is_object()||j.size()>32)bad("Expected component schema with up to 32 fields");
    World::Schema result;
    for(const auto& [k,v]:j.items()){
        if(!identifier(k)||!v.is_string())bad("Invalid component schema field");
        auto it=fieldTypes.find(v.get_ref<const std::string&>());
        if(it==fieldTypes.end())bad("Unknown component schema field type");
        result.emplace(k,it->second);
    }
    return result;
}
Json writeSchema(const World::Schema& schema){
    Json j=Json::object();
    for(const auto& [k,v]:schema)for(const auto& [s,f]:fieldTypes)if(f==v){j[k]=s;break;}
    return j;
}
bool conforms(const Json& j,Field field){
    switch(field){
        case Field::boolean:return j.is_boolean();
        case Field::integer:return j.is_number_integer()&&(!j.is_number_unsigned()||j.get<std::uint64_t>()<=INT64_MAX);
        case Field::number:return j.is_number()&&std::isfinite(j.get<double>());
        case Field::string:return j.is_string()&&j.get_ref<const std::string&>().size()<=1024;
    }
    return false;
}
Json ref(Entity h){return {{"slot",h.slot},{"generation",h.generation}};}
Entity handle(const Json& j,const std::map<std::string,Entity,std::less<>>& aliases){
    if(j.is_string()){
        auto it=aliases.find(name(j));if(it==aliases.end())bad("Unknown batch alias");
        return it->second;
    }
    keys(j,{"slot","generation"});
    return {uint(at(j,"slot"),maxSlots-1),uint(at(j,"generation"))};
}
std::vector<std::string> names(const Json& j){
    std::set<std::string,std::less<>> seen;
    std::vector<std::string> v;
    for(const auto& el:list(j,maxTypes)){
        auto n=name(el);if(!seen.insert(n).second)bad("Duplicate component in query");
        v.push_back(std::move(n));
    }
    return v;
}
}  // namespace

void World::define(std::string n,Schema schema){
    if(!identifier(n)||schema.size()>32)bad("Invalid component schema");
    for(const auto& [k,f]:schema){
        if(!identifier(k)||static_cast<unsigned>(f)>static_cast<unsigned>(Field::string))bad("Invalid component schema field");
    }
    if(types_.contains(n))fail("MR_ECS_DUPLICATE_TYPE","Component type already exists: "+n);
    if(types_.size()>=maxTypes)fail("MR_ECS_LIMIT","Too many component types");
    types_.emplace(std::move(n),Type{std::move(schema),{}});
}
Entity World::spawn(){
    std::uint32_t idx;
    if(!free_.empty()){
        idx=*free_.begin();
        live_.insert(idx);
        free_.erase(free_.begin());
    }else{
        if(slots_.size()>=maxSlots)fail("MR_ECS_LIMIT","Too many entity slots");
        idx=static_cast<std::uint32_t>(slots_.size());
        slots_.push_back({});
        try{live_.insert(idx);}catch(...){slots_.pop_back();throw;}
    }
    auto& s=slots_[idx];s.alive=true;
    return {idx,s.generation};
}
bool World::alive(Entity e) const noexcept{
    return e.slot<slots_.size()&&slots_[e.slot].alive&&slots_[e.slot].generation==e.generation;
}
void World::require(Entity e) const{
    if(!alive(e))fail("MR_ECS_STALE_ENTITY","Entity is unknown, destroyed, or stale");
}
void World::destroy(Entity e){
    require(e);
    auto& slot=slots_[e.slot];
    if(slot.generation<std::numeric_limits<std::uint32_t>::max()){
        free_.insert(e.slot);
        ++slot.generation;
    }else slot.generation=0; // never wrap or recycle an exhausted identifier
    for(auto& [n,t]:types_){(void)n;rowCount_-=t.rows.erase(e.slot);}
    live_.erase(e.slot);
    slot.alive=false;
}
const World::Type& World::type(std::string_view n) const{
    auto it=types_.find(n);
    if(it==types_.end())fail("MR_ECS_UNKNOWN_TYPE","Unknown component type: "+std::string(n));
    return it->second;
}
World::Type& World::type(std::string_view n){
    auto it=types_.find(n);
    if(it==types_.end())fail("MR_ECS_UNKNOWN_TYPE","Unknown component type: "+std::string(n));
    return it->second;
}
void World::set(Entity e,std::string_view n,Json j){
    require(e);
    auto& t=type(n);
    if(!j.is_object()||j.size()!=t.schema.size())fail("MR_ECS_COMPONENT_SCHEMA","Component must contain exactly its schema fields");
    for(const auto& [k,f]:t.schema){
        auto it=j.find(k);
        if(it==j.end()||!conforms(*it,f))fail("MR_ECS_COMPONENT_SCHEMA","Invalid or missing component field: "+k);
    }
    const bool exists=t.rows.contains(e.slot);
    if(!exists&&rowCount_>=maxRows)fail("MR_ECS_LIMIT","Too many component rows");
    t.rows.insert_or_assign(e.slot,std::move(j));
    rowCount_+=!exists;
}
bool World::remove(Entity e,std::string_view n){
    require(e);
    const auto r=type(n).rows.erase(e.slot);
    rowCount_-=r;return r>0;
}
const Json* World::get(Entity e,std::string_view n) const{
    require(e);
    const auto& rows=type(n).rows;
    auto it=rows.find(e.slot);
    return it==rows.end()?nullptr:&it->second;
}
bool World::defined(std::string_view n) const noexcept{
    return types_.contains(n);
}
std::size_t World::queryCost(const std::vector<std::string>& all,std::size_t filterSize) const{
    auto candidates=live_.size();
    for(const auto& n:all)candidates=std::min(candidates,type(n).rows.size());
    return candidates*(1+filterSize);
}
std::vector<Entity> World::query(const std::vector<std::string>& all,const std::vector<std::string>& none,
                                 std::uint32_t offset,std::uint32_t limit,std::uint32_t& total) const{
    std::vector<const Type*> a,b;
    const Type* driver=nullptr;
    for(const auto& n:all){const auto& t=type(n);a.push_back(&t);if(!driver||t.rows.size()<driver->rows.size())driver=&t;}
    for(const auto& n:none)b.push_back(&type(n));
    total=0;
    std::vector<Entity> result;
    const auto visit=[&](std::uint32_t slot){
        for(const auto* t:a)if(t!=driver&&!t->rows.contains(slot))return;
        for(const auto* t:b)if(t->rows.contains(slot))return;
        if(total>=offset&&result.size()<limit)result.push_back({slot,slots_[slot].generation});
        ++total;
    };
    if(driver){for(const auto& [slot,data]:driver->rows){(void)data;visit(slot);}}
    else{for(auto slot:live_)visit(slot);}
    return result;
}
Json World::snapshot() const{
    Json s={{"version",1},{"slots",Json::array()},{"types",Json::object()}};
    for(const auto& slot:slots_)s["slots"].push_back({slot.generation,slot.alive});
    for(const auto& [n,t]:types_){
        Json rows=Json::array();
        for(const auto& [slot,data]:t.rows)rows.push_back({slot,data});
        s["types"][n]={{"fields",writeSchema(t.schema)},{"rows",std::move(rows)}};
    }
    return s;
}
World World::restore(const Json& j){
    keys(j,{"version","slots","types"});
    if(uint(at(j,"version"))!=1)bad("Unsupported ECS snapshot version");
    World w;
    for(const auto& row:list(at(j,"slots"),maxSlots)){
        if(!row.is_array()||row.size()!=2||!row[1].is_boolean())bad("Invalid slot row");
        const auto g=uint(row[0]);const auto alive=row[1].get<bool>();
        if(!g&&alive)bad("Retired slot cannot be alive");
        const auto i=static_cast<std::uint32_t>(w.slots_.size());
        w.slots_.push_back({g,alive});
        if(alive)w.live_.insert(i);
        else if(g)w.free_.insert(i);
    }
    const auto& types=at(j,"types");
    if(!types.is_object()||types.size()>maxTypes)bad("Invalid snapshot types");
    for(const auto& [n,t]:types.items()){
        keys(t,{"fields","rows"});
        w.define(n,readSchema(at(t,"fields")));
        std::set<std::uint32_t> seen;
        for(const auto& row:list(at(t,"rows"),maxRows)){
            if(!row.is_array()||row.size()!=2)bad("Invalid component row");
            const auto i=uint(row[0],maxSlots-1);
            if(i>=w.slots_.size()||!w.slots_[i].alive||!seen.insert(i).second)bad("Component row references unknown, dead or duplicate entity");
            w.set({i,w.slots_[i].generation},n,row[1]);
        }
    }
    return w;
}

std::size_t World::resolveTransforms2D(){
    const Schema localSchema{{"x",Field::number},{"y",Field::number},{"rotation_degrees",Field::number},{"sx",Field::number},{"sy",Field::number}};
    const Schema parentSchema{{"slot",Field::integer},{"generation",Field::integer}};
    const Schema worldSchema{{"a",Field::number},{"b",Field::number},{"c",Field::number},{"d",Field::number},{"tx",Field::number},{"ty",Field::number}};
    const auto& locals=type("Transform2D");
    if(locals.schema!=localSchema)fail("MR_ECS_COMPONENT_SCHEMA","Invalid Transform2D schema");
    const auto* parents=defined("Parent")?&type("Parent"):nullptr;
    if(parents&&parents->schema!=parentSchema)fail("MR_ECS_COMPONENT_SCHEMA","Invalid Parent schema");
    const auto* old=defined("WorldAffine2D")?&type("WorldAffine2D"):nullptr;
    if(old&&old->schema!=worldSchema)fail("MR_ECS_COMPONENT_SCHEMA","Invalid WorldAffine2D schema");
    if(locals.rows.size()>16384||rowCount_-(old?old->rows.size():0)+locals.rows.size()>maxRows)
        fail("MR_ECS_LIMIT","Transform system exceeds its node or world row limit");
    std::vector<scene_graph::Node> nodes;
    std::vector<std::uint32_t> indices;
    nodes.reserve(locals.rows.size()); indices.reserve(locals.rows.size());
    for(const auto& [slot,row]:locals.rows){
        std::optional<std::string> parent;
        if(parents){
            const auto i=parents->rows.find(slot);
            if(i!=parents->rows.end()){
                const Entity handle{uint(i->second.at("slot"),maxSlots-1),uint(i->second.at("generation"))};
                if(!alive(handle)||!locals.rows.contains(handle.slot))
                    fail("MR_ECS_TRANSFORM_INVALID","Transform parent is stale or lacks Transform2D for slot "+std::to_string(slot));
                parent=std::to_string(handle.slot);
            }
        }
        nodes.push_back({std::to_string(slot),std::move(parent),
            {{row.at("x").get<double>(),row.at("y").get<double>()},row.at("rotation_degrees").get<double>(),
            {row.at("sx").get<double>(),row.at("sy").get<double>()}}});
        indices.push_back(slot);
    }
    std::vector<scene_graph::Affine> resolved;
    try{resolved=scene_graph::resolve(nodes);}
    catch(const std::invalid_argument& e){fail("MR_ECS_TRANSFORM_INVALID",e.what());}
    std::map<std::uint32_t,Json> rows;
    for(std::size_t i=0;i<resolved.size();++i){
        const auto& m=resolved[i];
        rows.emplace(indices[i],Json{{"a",m.a},{"b",m.b},{"c",m.c},{"d",m.d},{"tx",m.tx},{"ty",m.ty}});
    }
    if(!old)define("WorldAffine2D",worldSchema);
    auto& derived=type("WorldAffine2D").rows;
    rowCount_=rowCount_-derived.size()+rows.size();
    derived.swap(rows);
    return derived.size();
}

World sceneWorld(const Json& scene){
    try{
        const auto nodes=scene_graph::parse(scene);
        (void)scene_graph::resolve(nodes); // validates source IDs, parent links and numeric ranges
        World w;
        w.define("SceneNode",{{"id",Field::string}});
        w.define("Parent",{{"slot",Field::integer},{"generation",Field::integer}});
        w.define("Transform2D",{{"x",Field::number},{"y",Field::number},{"rotation_degrees",Field::number},{"sx",Field::number},{"sy",Field::number}});
        std::map<std::string_view,Entity,std::less<>> ids;
        std::vector<Entity> handles;
        for(const auto& n:nodes){auto e=w.spawn();ids.emplace(n.id,e);handles.push_back(e);}
        for(std::size_t i=0;i<nodes.size();++i){
            const auto& n=nodes[i];
            auto e=handles[i];
            w.set(e,"SceneNode",{{"id",n.id}});
            if(n.parent)w.set(e,"Parent",ref(ids.at(*n.parent)));
            w.set(e,"Transform2D",{{"x",n.local.position.x},{"y",n.local.position.y},{"sx",n.local.scale.x},{"sy",n.local.scale.y},{"rotation_degrees",n.local.rotation_degrees}});
        }
        w.resolveTransforms2D();
        return w;
    }catch(const std::invalid_argument& e){fail("MR_ECS_SCENE_INVALID",e.what());}
}

namespace {
Json apply(const Json& j,bool summary,std::size_t& step){
    keys(j,{"version","world","scene","ops"});
    if(uint(at(j,"version"))!=1)bad("Unsupported ECS batch version");
    if(j.contains("world")&&j.contains("scene"))bad("Choose world or scene, not both");
    World world=j.contains("world")?World::restore(at(j,"world")):
                j.contains("scene")?sceneWorld(at(j,"scene")):World{};
    Json results=Json::array();
    constexpr std::size_t maxResultBytes=4*1024*1024,maxQueryWork=20'000'000;
    std::size_t resultBytes=2,queryWork=0,transformWork=0;
    std::map<std::string,Entity,std::less<>> aliases;
    for(const auto& op:list(at(j,"ops"),4096)){
        const auto verb=name(at(op,"op"));
        Json r={{"op",verb}};
        if(verb=="define"){
            keys(op,{"op","type","fields"});
            world.define(name(at(op,"type")),readSchema(at(op,"fields")));
        }else if(verb=="spawn"){
            keys(op,{"op","as"});
            const auto e=world.spawn();
            if(op.contains("as")&&!aliases.emplace(name(at(op,"as")),e).second)bad("Duplicate batch alias");
            r["entity"]=ref(e);
        }else if(verb=="destroy"||verb=="alive"){
            keys(op,{"op","entity"});
            const auto e=handle(at(op,"entity"),aliases);
            if(verb=="destroy")world.destroy(e);else r["alive"]=world.alive(e);
        }else if(verb=="set"||verb=="remove"||verb=="get"){
            if(verb=="set")keys(op,{"op","entity","type","data"});else keys(op,{"op","entity","type"});
            const auto e=handle(at(op,"entity"),aliases);
            const auto n=name(at(op,"type"));
            if(verb=="set")world.set(e,n,at(op,"data"));
            else if(verb=="remove")r["removed"]=world.remove(e,n);
            else {const auto* value=world.get(e,n);r["data"]=value?*value:Json(nullptr);}
        }else if(verb=="resolve_transforms_2d"){
            keys(op,{"op"});
            constexpr std::size_t solveBudget=70'000;
            const auto cost=world.queryCost({"Transform2D"},0)+1;
            if(cost>solveBudget-transformWork)fail("MR_ECS_LIMIT","Batch transform work limit exceeded");
            transformWork+=cost;
            r["resolved"]=world.resolveTransforms2D();
        }else if(verb=="query"){
            keys(op,{"op","all","none","select","offset","limit"});
            const auto getNames=[&](const char* k){return op.contains(k)?names(at(op,k)):std::vector<std::string>{};};
            const auto include=getNames("all"),exclude=getNames("none"),project=getNames("select");
            if(project.size()>8)bad("Query projection supports up to 8 types");
            const auto offset=op.contains("offset")?uint(at(op,"offset"),maxSlots):0;
            const auto limit=op.contains("limit")?uint(at(op,"limit"),250):25;
            // Validate projected type names even when the filter excludes every entity.
            for(const auto& n:project)if(!world.defined(n))fail("MR_ECS_UNKNOWN_TYPE","Unknown projected component type: "+n);
            const auto cost=world.queryCost(include,include.size()+exclude.size());
            if(cost>maxQueryWork-queryWork)fail("MR_ECS_LIMIT","Batch query work limit exceeded; split or narrow this request");
            queryWork+=cost;
            std::uint32_t total{};
            std::size_t queryBytes=0;
            const auto matches=world.query(include,exclude,offset,limit,total);
            r["total"]=total;r["rows"]=Json::array();
            for(const auto entity:matches){
                Json row={{"entity",ref(entity)}};
                if(!project.empty()){
                    row["components"]=Json::object();
                    for(const auto& n:project){const auto* v=world.get(entity,n);if(v)row["components"][n]=*v;}
                }
                queryBytes+=row.dump().size()+1;
                if(queryBytes>=maxResultBytes-resultBytes)fail("MR_ECS_LIMIT","Batch response exceeds limit; request fewer rows or fields");
                r["rows"].push_back(std::move(row));
            }
        }else bad("Unknown ECS operation: "+verb);
        // Bound cumulative output before adding rows from later commands.
        resultBytes+=r.dump().size()+1;
        if(resultBytes>=maxResultBytes)
            fail("MR_ECS_LIMIT","Batch response exceeds limit; request fewer rows or fields");
        results.push_back(std::move(r));
        ++step;
    }
    Json out={{"ok",true},{"version",1},{"results",std::move(results)}};
    if(!summary)out["world"]=world.snapshot();
    return out;
}
Json readFile(const std::filesystem::path& path){
    if(!std::filesystem::is_regular_file(path)||std::filesystem::file_size(path)>maxBytes)bad("ECS batch must be a regular file up to 8 MiB");
    std::ifstream f(path,std::ios::binary);
    if(!f)bad("Cannot open ECS batch file");
    std::string bytes(maxBytes+1,'\0');
    f.read(bytes.data(),static_cast<std::streamsize>(bytes.size()));
    if(f.bad()||static_cast<std::size_t>(f.gcount())>maxBytes)bad("Cannot read bounded ECS batch");
    bytes.resize(static_cast<std::size_t>(f.gcount()));
    const auto callback=[](int depth,Json::parse_event_t event,Json&){
        if((event==Json::parse_event_t::object_start||event==Json::parse_event_t::array_start)&&depth>14)
            bad("ECS JSON exceeds the supported nesting depth");
        return true;
    };
    return Json::parse(bytes,callback);
}
}  // namespace

int main(int argc,char** argv){
    constexpr std::string_view usage="Usage: engine ecs apply BATCH.json [--summary] or engine ecs import-scene SCENE.json";
    if(argc==3&&std::string_view(argv[2])=="--help"){std::cout<<usage<<'\n';return 0;}
    std::size_t step=0;
    try{
        std::string out;
        if(argc==4&&std::string_view(argv[2])=="import-scene")
            out=sceneWorld(readFile(argv[3])).snapshot().dump();
        else {
            if((argc!=4&&argc!=5)||std::string_view(argv[2])!="apply"||(argc==5&&std::string_view(argv[4])!="--summary"))
                bad(std::string(usage));
            const auto doc=readFile(argv[3]);
            out=apply(doc,argc==5,step).dump();
        }
        if(out.size()>maxBytes-128)fail("MR_ECS_LIMIT","Snapshot exceeds 8 MiB; use --summary to omit it");
        std::cout<<out<<'\n';
        return 0;
    }catch(const Failure& e){
        std::cout<<Json{{"ok",false},{"code",e.code},{"operation_index",step},{"message",e.what()}}.dump()<<'\n';
        return 2;
    }catch(const Json::exception&){
        std::cout<<Json{{"ok",false},{"code","MR_ECS_JSON"},{"operation_index",step},{"message","Invalid ECS JSON"}}.dump()<<'\n';
        return 2;
    }catch(const std::exception&){
        std::cout<<Json{{"ok",false},{"code","MR_ECS_RUNTIME"},{"operation_index",step},{"message","Cannot run ECS batch"}}.dump()<<'\n';
        return 2;
    }
}
}  // namespace pixel::ecs
