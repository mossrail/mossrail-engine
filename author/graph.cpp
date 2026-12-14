#include "author/io.hpp"
#include <map>
#include <set>
#include <unistd.h>

namespace pixel::author {
Json explainBuild(const Path& file,const Path& cache) {
    auto spec=readJson(file);
    only(spec,{"version","nodes","profile"},"");
    integer(required(spec,"version",""),1,1,"/version");
    const auto& nodes=required(spec,"nodes","");
    if (!nodes.is_object() || nodes.empty() || nodes.size()>256) throw Error("graph needs 1..256 node ids","/nodes");
    std::map<std::string,std::string> keys;
    std::set<std::string> active;
    std::vector<std::string> chain;
    Json result=Json::array();
    bool cached=std::filesystem::is_regular_file(cache);
    const auto baseline=cached?readJson(cache).at("keys"):Json::object();
    std::function<std::string(const std::string&)> visit=[&](const std::string& id) {
        if (keys.contains(id)) return keys.at(id);
        if (!nodes.contains(id)) throw Error("missing dependency","/nodes",id);
        if (!active.insert(id).second) {
            Error error("dependency cycle","/nodes",id);
            error.details["chain"]=chain;error.details["chain"].push_back(id);throw error;
        }
        chain.push_back(id);
        const auto& node=nodes.at(id);
        only(node,{"kind","file","dependencies","settings"},"/nodes");
        Json related=Json::object();
        const auto deps=node.value("dependencies",Json::array());
        list(deps,0,64,"/nodes/dependencies");
        for (const auto& dependency:deps) {
            auto name=string(dependency,"/nodes/dependencies");
            if (related.contains(name)) throw Error("duplicate dependency","/nodes/dependencies",id);
            related[name]=visit(name);
        }
        auto path=dependencyPath(file.parent_path(),string(required(node,"file","/nodes"),"/nodes/file"));
        auto local=hash(readBytes(path));
        auto key=hash(Json{{"compiler","pixel-graph-1"},{"profile",spec.value("profile",std::string("authoring"))},
                           {"source",local},{"id",id},{"dependencies",related},{"config",node.value("settings",Json::object())},
                           {"kind",string(required(node,"kind","/nodes"),"/nodes/kind")}}.dump());
        bool hit=baseline.contains(id) && baseline[id]==key;
        result.push_back({{"id",id},{"content",local},{"key",key},{"dependencies",related},{"hit",hit},
                         {"reason",hit?"same_content_and_dependency_keys":baseline.contains(id)?"content_or_dependency_changed":"uncached"}});
        keys.emplace(id,key);
        active.erase(id);chain.pop_back();
        return key;
    };
    for (const auto& [id,node]:nodes.items()) visit(id);
    if (!cache.empty()) {
        auto parent=cache.has_parent_path()?cache.parent_path():Path(".");
        auto tmp=(parent/".pixel-graph-XXXXXX").string();
        int fd=mkstemp(tmp.data());
        if (fd<0) throw Error("cannot stage graph index","/cache");
        close(fd);
        try {
            writeText(tmp,Json{{"version",1},{"keys",keys}}.dump(2)+"\n");
            std::filesystem::rename(tmp,cache);
        } catch (...) {std::error_code ignored;std::filesystem::remove(tmp,ignored);throw;}
    }
    return {{"version",1},{"nodes",result},{"cache",cache.empty()?Json(nullptr):Json(cache.string())},
            {"scope","dependency fingerprints; artifact compilation remains explicit"}};
}
}
