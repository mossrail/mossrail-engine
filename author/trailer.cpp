#include "author/production.hpp"
#include "author/asset.hpp"
#include "author/mix.hpp"
#include "author/rig.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <memory>
#include <sstream>
#include <thread>
#include <unistd.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <spawn.h>

extern char** environ;

namespace pixel::author {
namespace {
std::string filename(int n) {
    std::ostringstream buffer;
    buffer<<"frame-"<<std::setw(5)<<std::setfill('0')<<n<<".png";
    return buffer.str();
}
std::string timecode(int tick,bool srt) {
    int milliseconds=(tick*1000+30)/60;
    std::ostringstream time;
    time<<std::setfill('0')<<std::setw(2)<<milliseconds/3600000<<':'
        <<std::setw(2)<<milliseconds/60000%60<<':'<<std::setw(2)<<milliseconds/1000%60
        <<(srt?',':'.')<<std::setw(3)<<milliseconds%1000;
    return time.str();
}
struct Source {
    Json manifest;
    std::vector<int> actions;
    Path root;
    std::vector<int16_t> audio;
    std::array<std::vector<int16_t>,4> stems;
    std::map<int,std::pair<Path,std::string>> frames;
    int zoom{},last{};
};
struct Shot {
    std::string id, caption, title, hook, mode, requested;
    Source* source;
    int in{},out{},transition{};
    Region wide,vertical;
    double gain{};
    bool verticalFit{};
    Json automation;
};
Source source(const Path& path) {
    Source result;
    result.root=path;
    result.manifest=readJson(path/"scene.json");
    const auto& manifest=result.manifest;
    if (manifest.at("version")!=1 || manifest.at("timebase")!=Json::array({1,60}) || manifest.at("start")!=0)
        throw Error("trailer requires a complete scene with timebase 1/60","/sources");
    auto dims=point(manifest.at("resolution"),"/sources/resolution");
    result.zoom=dims.x/width;
    if (result.zoom<1 || result.zoom>4 || dims.x!=width*result.zoom || dims.y!=height*result.zoom)
        throw Error("source resolution inconsistent with logical canvas","/sources/resolution");
    result.last=integer(manifest.at("end"),1,3600,"/sources/end");
    const auto& audio=manifest.at("audio");
    auto checkedWav=[&](const Path& file,const Json& meta){
        if (hash(readBytes(file))!=meta.at("sha256").get<std::string>()) throw Error("source audio hash mismatch","/sources/audio");
        return readWav(file);
    };
    result.audio=checkedWav(path/"audio.wav",audio);
    for (size_t i=0;i<busNames.size();++i) {
        result.stems[i]=checkedWav(path/(std::string(busNames[i])+".wav"),audio.at("stems").at(busNames[i]));
        if (result.stems[i].size()!=result.audio.size()) throw Error("source stem and master duration mismatch","/sources");
    }
    if (result.audio.size()!=size_t(result.last)*frameSamples || manifest.at("frames").size()!=size_t(result.last))
        throw Error("source video/audio duration mismatch","/sources");
    int tick=0;
    for (const auto& f:manifest.at("frames")) {
        if (f.at("tick")!=tick) throw Error("source frames must be consecutive","/sources/frames",{},tick);
        auto frame=dependencyPath(path,string(f.at("file"),"/sources/frames/file"));
        result.frames.emplace(tick++,std::pair(frame,string(f.at("sha256"),"/sources/frames/sha256")));
    }
    if (manifest.value("kind",std::string{})=="gameplay" && manifest.contains("trace_sha256")) {
        auto bytes=readBytes(path/"trace.jsonl");
        if (hash(bytes)!=manifest.at("trace_sha256").get<std::string>()) throw Error("gameplay trace hash mismatch","/sources");
        std::istringstream trace(std::string(reinterpret_cast<const char*>(bytes.data()),bytes.size()));
        std::string line;
        while (std::getline(trace,line)) {
            auto row=Json::parse(line);
            if (row.contains("action") && row.contains("state")) {
                auto event=row["state"].value("event",std::string{});
                if (!row.value("action",std::string{}).empty() &&
                    (event=="walk" || event=="turn" || event=="lit" || event=="memory" || event=="talk" || event=="checkpoint_restored"))
                    result.actions.push_back(row.value("start",row.at("tick").get<int>()));
            } else if (row.contains("gameplay")) {
                for (const auto& event:row["gameplay"].value("events",Json::array())) {
                    auto type=event.value("type",std::string{});
                    if (type=="jump" || type=="land" || type=="step" || type=="pickup" || type=="interact" || type=="goal")
                        result.actions.push_back(row["tick"].get<int>());
                }
            }
        }
    }
    return result;
}
Image verifiedFrame(const Source& source,int tick,std::string_view shot) {
    const auto& [file,expected]=source.frames.at(tick);
    auto bytes=readBytes(file);
    if (hash(bytes)!=expected) throw Error("source frame hash mismatch","/shots/source",std::string(shot),tick);
    auto frame=decodePng(bytes);
    if (frame.w!=width*source.zoom || frame.h!=height*source.zoom)
        throw Error("source frame size mismatch","/shots/source",std::string(shot),tick);
    return frame;
}
Image resize(const Image& image,int w,int h) {
    Image result(w,h);
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) result.at(x,y)=image.at(x*image.w/w,y*image.h/h);
    return result;
}
void title(Image& image,std::string_view text) {
    if (text.empty()) return;
    Canvas letters(0);
    int columns=std::min(width-5,image.w/2-12);
    int x=7,y=7,n=0;
    for (auto c:utf8(text)) {
        if (c=='\n' || (n+1)*4>columns-x) break;
        ++n;
    }
    auto phrase=characterPrefix(text,n);
    drawText(letters,{x,y},phrase,1);
    int w=n*8+14;
    for (int iy=0;iy<23;++iy) for (int ix=0;ix<w;++ix) image.put(12+ix,14+iy,{14,23,31,255});
    for (int iy=y-2;iy<=y+5;++iy) for (int ix=x;ix<x+n*4;++ix) {
        if (!letters.pixels[iy*width+ix]) continue;
        for (int dy=0;dy<2;++dy) for (int dx=0;dx<2;++dx) image.put(19+(ix-x)*2+dx,18+(iy-y+2)*2+dy,{255,235,197,255});
    }
}
Image fit(const Image& image,int w,int h) {
    double scale=std::min(double(w)/image.w,double(h)/image.h);
    auto drawn=resize(image,int(image.w*scale),int(image.h*scale));
    Image result(w,h);
    std::ranges::fill(result.pixels,Pixel{19,24,39,255});
    blit(result,drawn,(w-drawn.w)/2,(h-drawn.h)/2);
    return result;
}
void caption(Image& image,std::string_view text) {
    if (text.empty()) return;
    int scale=image.w<500?3:2;
    int margin=image.w<500?21:24;
    int columns=std::min(70,(image.w-2*margin-18)/(4*scale));
    std::vector<std::string> lines;
    for (auto remaining=text;!remaining.empty();) {
        auto cut=characterPrefix(remaining,columns);
        auto newline=cut.find('\n');
        if (newline!=std::string_view::npos) cut=cut.substr(0,newline);
        else if (cut.size()<remaining.size()) {
            auto word=cut.find_last_of(' ');
            if (word!=std::string_view::npos && word>0) cut=cut.substr(0,word);
        }
        lines.emplace_back(cut);
        remaining.remove_prefix(cut.size());
        while (!remaining.empty() && (remaining.front()==' ' || remaining.front()=='\n')) remaining.remove_prefix(1);
    }
    int panelHeight=int(lines.size())*9*scale+12;
    int panelY=image.h-margin-panelHeight;
    for (int y=panelY;y<panelY+panelHeight;++y)
        for (int x=margin;x<image.w-margin;++x) image.put(x,y,{17,22,36,255});
    int top=panelY+7;
    for (const auto& line:lines) {
        Canvas letters(0);
        drawText(letters,{2,3},line,1);
        int content=characterCount(line)*4;
        int left=(image.w-content*scale)/2;
        for (int y=1;y<9;++y) for (int x=2;x<2+content;++x) {
            if (!letters.pixels[y*width+x]) continue;
            for (int dy=0;dy<scale;++dy) for (int dx=0;dx<scale;++dx)
                image.put(left+(x-2)*scale+dx,top+(y-1)*scale+dy,{255,235,197,255});
        }
        top+=9*scale;
    }
}
void blend(Image& previous,Image& next,double weight) {
    for (size_t i=0;i<next.pixels.size();++i) {
        auto a=previous.pixels[i],b=next.pixels[i];
        next.pixels[i]={uint8_t(std::lerp(a.r,b.r,weight)),uint8_t(std::lerp(a.g,b.g,weight)),
                        uint8_t(std::lerp(a.b,b.b,weight)),255};
    }
}
bool encoder(int argc,char* const* argv,const Path& log,int timeout) {
    if (argc<1) return false;
    posix_spawn_file_actions_t actions;
    if (posix_spawn_file_actions_init(&actions)!=0) return false;
    int actionError=posix_spawn_file_actions_addopen(&actions,STDOUT_FILENO,log.c_str(),O_CREAT|O_TRUNC|O_WRONLY,0600);
    if (!actionError) actionError=posix_spawn_file_actions_adddup2(&actions,STDOUT_FILENO,STDERR_FILENO);
    pid_t pid=0;
    int error=actionError?actionError:posix_spawnp(&pid,argv[0],&actions,nullptr,argv,environ);
    posix_spawn_file_actions_destroy(&actions);
    if (error) return false;
    auto stop=std::chrono::steady_clock::now()+std::chrono::seconds(timeout);
    int status=0;
    for (;;) {
        auto waited=waitpid(pid,&status,WNOHANG);
        if (waited==pid) return WIFEXITED(status) && WEXITSTATUS(status)==0;
        if (waited<0 && errno!=EINTR) return false;
        if (std::chrono::steady_clock::now()>=stop) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    kill(pid,SIGKILL);
    while (waitpid(pid,&status,0)<0 && errno==EINTR) {}
    return false;
}
bool process(std::vector<std::string> args,const Path& log,int seconds) {
    std::vector<char*> argv;
    for (auto& a:args) argv.push_back(a.data());
    argv.push_back(nullptr);
    return encoder(args.size(),argv.data(),log,seconds);
}
Json video(const Path& format,const Path& audio,int frames,int w,int h) {
    Json result=Json::object();
    for (auto preset:{"master","mobile"}) {
        bool light=std::string_view(preset)=="mobile";
        auto target=format/(std::string(preset)+".mp4");
        bool encoded=process({"ffmpeg","-nostdin","-loglevel","error","-n","-framerate","60","-i",
            (format/"frame-%05d.png").string(),"-i",audio.string(),"-map","0:v:0","-map","1:a:0",
            "-c:v","libx264","-threads","2","-pix_fmt","yuv420p","-preset","fast","-crf",light?"28":"18",
            "-c:a","aac","-b:a",light?"80k":"160k","-movflags","+faststart",target.string()},
            format/(std::string(preset)+"-ffmpeg.log"),120);
        auto probe=format/(std::string(preset)+"-probe.json");
        bool measured=encoded && process({"ffprobe","-v","error","-show_streams","-of","json",target.string()},probe,30);
        if (measured) {
            auto data=readJson(probe);
            auto streams=data.at("streams");
            if (streams.size()!=2) throw Error("unexpected MP4 stream count");
            auto& v=streams[0];auto& a=streams[1];
            if (v.value("width",0)!=w || v.value("height",0)!=h || v.value("r_frame_rate",std::string{})!="60/1" ||
                std::stoi(v.value("nb_frames",std::string("0")))!=frames || a.value("sample_rate",std::string{})!="48000" ||
                std::abs(std::stod(a.at("duration").get<std::string>())-frames/60.)>.035)
                throw Error("encoded track dimensions, duration or count differ from EDL");
            result[preset]={{"status","verified"},{"bytes",std::filesystem::file_size(target)},{"file",target.filename().string()}};
        } else {
            if (std::filesystem::exists(target)) std::filesystem::remove(target);
            result[preset]={{"status","unavailable"},{"log",std::string(preset)+"-ffmpeg.log"}};
        }
    }
    return result;
}
}
Json renderTrailer(const Path& input,const Path& output,bool mp4) {
    auto edl=readJson(input);
    only(edl,{"version","title","story","shots","require_gameplay"},"");
    integer(required(edl,"version",""),1,1,"/version");
    auto titleText=string(required(edl,"title",""),"/title");
    auto story=string(required(edl,"story",""),"/story");
    const auto& shotData=required(edl,"shots","");
    list(shotData,1,24,"/shots");
    std::map<std::string,Source> sources;
    std::vector<Shot> shots;
    int duration=0;
    int liveShots=0;
    for (const auto& item:shotData) {
        only(item,{"id","source","in","out","wide","vertical","vertical_fit","transition","fade_ticks","handle_policy","caption","title","gain","audio","hook"},"/shots");
        auto id=string(required(item,"id","/shots"),"/shots/id");
        if (std::ranges::find(shots,id,&Shot::id)!=shots.end()) throw Error("duplicate shot id","/shots/id");
        auto ref=string(required(item,"source","/shots"),"/shots/source");
        if (!sources.contains(ref)) sources.emplace(ref,source(dependencyPath(input.parent_path(),ref)));
        auto& src=sources.at(ref);
        int in=integer(required(item,"in","/shots"),0,src.last-1,"/shots/in");
        int out=integer(required(item,"out","/shots"),in+1,src.last,"/shots/out");
        if (std::ranges::any_of(src.actions,[&](int t){return t>=in && t<out;}) &&
            std::any_of(src.frames.lower_bound(in),src.frames.lower_bound(out),[&](const auto& frame){
                return frame.second.second!=src.frames.at(in).second;
            })) ++liveShots;
        auto wide=region(required(item,"wide","/shots"),width,height,"/shots/wide");
        auto vertical=region(required(item,"vertical","/shots"),width,height,"/shots/vertical");
        bool verticalFit=item.value("vertical_fit",false);
        if (wide.w*9!=wide.h*16 || (!verticalFit && vertical.w*16!=vertical.h*9))
            throw Error("crops require directed 16:9 and 9:16 rectangles, or vertical_fit","/shots");
        auto transition=item.value("transition",std::string("cut"));
        if (transition!="cut" && transition!="dissolve" && transition!="crossfade") throw Error("unknown shot transition","/shots/transition");
        int fade=transition=="cut"?0:integer(item.value("fade_ticks",Json(6)),1,std::min(30,out-in),"/shots/fade_ticks");
        if (shots.empty() && fade) throw Error("first shot must start with a cut","/shots/transition");
        auto requested=transition;
        auto policy=item.value("handle_policy",std::string("reject"));
        if (policy!="reject" && policy!="cut") throw Error("handle policy must be reject or cut","/shots/handle_policy",id);
        if (transition=="crossfade" && shots.back().out+fade>shots.back().source->last) {
            if (policy=="reject") throw Error("outgoing shot has fewer source handle frames than the crossfade needs",
                                             "/shots/fade_ticks",id,shots.back().out);
            transition="cut";fade=0;
        }
        auto caption=item.value("caption",std::string{});
        if (characterCount(caption)>100 || caption.find("\n\n")!=std::string::npos || caption.find("-->")!=std::string::npos)
            throw Error("invalid caption length or subtitle control","/shots/caption");
        auto automation=item.value("audio",Json::array());
        list(automation,0,32,"/shots/audio");
        int prior=-1;
        for (const auto& key:automation) {
            only(key,{"tick","curve","gain"},"/shots/audio");
            int t=integer(required(key,"tick","/shots/audio"),0,out-in-1,"/shots/audio/tick");
            if (t<=prior) throw Error("audio automation must be sorted","/shots/audio/tick");
            prior=t;
            real(required(key,"gain","/shots/audio"),0,2,"/shots/audio/gain");
            auto curve=key.value("curve",std::string("linear"));
            if (curve!="linear" && curve!="ease" && curve!="step") throw Error("invalid audio curve","/shots/audio/curve");
        }
        shots.push_back({id,caption,item.value("title",std::string{}),string(required(item,"hook","/shots"),"/shots/hook"),transition,requested,
                         &src,in,out,fade,wide,vertical,real(item.value("gain",Json(1)),0,2,"/shots/gain"),verticalFit,std::move(automation)});
        duration+=out-in;
    }
    if (duration>900) throw Error("trailer exceeds 900 edit ticks","/shots");
    if (edl.value("require_gameplay",false) && liveShots==0)
        throw Error("trailer requires a shot with a verified gameplay action and changing frames","/require_gameplay");
    Json report{{"version",1},{"title",titleText},{"story",story},{"timebase",{1,60}},{"ticks",duration},
                {"samples",duration*frameSamples},{"shots",Json::array()},{"formats",Json::object()},
                {"edl_sha256",hash(readBytes(input))},{"output",output.string()}};
    report["verified_gameplay_shots"]=liveShots;
    bundle(output,[&](const Path& root) {
        auto wideDir=root/"wide",portraitDir=root/"vertical";
        std::filesystem::create_directory(wideDir);
        std::filesystem::create_directory(portraitDir);
        std::vector<int16_t> audio;
        audio.reserve(duration*frameSamples);
        std::array<std::vector<int16_t>,4> stems;
        for (auto& stem:stems) stem.reserve(duration*frameSamples);
        Image sheet(640,((shots.size()+3)/4)*90);
        Image prevWide(640,360),prevTall(360,640);
        std::string srt,vtt="WEBVTT\n\n";
        int start=0,index=0,cue=0;
        double peak=0;
        int clipped=0;
        for (const auto& shot:shots) {
            int length=shot.out-shot.in;
            if (!shot.caption.empty()) {
                srt+=std::to_string(++cue)+"\n"+timecode(start,true)+" --> "+timecode(start+length,true)+"\n"+shot.caption+"\n\n";
                vtt+=timecode(start,false)+" --> "+timecode(start+length,false)+"\n"+shot.caption+"\n\n";
            }
            auto table=root/("shot-"+std::to_string(index)+".png");
            const auto previousAudio=audio.empty()?0:audio.back();
            std::array<int16_t,4> previousStems{};
            for (size_t b=0;b<stems.size();++b) if (!stems[b].empty()) previousStems[b]=stems[b].back();
            for (int f=0;f<length;++f) {
                auto render=[&](const Shot& edit,const Image& full,int w,int h,bool vertical) {
                    Region r=vertical?edit.vertical:edit.wide;
                    int zoom=edit.source->zoom;
                    auto clip=crop(full,r.x*zoom,r.y*zoom,r.w*zoom,r.h*zoom);
                    auto cut=vertical && edit.verticalFit?fit(clip,w,h):resize(clip,w,h);
                    title(cut,edit.title);
                    return cut;
                };
                auto full=verifiedFrame(*shot.source,shot.in+f,shot.id);
                auto wide=render(shot,full,640,360,false),tall=render(shot,full,360,640,true);
                const Shot* outgoing=nullptr;
                if (f<shot.transition) {
                    double alpha=double(f+1)/shot.transition;
                    if (shot.mode=="crossfade") {
                        outgoing=&shots[index-1];
                        auto handle=verifiedFrame(*outgoing->source,outgoing->out+f,outgoing->id);
                        auto a=render(*outgoing,handle,640,360,false);
                        auto b=render(*outgoing,handle,360,640,true);
                        blend(a,wide,alpha);blend(b,tall,alpha);
                    } else {blend(prevWide,wide,alpha);blend(prevTall,tall,alpha);}
                }
                if (f==length-1) {prevWide=wide;prevTall=tall;}
                caption(wide,shot.caption);
                caption(tall,shot.caption);
                auto name=filename(start+f);
                rgbaPng(wideDir/name,wide);
                rgbaPng(portraitDir/name,tall);
                if (f==length/2) {
                    rgbaPng(table,wide);
                    blit(sheet,resize(wide,160,90),(index%4)*160,(index/4)*90);
                }
                double gain=interpolate(shot.automation,f,"gain",shot.gain).get<double>();
                double next=interpolate(shot.automation,f+1,"gain",shot.gain).get<double>();
                for (int i=0;i<frameSamples;++i) {
                    int sample=(shot.in+f)*frameSamples+i;
                    int prevSample=outgoing?(outgoing->out+f)*frameSamples+i:0;
                    double tailGain=outgoing?interpolate(outgoing->automation,outgoing->out-outgoing->in-1,"gain",outgoing->gain).get<double>():1;
                    auto edit=[&](int16_t input,int16_t previous){
                        double raw=input/32768.*std::lerp(gain,next,double(i)/frameSamples);
                        if (f<shot.transition) raw=std::lerp(previous/32768.*tailGain,raw,(f*frameSamples+i+1.)/(shot.transition*frameSamples));
                        return raw;
                    };
                    auto pcm=[](double n){return static_cast<int16_t>(std::clamp(std::lround(n*32768),-32768l,32767l));};
                    double raw=edit(shot.source->audio[sample],outgoing?outgoing->source->audio[prevSample]:previousAudio);
                    peak=std::max(peak,std::abs(raw));
                    clipped+=std::abs(raw)>1;
                    audio.push_back(pcm(raw));
                    for (size_t b=0;b<stems.size();++b) stems[b].push_back(pcm(edit(shot.source->stems[b][sample],outgoing?outgoing->source->stems[b][prevSample]:previousStems[b])));
                }
            }
            const auto& src=shot.source->manifest;
            report["shots"].push_back({{"id",shot.id},{"source",edl["shots"][index]["source"]},{"kind",src.at("kind")},
                {"source_manifest_sha256",hash(readBytes(shot.source->root/"scene.json"))},{"in",shot.in},{"out",shot.out},
                {"duration",length},{"start",start},{"transition",shot.mode},{"requested_transition",shot.requested},
                {"fade_ticks",shot.transition},
                {"handle_from",shot.mode=="crossfade"?Json(shots[index-1].out):Json(nullptr)},{"hook",shot.hook},{"caption",shot.caption},{"keyframe",table.filename().string()},
                {"checks",{{"source_frames","verified"},{"audio_alignment","verified"},{"composition_review","pending"}}}});
            ++index;start+=length;
        }
        rgbaPng(root/"storyboard.png",sheet);
        writeText(root/"captions.srt",srt);
        writeText(root/"captions.vtt",vtt);
        writeWav(root/"audio.wav",audio);
        report["mix"]={{"peak_before_clamp",peak},{"clipped_samples",clipped},{"stems",Json::object()}};
        for (size_t b=0;b<stems.size();++b) {
            auto name=std::string(busNames[b]);
            writeWav(root/(name+".wav"),stems[b]);
            report["mix"]["stems"][name]=name+".wav";
        }
        report["formats"]["wide"]={{"resolution",{640,360}},{"sequence","wide/frame-%05d.png"}};
        report["formats"]["vertical"]={{"resolution",{360,640}},{"sequence","vertical/frame-%05d.png"}};
        report["mp4_requested"]=mp4;
        if (mp4) {
            report["formats"]["wide"]["video"]=video(wideDir,root/"audio.wav",duration,640,360);
            report["formats"]["vertical"]["video"]=video(portraitDir,root/"audio.wav",duration,360,640);
        }
        writeText(root/"edl.json",edl.dump(2)+"\n");
        writeText(root/"trailer.json",report.dump(2)+"\n");
    });
    return report;
}
}
