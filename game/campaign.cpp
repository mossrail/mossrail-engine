#include "game/campaign.hpp"
#include <algorithm>
#include <set>

namespace pixel::game {
namespace {
constexpr std::array<Point,4> directions{{{0,-1},{1,0},{0,1},{-1,0}}};
constexpr std::array<std::string_view,4> moves{"up","right","down","left"};
bool same(Point a,Point b) { return a.x==b.x && a.y==b.y; }
int distance(Point a,Point b) {return std::abs(a.x-b.x)+std::abs(a.y-b.y);}
Point add(Point a,Point b) {return {a.x+b.x,a.y+b.y};}
bool inside(Point p) {return p.x>=0 && p.x<13 && p.y>=0 && p.y<8;}
bool wall(const Chapter& c,Point p) {return !inside(p) || std::string_view("#~").find(c.map[p.y][p.x])!=std::string_view::npos;}
Json coordinate(Point p) {return Json::array({p.x,p.y});}
}
Campaign::Campaign(const Path& path):root(path.parent_path()),document(readJson(path)),revision(hash(document.dump())) {
    only(document,{"version","id","title","tagline","intro","ending","art","font","interface","chapters","credits","rules"},"");
    integer(required(document,"version",""),1,1,"/version");
    for (auto field:{"id","title","tagline","intro","ending","credits"}) string(required(document,field,""),field);
    if (document.contains("rules")) {
        const auto& rules=document["rules"];
        only(rules,{"attempt_limit","new_game_plus","dialogue"},"/rules");
        authoredRules=true;
        attemptLimit=integer(rules.value("attempt_limit",Json(0)),0,2048,"/rules/attempt_limit");
        newPlus=rules.value("new_game_plus",false);
        dialogue=rules.value("dialogue",false);
    }
    auto& stages=required(document,"chapters","");
    list(stages,1,8,"/chapters");
    for (const auto& value:stages) {
        only(value,{"title","subtitle","theme","intro","music","map","spawn","gate","lamp","target",
                    "direction","mirrors","memories","friend"},"/chapters");
        Chapter next;
        for (auto field:{"title","subtitle","intro","theme","music"}) string(required(value,field,"/chapters"),field);
        next.title=value["title"];next.subtitle=value["subtitle"];next.theme=value["theme"];
        next.intro=value["intro"];next.music=value["music"];
        dependencyPath(root,next.music);
        list(required(value,"map","/chapters"),8,8,"/chapters/map");
        next.map=value["map"].get<Rows>();
        for (auto& row:next.map) if (row.size()!=13 || row.find_first_not_of("#~.=,")!=std::string::npos)
            throw Error("expected thirteen map tiles","/chapters/map");
        std::set<std::pair<int,int>> occupied;
        auto site=[&](const Json& p,std::string_view label) {
            auto at=point(p,label);
            if (wall(next,at) || !occupied.emplace(at.x,at.y).second) throw Error("objects share a tile or intersect terrain",std::string(label));
            return at;
        };
        next.spawn=site(required(value,"spawn","/chapters"),"/chapters/spawn");
        next.gate=site(required(value,"gate","/chapters"),"/chapters/gate");
        next.lamp=site(required(value,"lamp","/chapters"),"/chapters/lamp");
        next.target=site(required(value,"target","/chapters"),"/chapters/target");
        next.direction=integer(required(value,"direction","/chapters"),0,3,"/chapters/direction");
        const auto& mirrors=required(value,"mirrors","/chapters");
        list(mirrors,1,12,"/chapters/mirrors");
        for (auto& item:mirrors) {
            only(item,{"at","slash"},"/chapters/mirrors");
            next.mirrors.push_back({site(item.at("at"),"/chapters/mirrors"),item.at("slash").get<bool>()});
        }
        auto object=[&](const Json& item) {
            only(item,{"at","text","name"},"/chapters/object");
            return Object{site(item.at("at"),"/chapters/object"),string(item.at("text"),"/chapters/object/text"),item.value("name",std::string("Vizinho"))};
        };
        list(required(value,"memories","/chapters"),0,12,"/chapters/memories");
        for (auto& item:value["memories"]) next.memories.push_back(object(item));
        next.friendNpc=object(required(value,"friend","/chapters"));
        chapters.push_back(std::move(next));
    }
    const auto& assets=required(document,"art","");
    if (!assets.is_object() || assets.size()>100) throw Error("invalid campaign art map","/art");
    size_t artPixels=0;
    for (auto& [id,file]:assets.items()) {
        auto source=dependencyPath(root,string(file,"/art"));
        auto image=[&] {
            if (source.extension()!=".json") return readPng(source);
            auto asset=loadAsset(source);
            return asset.composite(asset.frames().front());
        }();
        artPixels+=image.pixels.size();
        if (artPixels>1800000) throw Error("campaign texture budget exceeded","/art");
        art.emplace(id,std::move(image));
    }
    for (auto& chapter:chapters) {
        for (auto key:{"sky","ground","meadow","water","bridge","wall","tree","flowers","friend","vista"})
            if (!art.contains(chapter.theme+"-"+key)) throw Error("missing chapter art "+chapter.theme+"-"+key,"/art");
    }
    for (auto key:{"hero-n0","hero-n1","hero-w0","hero-w1","hero-e0","hero-e1","hero-s0","hero-s1",
                   "mirror-slash","mirror-back","emitter","target-off","target-on","door-off","door-on","memory","brand","motif"})
        if (!art.contains(key)) throw Error("missing art "+std::string(key),"/art");
    for (const auto& chapter:chapters) {
        const auto& sky=art.at(chapter.theme+"-sky");
        if (sky.w<320 || sky.h<180 || art.at(chapter.theme+"-meadow").pixels.empty())
            throw Error("campaign backdrop requires at least 320 × 180 native pixels","/art");
    }
    interface=std::make_unique<Interface>(dependencyPath(root,document.at("interface").get<std::string>()));
}
State::State(const Campaign& game):campaign(game) {
    for (const auto& part:campaign.chapters) memories.emplace_back(part.memories.size(),false);
    setChapter(0);
    mode="title";
    notice=campaign.document["intro"];
}
void State::setChapter(size_t next) {
    chapter=next;
    attempt=0;
    speaker.clear();
    skipDialogue=false;
    const auto& level=campaign.chapters.at(chapter);
    mirrors=level.mirrors;
    position=prior=level.spawn;
    facing=2;
    notice=level.intro;
}
Ray State::ray() const {
    const auto& c=campaign.chapters[chapter];
    Ray result{{c.lamp},false};
    auto p=c.lamp;
    int dir=c.direction;
    std::array<bool,13*8*4> visited{};
    for (;;) {
        const auto next=add(p,directions[dir]);
        if (wall(c,next)) return result;
        auto index=(next.y*13+next.x)*4+dir;
        if (visited[index]) return result;
        visited[index]=true;
        result.points.push_back(next);
        if (same(next,c.target)) {result.lit=true;return result;}
        for (const auto& mirror:mirrors) if (same(mirror.at,next)) {
            constexpr std::array<int,4> slash{1,0,3,2}, back{3,2,1,0};
            dir=(mirror.slash?slash:back)[dir];
            break;
        }
        p=next;
    }
}
void State::apply(std::string_view action) {
    auto moving=std::ranges::find(moves,action);
    bool optional=campaign.authoredRules && (action=="checkpoint" || action=="new_plus" || action=="skip_dialogue" || action=="resume_dialogue");
    if (!optional && moving==moves.end() && action!="interact" && action!="start" && action!="reset" &&
        action!="choice_1" && action!="choice_2") throw Error("unknown campaign action","/action");
    if (history.size()>=4096) throw Error("campaign input budget exceeded","/history");
    history.push_back(action);
    ++turn;
    prior=position;
    lastEvent="ignored";
    const auto& c=campaign.chapters[chapter];
    if (mode=="title") {
        if (action=="start" || action=="interact") {mode="chapter";lastEvent="start";notice=c.intro;}
        return;
    }
    if (mode=="ending") {
        if (action=="choice_1" || action=="choice_2" || action=="interact") {
            ending=action=="choice_2"?"canção":"semente";
            notice=ending=="canção"?"Lume guardou a canção do rio. Todas as luzes responderam.":"Lume plantou a última luz. Na manhã seguinte, o vale floresceu.";
            mode="credits";lastEvent="ending";
        }
        return;
    }
    if (mode=="credits") {
        if (action=="new_plus" && campaign.newPlus) {
            ++cycle;
            setChapter(0);
            mode="chapter";
            ending.clear();
            lastEvent="new_plus";
        }
        return;
    }
    if (mode=="failed") {
        if (action=="checkpoint" || action=="reset" || action=="interact") {
            setChapter(chapter);
            mode="play";
            lastEvent="checkpoint_restored";
        }
        return;
    }
    if (mode=="chapter") {
        if (action=="start" || action=="interact") {mode="play";lastEvent="enter";notice="Gire os espelhos para levar a luz ao lampião.";}
        return;
    }
    if (action=="skip_dialogue" || action=="resume_dialogue") {
        if (campaign.dialogue && !speaker.empty()) {
            skipDialogue=action=="skip_dialogue";
            if (!skipDialogue) revealTurn=turn;
            lastEvent=std::string(action);
        }
        return;
    }
    if (action=="checkpoint") {setChapter(chapter);lastEvent="checkpoint_restored";return;}
    if (action=="reset") {setChapter(chapter);lastEvent="reset";notice="O caminho voltou ao começo. As lembranças ficaram com você.";return;}
    if (campaign.attemptLimit && (moving!=moves.end() || action=="interact")) {
        if (attempt>=campaign.attemptLimit) {
            mode="failed";
            notice="A lanterna apagou. Volte ao início deste capítulo.";
            lastEvent="failed";
            return;
        }
        ++attempt;
    }
    if (campaign.dialogue) {speaker.clear();skipDialogue=false;}
    auto mirrorAt=[&](Point p){return std::ranges::find_if(mirrors,[&](const auto& m){return same(m.at,p);});};
    if (moving!=moves.end()) {
        facing=moving-moves.begin();
        Point next=add(position,directions[facing]);
        if (wall(c,next) || mirrorAt(next)!=mirrors.end() || same(next,c.friendNpc.at) ||
            same(next,c.lamp) || same(next,c.target) || same(next,c.gate)) {
            lastEvent="bump";
            return;
        }
        position=next;
        ++steps;
        lastEvent="walk";
        for (size_t i=0;i<c.memories.size();++i)
            if (!memories[chapter][i] && same(position,c.memories[i].at)) {
                memories[chapter][i]=true;lastEvent="memory";notice=c.memories[i].text;
            }
        return;
    }
    if (action!="interact") return;
    Point front=add(position,directions[facing]);
    auto mirror=mirrorAt(front);
    if (mirror==mirrors.end()) {
        auto first=mirrors.end();
        for (auto it=mirrors.begin();it!=mirrors.end();++it) {
            if (distance(it->at,position)!=1) continue;
            if (first!=mirrors.end()) {first=mirrors.end();break;}
            first=it;
        }
        mirror=first;
    }
    if (mirror!=mirrors.end()) {
        bool before=ray().lit;
        mirror->slash=!mirror->slash;
        ++rotations;
        bool after=ray().lit;
        lastEvent=!before && after?"lit":"turn";
        notice=after?"O lampião despertou. O portal está aberto.":"O espelho virou. Siga o fio de luz.";
        return;
    }
    if (distance(c.gate,position)==1) {
        if (!ray().lit) {notice="O portal ainda dorme. Acenda o lampião para seguir.";lastEvent="gate_locked";return;}
        if (chapter+1==campaign.chapters.size()) {mode="ending";notice=campaign.document["ending"];lastEvent="finale";}
        else {setChapter(chapter+1);mode="chapter";lastEvent="chapter";}
        return;
    }
    if (distance(c.friendNpc.at,position)<=1) {
        notice=c.friendNpc.text;lastEvent="talk";
        if (campaign.dialogue) {speaker=c.friendNpc.name;revealTurn=turn;}
        return;
    }
    if (distance(c.target,position)<=1) {notice=ray().lit?"O lampião está aceso. Procure o portal.":"Guie a luz até este lampião.";lastEvent="hint";return;}
    notice="Chegue perto de um espelho, de um amigo ou do portal.";
    lastEvent="hint";
}
Json State::summary() const {
    const auto& level=campaign.chapters[chapter];
    Json states=Json::array(),beam=Json::array();
    for (auto m:mirrors) states.push_back({{"at",coordinate(m.at)},{"slash",m.slash}});
    auto light=ray();
    for (auto p:light.points) beam.push_back(coordinate(p));
    size_t count=0,total=0;
    for (const auto& row:memories) {count+=std::ranges::count(row,true);total+=row.size();}
    Json result={{"mode",mode},{"chapter",chapter+1},{"total_chapters",campaign.chapters.size()},{"theme",level.theme},
            {"title",level.title},{"subtitle",level.subtitle},{"notice",notice},{"position",coordinate(position)},
            {"facing",facing},{"turn",turn},{"steps",steps},{"rotations",rotations},{"mirrors",states},
            {"ray",beam},{"lit",light.lit},{"memories",count},{"memory_total",total},{"event",lastEvent},
            {"music",level.music},{"ending",ending},{"save",save()}};
    if (campaign.authoredRules) result.update(Json{{"cycle",cycle},{"attempt",attempt},
        {"attempt_limit",campaign.attemptLimit},{"speaker",speaker},{"dialogue_skipped",skipDialogue},
        {"checkpoint",{{"chapter",chapter+1},{"position",coordinate(level.spawn)}}}});
    return result;
}
Json State::save() const {
    return {{"version",campaign.authoredRules?2:1},{"campaign",campaign.document["id"]},{"revision",campaign.revision},{"actions",history}};
}
void State::restore(const Json& value) {
    only(value,{"version","campaign","revision","actions"},"/save");
    const int version=campaign.authoredRules?2:1;
    integer(required(value,"version","/save"),version,version,"/save/version");
    if (!history.empty()) throw Error("restore requires a fresh state","/save");
    if (required(value,"campaign","/save")!=campaign.document["id"] ||
        string(required(value,"revision","/save"),"/save/revision")!=campaign.revision)
        throw Error("checkpoint belongs to another campaign revision","/save/revision");
    auto& actions=required(value,"actions","/save");
    list(actions,0,4096,"/save/actions");
    for (const auto& a:actions) apply(string(a,"/save/actions"));
}
}
