#include "game/campaign.hpp"
#include <iostream>
#include <map>

namespace pixel {
int gameMain(int argc,char** argv) {
    using namespace game;
    try {
        if (argc<3 || std::string_view(argv[2])=="--help") {
            std::cout<<"engine game inspect --in GAME\nengine game audio --in GAME\nengine game session --in GAME --out DIRECTORY\n"
                       "engine game scaffold --in GAME --out DIRECTORY --id ID\n"
                       "engine game capture --in GAME --replay INPUT --out DIRECTORY [--portrait]\n";
            return 0;
        }
        std::string_view verb=argv[2];
        std::map<std::string,Path> args;
        bool portrait=false;
        for (int i=3;i<argc;++i) {
            std::string opt=argv[i];
            if (opt=="--portrait") {portrait=true;continue;}
            if (opt=="--json") continue;
            if (opt!="--in" && opt!="--out" && opt!="--replay" && opt!="--id") throw Error("unknown campaign option");
            if (++i>=argc || args.contains(opt)) throw Error("missing or repeated campaign option");
            args.emplace(opt,argv[i]);
        }
        if (verb=="scaffold") {
            std::cout<<scaffoldCampaign(args.at("--in"),args.at("--out"),args.at("--id").string()).dump(2)<<'\n';
            return 0;
        }
        Campaign game(args.at("--in"));
        if (verb=="inspect") std::cout<<inspectCampaign(game).dump(2)<<'\n';
        else if (verb=="audio") std::cout<<gameAudio(game).dump(2)<<'\n';
        else if (verb=="session") campaignSession(game,args.at("--out"));
        else if (verb=="capture") std::cout<<captureCampaign(game,args.at("--replay"),args.at("--out"),portrait).dump(2)<<'\n';
        else throw Error("unknown campaign command");
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<Json{{"diagnostics",Json::array({{{"code","campaign_error"},{"severity","error"},{"message",e.what()}}})}}.dump()<<'\n';
        return 1;
    }
}
}
