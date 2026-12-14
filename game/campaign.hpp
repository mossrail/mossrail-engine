#pragma once
#include "author/asset.hpp"
#include "author/ui.hpp"

namespace pixel::game {
using namespace author;
struct Object { Point at; std::string text,name; };
struct Mirror { Point at; bool slash; };
struct Chapter {
    std::string title, subtitle, music, theme, intro;
    Rows map;
    Point spawn, gate, lamp, target;
    int direction{};
    std::vector<Mirror> mirrors;
    std::vector<Object> memories;
    Object friendNpc;
};
struct Campaign {
    explicit Campaign(const Path& path);
    Path root;
    Json document;
    std::string revision;
    std::vector<Chapter> chapters;
    std::map<std::string,Image> art;
    std::unique_ptr<Interface> interface;
    int attemptLimit{};
    bool authoredRules{},newPlus{},dialogue{};
};
struct Ray {
    std::vector<Point> points;
    bool lit{};
};
struct State {
    explicit State(const Campaign& campaign);
    const Campaign& campaign;
    size_t chapter{};
    Point position, prior;
    int facing{2};
    std::vector<Mirror> mirrors;
    std::vector<std::vector<bool>> memories;
    std::string mode="title", notice, lastEvent="title", ending;
    int turn{}, steps{}, rotations{};
    int attempt{},cycle{},revealTurn{};
    bool skipDialogue{};
    std::string speaker;
    Json history=Json::array();
    Ray ray() const;
    void apply(std::string_view action);
    Json summary() const;
    void restore(const Json& save);
    Json save() const;
    void setChapter(size_t next);
};
Image draw(const State& state,bool portrait,int clock,int phase=6);
Json captureCampaign(const Campaign& game,const Path& replay,const Path& out,bool portrait=false);
Json scaffoldCampaign(const Path& source,const Path& destination,std::string_view id);
Json inspectCampaign(const Campaign& game);
Json gameAudio(const Campaign& game);
void campaignSession(const Campaign& game,const Path& outputs);
}
