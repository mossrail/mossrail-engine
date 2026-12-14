#include "author/atelier.hpp"
#include "author/asset.hpp"
#include "author/production.hpp"
#include "author/studio.hpp"
#include "author/quality.hpp"
#include "author/ui.hpp"
#include "game/campaign.hpp"
#include <algorithm>
#include <map>
#include <set>

namespace pixel::author {
namespace {
void slug(std::string_view id) {
    if (id.empty() || id.size()>64 || id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-_")!=std::string_view::npos)
        throw Error("expected an identifier with lowercase ASCII letters, digits, dash or underscore","/id",std::string(id));
}
void original(const Path& src,const Path& out) {
    auto bytes=readBytes(src);
    writeText(out,std::string_view(reinterpret_cast<const char*>(bytes.data()),bytes.size()));
}
Json inventory(const Path& directory) {
    Json files=Json::object();
    if (!std::filesystem::is_directory(directory) || std::filesystem::is_symlink(directory))
        throw Error("cache artifact must be a regular directory","/cache");
    for (const auto& entry:std::filesystem::recursive_directory_iterator(directory)) {
        if (entry.is_symlink()) throw Error("symlink in artifact","/cache");
        if (entry.is_regular_file())
            files[entry.path().lexically_relative(directory).generic_string()]=hash(readBytes(entry.path()));
    }
    return files;
}
class Inputs {
public:
    explicit Inputs(Path home):root(std::filesystem::canonical(home.empty()?Path("."):home)) {}
    void include(const Path& path) {
        auto normalized=std::filesystem::canonical(path);
        auto relative=normalized.lexically_relative(root);
        if (relative.empty() || *relative.begin()=="..") throw Error("cache input escapes atelier root","/steps/inputs");
        auto id=relative.generic_string();
        if (seen.size()>=1024 && !seen.contains(id)) throw Error("atelier input count exceeds 1024","/steps/inputs");
        if (!seen.insert(id).second) return;
        if (std::filesystem::is_directory(normalized)) {
            for (const auto& entry:std::filesystem::recursive_directory_iterator(normalized))
                if (entry.is_regular_file()) include(entry.path());
            return;
        }
        auto bytes=readBytes(normalized);
        total+=bytes.size();
        if (total>256*1024*1024) throw Error("atelier inputs exceed 256 MiB","/steps/inputs");
        hashes[id]=hash(bytes);
        if (normalized.extension()==".json") scan(readJson(normalized),normalized.parent_path());
    }
    Json hashes=Json::object();
private:
    Path root;
    std::set<std::string> seen;
    size_t total{};
    void scan(const Json& node,const Path& parent) {
        if (node.is_structured()) for (const auto& child:node) scan(child,parent);
        if (!node.is_string()) return;
        const auto& name=node.get_ref<const std::string&>();
        if (name.empty() || name.size()>240 || name.find_first_of("\n\r\t")!=std::string::npos) return;
        Path relative(name);
        if (relative.is_absolute() || name.find_first_of("*?")!=std::string::npos) return;
        auto extension=relative.extension().string();
        std::error_code ec;
        auto path=parent/relative;
        if (extension.empty()) {
            if (std::filesystem::is_directory(path,ec) &&
                (std::filesystem::is_regular_file(path/"project.json",ec) || std::filesystem::is_regular_file(path/"project.toml",ec))) include(path);
        } else if (std::filesystem::is_regular_file(path,ec)) include(path);
    }
};
struct Step {std::string id,kind,role,file;Json data;};
}
Json atelier(const Path& input,const Path& output,bool execute,const Path& cache) {
    const auto spec=readJson(input);
    only(spec,{"version","id","brief","roles","steps","require_choices"},"");
    integer(required(spec,"version",""),1,1,"/version");
    auto id=string(required(spec,"id",""),"/id");slug(id);
    auto root=input.parent_path();
    auto brief=string(required(spec,"brief",""),"/brief");
    if (readText(dependencyPath(root,brief)).size()<120) throw Error("brief must describe audience, identity and acceptance","/brief");
    const auto& roles=required(spec,"roles","");
    if (!roles.is_object()||roles.size()<2||roles.size()>16) throw Error("atelier needs 2..16 named roles","/roles");
    Json receipts=Json::array();
    for (auto& [key,doc]:roles.items()) {
        slug(key);
        auto ref=string(doc,"/roles");
        auto file=dependencyPath(root,ref);
        if (file.extension()!=".md") throw Error("agent role requires a markdown file","/roles",key);
        auto description=readText(file);
        if (description.size()<120 || description.find("## Evidências")==std::string::npos)
            throw Error("agent role must declare evidence under ## Evidências","/roles",key);
        receipts.push_back({{"id",key},{"file",ref},{"sha256",hash(description)}});
    }
    auto& steps=required(spec,"steps","");
    list(steps,1,32,"/steps");
    std::map<std::string,Step> ordered;
    for (auto& data:steps) {
        only(data,{"id","kind","role","file","needs","tick","game","replay","view","aspect","sources","mp4","inputs"},"/steps");
        Step step{string(data.at("id"),"/steps/id"),string(data.at("kind"),"/steps/kind"),
                  string(data.at("role"),"/steps/role"),string(data.at("file"),"/steps/file"),data};
        slug(step.id);
        if (!roles.contains(step.role)) throw Error("step references missing agent role","/steps/role",step.id);
        if (step.kind!="paint"&&step.kind!="art_check"&&step.kind!="sprite"&&step.kind!="rig_scene"&&
            step.kind!="ui"&&step.kind!="game_capture"&&step.kind!="trailer"&&step.kind!="choices"&&step.kind!="character")
            throw Error("step type is not part of the offline allowlist","/steps/kind",step.id);
        dependencyPath(root,step.file);
        if (!ordered.emplace(step.id,std::move(step)).second) throw Error("duplicate atelier step","/steps/id");
    }
    std::set<std::string> visiting,done;
    std::vector<const Step*> queue;
    std::function<void(const std::string&)> bind=[&](const auto& key) {
        if (done.contains(key)) return;
        if (!ordered.contains(key)||!visiting.insert(key).second) throw Error("missing or cyclic atelier dependency","/steps/needs",key);
        auto& step=ordered.at(key);
        auto dependencies=step.data.value("needs",Json::array());
        list(dependencies,0,16,"/steps/needs");
        for (auto& dep:dependencies) bind(string(dep,"/steps/needs"));
        visiting.erase(key);done.insert(key);queue.push_back(&step);
    };
    for (const auto& s:steps) bind(s["id"].get<std::string>());
    if (spec.value("require_choices",false)) {
        for (const auto* s:queue) if (s->kind=="paint" || s->kind=="rig_scene" || s->kind=="game_capture" || s->kind=="ui") {
            std::set<std::string> examined;
            std::function<bool(const Step&)> hasChoices=[&](const Step& step) {
                if (!examined.insert(step.id).second) return false;
                if (step.kind=="choices") return true;
                for (const auto& need:step.data.value("needs",Json::array()))
                    if (hasChoices(ordered.at(need.get<std::string>()))) return true;
                return false;
            };
            if (!hasChoices(*s)) throw Error("production step needs structural choices upstream","/steps/needs",s->id);
        }
    }
    Json stages=Json::array();
    for (auto step:queue) stages.push_back({{"id",step->id},{"kind",step->kind},{"agent",step->role},
          {"file",step->file},{"needs",step->data.value("needs",Json::array())},
          {"sha256",hash(readBytes(dependencyPath(root,step->file)))},{"status","planned"}});
    Json report{{"version",1},{"atelier",id},{"brief",brief},{"source_revision",hash(spec.dump())},
                {"agents",receipts},{"steps",stages},{"editorial_status","ready_for_independent_review"}};
    if (!execute) {report["editorial_status"]="plan_only";return report;}
    Json prior=Json::object();
    if (!cache.empty()) {
        if (std::filesystem::is_symlink(cache)) throw Error("cache root must not be a symlink","/cache");
        auto saved=readJson(cache/"atelier.json");
        for (const auto& step:saved.at("steps")) prior[step.at("id").get<std::string>()]=step;
    }
    const auto compiler=hash(readBytes("/proc/self/exe"));
    const auto briefHash=hash(readBytes(dependencyPath(root,brief)));
    std::map<std::string,std::string> signatures;
    bundle(output,[&](const Path& out) {
        for (size_t i=0;i<queue.size();++i) {
            const auto& step=*queue[i];
            Path target=out/step.id,file=dependencyPath(root,step.file);
            Inputs inputs(root);
            inputs.include(file);
            if (step.data.contains("replay")) inputs.include(dependencyPath(root,string(step.data["replay"],"/steps/replay")));
            for (auto field:{"sources","inputs"}) {
                auto refs=step.data.value(field,Json::array());
                list(refs,0,32,"/steps/inputs");
                for (const auto& ref:refs) inputs.include(dependencyPath(root,string(ref,"/steps/inputs")));
            }
            Json upstream=Json::object();
            for (const auto& n:step.data.value("needs",Json::array())) upstream[n.get<std::string>()]=signatures.at(n.get<std::string>());
            auto key=hash(Json{{"engine",compiler},{"brief",briefHash},{"roles",receipts},{"inputs",inputs.hashes},
                               {"step",step.data},{"upstream",upstream}}.dump());
            signatures[step.id]=key;
            auto& recorded=report["steps"][i];
            recorded["key"]=key;
            recorded["inputs"]=inputs.hashes;
            const bool cacheable=step.kind!="trailer" && step.kind!="art_check";
            auto cached=prior.value(step.id,Json::object());
            if (cacheable && cached.value("key",std::string{})==key && cached.contains("files")) {
                auto artifact=cache/step.id;
                if (std::filesystem::is_directory(artifact) && inventory(artifact)==cached["files"]) {
                    std::filesystem::copy(artifact,target,std::filesystem::copy_options::recursive);
                    recorded.update(Json{{"status","verified_cache_hit"},{"artifact",step.id},
                                         {"files",cached["files"]},{"result",cached["result"]}});
                    continue;
                }
            }
            Json outcome;
            int tick=integer(step.data.value("tick",Json(0)),0,3599,"/steps/tick");
            if (step.kind=="paint") outcome=renderStudio(file,target,tick);
            else if (step.kind=="choices" || step.kind=="character") {
                outcome=(step.kind=="choices"?reviewChoices:reviewCharacter)(file,target);
                if (outcome.value("status",std::string{})=="failed") {
                    Error error("atelier review gate failed","/steps",step.id);
                    error.details=outcome;
                    throw error;
                }
            }
            else if (step.kind=="sprite") outcome=renderAsset(loadAsset(file),target);
            else if (step.kind=="rig_scene") outcome=renderScene(file,target,step.data.contains("tick")?tick:-1,true);
            else if (step.kind=="game_capture") {
                game::Campaign game(file);
                auto replay=dependencyPath(root,string(step.data.at("replay"),"/steps/replay"));
                outcome=game::captureCampaign(game,replay,target,step.data.value("aspect",std::string("wide"))=="vertical");
            } else if (step.kind=="ui") {
                Interface interface(file);
                auto view=string(step.data.at("view"),"/steps/view");
                Json tokens{{"chapter","Oficina do Pomar"},{"story","Acenda a lanterna que aponta o caminho."},{"signal","LUZ"}};
                bundle(target,[&](const Path& preview) {
                    outcome=Json::object();
                    for (Point size:std::array<Point,4>{{{320,180},{240,320},{768,1024},{1024,768}}}) {
                        Image img(size.x,size.y);
                        std::ranges::fill(img.pixels,Pixel{120,149,110,255});
                        auto nodes=interface.layout(view,size,tokens);
                        if (!interface.safe(nodes,size))
                            throw Error("interface view empty or cropped by safe area","/steps/view",step.id);
                        interface.draw(img,view,tokens);
                        auto name=size.x==320?"wide":size.x==240?"vertical":size.x==768?"tablet-portrait":"tablet-landscape";
                        rgbaPng(preview/(std::string(name)+".png"),img,2);
                        outcome[name]=nodes;
                    }
                    writeText(preview/"layout.json",outcome.dump(2)+"\n");
                });
            } else {
                auto refs=step.data.value("sources",Json::array());
                list(refs,0,24,"/steps/sources");
                std::filesystem::create_directories(out/"provenance");
                auto config=readJson(file);
                if (step.kind=="art_check") {
                    for (const auto& ref:refs) {
                        auto originalName=string(ref,"/steps/sources");
                        auto source=dependencyPath(root,originalName);
                        auto filename=source.filename();
                        auto dest=out/filename;
                        if (!std::filesystem::exists(dest)) original(source,dest);
                        else if (hash(readBytes(source))!=hash(readBytes(dest))) throw Error("source filename conflict","/steps/sources");
                    }
                }
                auto runtime=out/(step.id+".input.json");
                writeText(runtime,config.dump(2)+"\n");
                if (step.kind=="art_check") {
                    outcome=checkDirection(runtime);
                    if (outcome["status"]=="failed") {
                        Error error("atelier art-direction gate failed","/steps",step.id);
                        error.details=outcome;throw error;
                    }
                    std::filesystem::create_directory(target);
                    writeText(target/"report.json",outcome.dump(2)+"\n");
                } else {
                    outcome=renderTrailer(runtime,target,step.data.value("mp4",false));
                }
            }
            if (outcome.contains("output")) outcome["output"]=step.id;
            report["steps"][i]["status"]="verified_execution";
            report["steps"][i]["artifact"]=step.id;
            report["steps"][i]["result"]=std::move(outcome);
            report["steps"][i]["files"]=inventory(target);
        }
        writeText(out/"atelier.json",report.dump(2)+"\n");
    });
    report["output"]=output.string();
    return report;
}
}
