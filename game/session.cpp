#include "game/campaign.hpp"
#include "author/mix.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>

namespace pixel::game {
namespace {
constexpr std::array<std::string_view,4> stems{"music","ambience","sfx","voice_ui"};
Sfx effect(std::string_view event) {
    Sfx s;
    s.shape=Wave::triangle;s.from=392;s.to=660;s.attack=.009;s.decay=.16;s.sustain=.17;s.release=.1;s.gain=.25;
    if (event=="walk") {s.shape=Wave::pink;s.decay=.025;s.release=.01;s.gain=.07;}
    else if (event=="turn") {s.from=523;s.to=871;s.decay=.08;s.gain=.22;}
    else if (event=="lit" || event=="ending") {s.from=440;s.to=1320;s.attack=.015;s.decay=.43;s.gain=.31;}
    else if (event=="memory") {s.from=660;s.to=991;s.decay=.21;}
    return s;
}
bool audible(std::string_view e) {return e=="walk" || e=="turn" || e=="lit" || e=="memory" || e=="ending" || e=="chapter";}
int16_t sample(double n) {return static_cast<int16_t>(std::lround(std::clamp(n,-1.,1.)*32767));}
std::string label(int f) {std::ostringstream s;s<<"frames/frame-"<<std::setw(5)<<std::setfill('0')<<f<<".png";return s.str();}
void replay(State& state,const Json& actions) {
    list(actions,0,4096,"/actions");
    for (auto& action:actions) state.apply(string(action,"/actions"));
}
}
Json inspectCampaign(const Campaign& game) {
    State state(game);
    return {{"version",1},{"id",game.document["id"]},{"title",game.document["title"]},{"tagline",game.document["tagline"]},
            {"description",game.document["intro"]},{"credits",game.document["credits"]},{"revision",game.revision},
            {"chapters",game.chapters.size()},{"state",state.summary()},{"landscape",{320,180}},{"portrait",{240,320}}};
}
void campaignSession(const Campaign& game,const Path& outputs) {
    if (!std::filesystem::is_directory(outputs)) throw Error("session directory must exist","/out");
    auto state=std::make_unique<State>(game);
    std::string line;
    while (std::getline(std::cin,line)) {
        try {
            if (line.size()>128*1024) throw Error("request too large");
            auto data=Json::parse(line);
            only(data,{"action","restore","portrait","animate","clock","new"},"");
            bool changed=false;
            if (data.value("new",false)) {state=std::make_unique<State>(game);changed=true;}
            if (data.contains("restore")) {
                auto candidate=std::make_unique<State>(game);
                candidate->restore(data["restore"]);
                state=std::move(candidate);changed=true;
            }
            if (data.contains("action")) {state->apply(string(data["action"],"/action"));changed=true;}
            bool portrait=data.value("portrait",false);
            int clock=integer(data.value("clock",Json(state->turn*8)),0,2000000,"/clock");
            Json images=Json::array();
            bool animate=changed && data.value("animate",true) && state->lastEvent=="walk";
            for (int phase:std::array{2,4,6}) {
                if (!animate && phase!=6) continue;
                std::string name="pose-"+std::to_string(phase)+".png";
                rgbaPng(outputs/name,draw(*state,portrait,clock+phase,phase));
                images.push_back(name);
            }
            std::cout<<Json{{"ok",true},{"state",state->summary()},{"images",images}}.dump()<<std::endl;
        } catch (const std::exception& e) {
            std::cout<<Json{{"ok",false},{"code","invalid_session_request"},{"message",e.what()}}.dump()<<std::endl;
        }
    }
}
Json captureCampaign(const Campaign& game,const Path& script,const Path& out,bool portrait) {
    auto data=readJson(script);
    only(data,{"version","setup","timeline","reduced_motion","reduced_audio"},"");
    integer(required(data,"version",""),1,1,"/version");
    bool reducedMotion=data.value("reduced_motion",false),reducedAudio=data.value("reduced_audio",false);
    State state(game);
    replay(state,data.value("setup",Json::array()));
    const auto& sequence=required(data,"timeline","");
    list(sequence,1,1024,"/timeline");
    int ticks=0;
    for (auto& cue:sequence) {
        only(cue,{"action","ticks"},"/timeline");
        ticks+=integer(cue.at("ticks"),1,360,"/timeline/ticks");
    }
    if (ticks>3600) throw Error("capture exceeds 3600 frames","/timeline");
    std::vector<std::vector<int16_t>> beds;
    for (const auto& c:game.chapters) beds.push_back(readWav(dependencyPath(game.root,c.music)));
    std::array<std::vector<int16_t>,4> tracks;
    std::vector<int16_t> master;
    std::array<double,4> peaks{};
    double masterPeak=0;
    int clips=0;
    Song empty;
    Mixer fx(empty,20260408,false);
    Json manifest{{"version",1},{"kind","gameplay"},{"timebase",{1,60}},{"start",0},{"end",ticks},
                  {"resolution",portrait?Json::array({240,320}):Json::array({320,180})},
                  {"frames",Json::array()},{"campaign_revision",game.revision},{"script_sha256",hash(readBytes(script))}};
    int f=0,musicFrame=0;
    size_t lastChapter=state.chapter;
    bundle(out,[&](const Path& root) {
        std::filesystem::create_directory(root/"frames");
        std::ofstream trace(root/"trace.jsonl");trace.exceptions(std::ios::failbit | std::ios::badbit);
        for (auto& cue:sequence) {
            const int start=f;
            if (cue.contains("action")) {
                state.apply(string(cue["action"],"/timeline/action"));
                if (audible(state.lastEvent)) fx.trigger(effect(state.lastEvent));
            }
            if (lastChapter!=state.chapter) {musicFrame=0;lastChapter=state.chapter;}
            int n=cue["ticks"];
            for (int p=0;p<n;++p,++f,++musicFrame) {
                auto pic=draw(state,portrait,reducedMotion?0:f,reducedMotion?6:cue.contains("action")?p+1:6);
                auto name=label(f);
                rgbaPng(root/name,pic);
                manifest["frames"].push_back({{"tick",f},{"file",name},{"sha256",hash(readBytes(root/name))}});
                std::array<double,frameSamples> sounds{};
                fx.rawFrame(sounds);
                const auto& song=beds[state.chapter];
                if (song.empty()) throw Error("empty campaign score");
                for (int i=0;i<frameSamples;++i) {
                    auto dry=sounds[i]*(reducedAudio?.65:1.);
                    double music=song[(musicFrame*frameSamples+i)%song.size()]/32768.*(1-std::min(.4,std::abs(dry)*1.6));
                    if (reducedAudio) music*=.35;
                    std::array<double,4> values{music,0,dry,0};
                    for (size_t b=0;b<values.size();++b) {
                        tracks[b].push_back(sample(values[b]));
                        peaks[b]=std::max(peaks[b],std::abs(values[b]));
                    }
                    double sum=music+dry;
                    masterPeak=std::max(masterPeak,std::abs(sum));
                    clips+=std::abs(sum)>1;
                    master.push_back(sample(sum));
                }
            }
            trace<<Json{{"tick",f-1},{"start",start},{"action",cue.value("action",std::string{})},{"state",state.summary()}}.dump()<<'\n';
        }
        trace.close();
        manifest["trace_sha256"]=hash(readBytes(root/"trace.jsonl"));
        rgbaPng(root/"screenshot.png",draw(state,portrait,reducedMotion?0:f));
        writeWav(root/"audio.wav",master);
        Json audio{{"sha256",hash(readBytes(root/"audio.wav"))},{"samples",master.size()},{"rate",sampleRate},
                    {"master",{{"peak_before_clamp",masterPeak},{"clipped_samples",clips}}},{"stems",Json::object()}};
        for (size_t i=0;i<stems.size();++i) {
            const auto file=std::string(stems[i])+".wav";
            writeWav(root/file,tracks[i]);
            audio["stems"][stems[i]]={{"file",file},{"sha256",hash(readBytes(root/file))},{"peak_before_clamp",peaks[i]}};
        }
        manifest["audio"]=std::move(audio);
        manifest["state"]=state.summary();
        writeText(root/"scene.json",manifest.dump(2)+"\n");
    });
    return {{"frames",ticks},{"output",out.string()},{"state",state.summary()},{"audio",manifest["audio"]["master"]}};
}
Json gameAudio(const Campaign& game) {
    size_t musicFiles=0;
    for (auto& chapter:game.chapters) {
        auto target=dependencyPath(game.root,chapter.music);
        auto score=readJson(target.parent_path()/(target.stem().string()+".score.json"));
        list(score,4,4,"/score");
        Song song;
        int count=0;
        for (size_t c=0;c<4;++c) {
            song[c]=parseMml(score[c].get<std::string>(),"chromatic",c);
            if (!song[c].empty()) count=std::max(count,song[c].back().sample+song[c].back().length);
        }
        Mixer mixer(song,20260408+musicFiles++,true);
        std::vector<int16_t> pcm;
        pcm.reserve(count);
        for (int i=0;i<count;i+=frameSamples) mixer.frame(pcm);
        pcm.resize(count);
        for (size_t i=0;i<std::min(size_t(1200),pcm.size()/2);++i) {
            pcm[i]=int16_t(pcm[i]*double(i)/1200);
            auto pos=pcm.size()-1-i;pcm[pos]=int16_t(pcm[pos]*double(i)/1200);
        }
        writeWav(target,pcm);
    }
    for (auto key:{"turn","lit","memory","walk","ending"}) {
        Voice v(effect(key),1701);
        std::vector<int16_t> pcm;
        while (v.age<v.duration) pcm.push_back(sample(v.next()));
        writeWav(game.root/"assets"/(std::string("fx-")+key+".wav"),pcm);
    }
    return {{"music",musicFiles},{"sfx",5},{"sample_rate",sampleRate}};
}
}
