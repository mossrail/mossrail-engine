#include "game/campaign.hpp"
#include <set>

namespace pixel::game {
Json scaffoldCampaign(const Path& source,const Path& destination,std::string_view id) {
    if (id.empty() || id.size()>48 || id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-")!=id.npos)
        throw Error("use a lower-case project id with letters, numbers and hyphens","/id");
    Campaign base(source);
    auto doc=base.document;
    doc["id"]=id;
    doc["title"]="A primeira luz";
    doc["chapters"]=Json::array({base.document["chapters"][0]});
    doc["chapters"][0]["friend"]["name"]="Nina da Oficina do Pomar";
    doc["rules"]={{"new_game_plus",true},{"dialogue",true},{"attempt_limit",80}};
    std::set<std::string> files;
    auto add=[&](const Json& ref){files.insert(string(ref,"/scaffold"));};
    add(doc["interface"]);
    add(doc["chapters"][0]["music"]);
    auto score=Path(doc["chapters"][0]["music"].get<std::string>());
    score.replace_extension(".score.json");
    if (std::filesystem::is_regular_file(base.root/score)) add(score.generic_string());
    auto interfacePath=dependencyPath(base.root,doc.at("interface").get<std::string>());
    auto interface=readJson(interfacePath);
    auto relative=[&](const Path& parent,const Json& target){
        auto path=dependencyPath(parent,string(target,"/scaffold"));
        files.insert(path.lexically_relative(std::filesystem::canonical(base.root.empty()?Path("."):base.root)).generic_string());
        return path;
    };
    auto font=relative(interfacePath.parent_path(),interface.at("font"));
    relative(font.parent_path(),readJson(font).at("atlas"));
    if (doc.contains("font")) {
        auto path=dependencyPath(base.root,doc["font"].get<std::string>());
        add(doc["font"]);
        relative(path.parent_path(),readJson(path).at("atlas"));
    }
    for (auto& entry:interface.value("skins",Json::object())) relative(interfacePath.parent_path(),entry.at("file"));
    for (auto& entry:interface.value("images",Json::object())) relative(interfacePath.parent_path(),entry);
    for (const auto& [name,ref]:doc["art"].items()) add(ref);
    if (!interface["views"].contains("dialogue") && interface["colors"].is_object() &&
        !interface["colors"].empty() && interface.contains("skins") && !interface["skins"].empty()) {
        auto ink=interface["colors"].contains("ink")?std::string("ink"):interface["colors"].begin().key();
        auto skin=interface["skins"].begin().key();
        interface["views"]["dialogue"]=Json::array({
            {{"id","box"},{"kind","panel"},{"skin",skin},{"x","center"},{"y","end"},{"at",{0,-6}},{"size",{220,49}}},
            {{"id","speaker"},{"kind","text"},{"bind","speaker"},{"color",ink},{"x","center"},{"y","end"},{"at",{0,-32}},{"size",{198,17}},{"lines",2}},
            {{"id","story"},{"kind","text"},{"bind","story"},{"color",ink},{"x","center"},{"y","end"},{"at",{0,-10}},{"size",{198,20}},{"lines",2},{"reveal",true}}
        });
    }
    bundle(destination,[&](const Path& dir){
        for (const auto& name:files) {
            auto from=dependencyPath(base.root,name);
            auto target=dir/name;
            std::filesystem::create_directories(target.parent_path());
            std::filesystem::copy_file(from,target);
        }
        writeText(dir/doc.at("interface").get<std::string>(),interface.dump(2)+"\n");
        writeText(dir/"campaign.json",doc.dump(2)+"\n");
        if (std::filesystem::is_regular_file(base.root/"ASSET_PROVENANCE.md"))
            std::filesystem::copy_file(base.root/"ASSET_PROVENANCE.md",dir/"ASSET_PROVENANCE.md");
        writeText(dir/"README.md",
            "# A primeira luz\n\nMinicampanha de espelhos com um capítulo. Preserve a autoria e as licenças do pacote de arte indicado no comando scaffold.\n\n"
            "Edite campaign.json e interface.json. Inspecione com `engine game inspect --in campaign.json` e "
            "use `engine game session --in campaign.json --out frames` com um diretório frames existente. "
            "A sessão recebe uma ação JSON por linha e devolve estado e save reproduzível.\n");
        Campaign check(dir/"campaign.json");
    });
    return {{"campaign","campaign.json"},{"id",id},{"chapters",1},{"source_revision",base.revision},{"output",destination.string()}};
}
}
