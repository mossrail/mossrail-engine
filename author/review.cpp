#include "author/asset.hpp"
#include <algorithm>
#include <cmath>
#include <queue>
#include <set>

namespace pixel::author {
namespace {
struct Sheet {
    int columns{}, cellW{}, cellH{};
    Image image;
    Sheet(Point size,int frames,int padding)
        : columns(std::min(frames,8)),cellW(size.x+2*padding),cellH(size.y+2*padding),
          image(columns*cellW,((frames+columns-1)/columns)*cellH) {}
    Point position(int i,int padding) const { return {(i%columns)*cellW+padding,(i/columns)*cellH+padding}; }
    void add(int i,const Image& frame,int padding) {auto p=position(i,padding);blit(image,frame,p.x,p.y);}
};
Image silhouette(const Image& source) {
    Image copy(source.w,source.h);
    for (size_t i=0;i<source.pixels.size();++i) if (source.pixels[i].a) copy.pixels[i]={238,226,201,255};
    return copy;
}
Region bounds(const Image& image) {
    int x0=image.w,y0=image.h,x1=-1,y1=-1;
    for (int y=0;y<image.h;++y) for (int x=0;x<image.w;++x)
        if (image.at(x,y).a) {x0=std::min(x,x0);y0=std::min(y,y0);x1=std::max(x,x1);y1=std::max(y,y1);}
    return x1<0?Region{}:Region{x0,y0,x1-x0+1,y1-y0+1};
}
Json box(Region r) {return Json::array({r.x,r.y,r.w,r.h});}
Image frameGuide(Image image,const Json& frame,const Json& doc) {
    auto cross=[&](Point p,Pixel color){
        for (int d=-2;d<=2;++d) {image.put(p.x+d,p.y,color);image.put(p.x,p.y+d,color);}
    };
    auto p=point(frame["pivot"],"/frames/pivot");
    cross(p,{255,179,77,255});
    if (frame.contains("hitbox")) {
        auto& b=frame["hitbox"];
        int x=p.x+b[0].get<int>(),y=p.y+b[1].get<int>(),w=b[2].get<int>(),h=b[3].get<int>();
        for (int i=x;i<x+w;++i) {image.put(i,y,{230,92,105,255}); image.put(i,y+h-1,{230,92,105,255});}
        for (int j=y;j<y+h;++j) {image.put(x,j,{230,92,105,255}); image.put(x+w-1,j,{230,92,105,255});}
    }
    if (frame.contains("anchors"))
        for (const auto& [key,value]:frame["anchors"].items()) cross(point(value,"/anchors"),{79,226,162,255});
    if (doc.contains("safe_region")) {
        auto r=region(doc["safe_region"],image.w,image.h,"/safe_region");
        for (int x=r.x;x<r.x+r.w;x+=2) {image.put(x,r.y,{97,191,255,255});image.put(x,r.y+r.h-1,{97,191,255,255});}
        for (int y=r.y;y<r.y+r.h;y+=2) {image.put(r.x,y,{97,191,255,255});image.put(r.x+r.w-1,y,{97,191,255,255});}
    }
    return image;
}
Json clusters(const Image& changes) {
    auto remaining=changes.pixels;
    Json result=Json::array();
    for (int y=0;y<changes.h;++y) for (int x=0;x<changes.w;++x) {
        if (!remaining[size_t(y)*changes.w+x].a) continue;
        std::queue<Point> open;
        auto add=[&](int a,int b) {
            if (a<0 || b<0 || a>=changes.w || b>=changes.h || !remaining[size_t(b)*changes.w+a].a) return;
            remaining[size_t(b)*changes.w+a].a=0;
            open.push({a,b});
        };
        int minX=x,maxX=x,minY=y,maxY=y,count=0;
        add(x,y);
        while (!open.empty()) {
            auto p=open.front();open.pop();++count;
            minX=std::min(minX,p.x);maxX=std::max(maxX,p.x);
            minY=std::min(minY,p.y);maxY=std::max(maxY,p.y);
            add(p.x-1,p.y); add(p.x+1,p.y); add(p.x,p.y-1); add(p.x,p.y+1);
        }
        result.push_back({{"pixels",count},{"bounds",{minX,minY,maxX-minX+1,maxY-minY+1}}});
    }
    return result;
}
}

Json renderAsset(const Asset& asset,const Path& out,bool reducedMotion) {
    auto frames=asset.frames();
    if (reducedMotion) frames={asset.doc.value("reduced_motion",frames.front())};
    const auto key=hash(std::string("asset-render-v1.2:")+(reducedMotion?"reduced:":"full:")+asset.revision());
    if (std::filesystem::is_regular_file(out/"atlas.json")) {
        auto manifest=readJson(out/"atlas.json");
        bool complete=manifest.value("cache_key",std::string{})==key &&
            std::filesystem::is_regular_file(out/"atlas.png") && std::filesystem::is_regular_file(out/"onion.png") &&
            (asset.doc["version"]==2 || std::filesystem::is_regular_file(out/"reimport.json")) && std::filesystem::is_regular_file(out/"guides.png") && std::filesystem::is_regular_file(out/"silhouette.png");
        for (size_t i=0;complete && i<frames.size();++i)
            for (auto suffix:{"-1x.png","-4x.png"})
                complete&=std::filesystem::is_regular_file(out/("pose-"+std::to_string(i)+suffix));
        if (complete) {manifest["cache_hit"]=true;manifest["output"]=out.string();return manifest;}
    }
    Json manifest{{"version",1},{"revision",asset.revision()},{"asset",asset.doc["id"]},{"padding",1},
                  {"cache_key",key},{"reduced_motion",reducedMotion},{"frames",Json::array()},{"output",out.string()},{"cache_hit",false}};
    bundle(out,[&](const Path& root){
        Sheet atlas(asset.size,frames.size(),1),ghost(asset.size,frames.size(),1),guide(asset.size,frames.size(),1),
              silhouettes(asset.size,frames.size(),1);
        Image previous(asset.size.x,asset.size.y);
        for (int i=0;i<int(frames.size());++i) {
            auto image=asset.composite(frames[i]);
            auto file="pose-"+std::to_string(i);
            rgbaPng(root/(file+"-1x.png"),image);
            rgbaPng(root/(file+"-4x.png"),image,4);
            atlas.add(i,image,1);
            silhouettes.add(i,silhouette(image),1);
            guide.add(i,frameGuide(image,asset.frame(frames[i]),asset.doc),1);
            Image onion(image.w,image.h);
            for (size_t pos=0;pos<onion.pixels.size();++pos) {
                if (previous.pixels[pos].a) onion.pixels[pos]={247,92,136,88};
                if (image.pixels[pos].a) onion.pixels[pos]=image.pixels[pos];
            }
            ghost.add(i,onion,1);
            previous=std::move(image);
            auto at=atlas.position(i,1);
            Json frame=asset.frame(frames[i]);
            frame.erase("cels");
            frame.erase("source_rect");
            frame["rect"]={at.x,at.y,asset.size.x,asset.size.y};
            frame["png_1x"]=file+"-1x.png";
            frame["png_4x"]=file+"-4x.png";
            manifest["frames"].push_back(frame);
        }
        rgbaPng(root/"atlas.png",atlas.image);
        rgbaPng(root/"onion.png",ghost.image);
        rgbaPng(root/"guides.png",guide.image);
        rgbaPng(root/"silhouette.png",silhouettes.image);
        writeText(root/"atlas.json",manifest.dump(2)+"\n");
        auto reimport=manifest["frames"];
        for (auto& f:reimport) {f.erase("png_1x");f.erase("png_4x");}
        if (asset.doc["version"]==1) writeText(root/"reimport.json",Json{{"version",1},{"id",asset.doc["id"]},{"kind",asset.doc.value("kind",std::string("sprite"))},
                    {"palette",asset.doc["palette"]},{"frames",reimport},
                    {"provenance",{{"derived_from",asset.revision()}}}}.dump(2)+"\n");
    });
    return manifest;
}
Json diffAsset(const Asset& before,const Asset& after,const Path& out) {
    auto oldNames=before.frames(),newNames=after.frames();
    std::set<std::string> names(oldNames.begin(),oldNames.end());
    names.insert(newNames.begin(),newNames.end());
    Point size{std::max(before.size.x,after.size.x),std::max(before.size.y,after.size.y)};
    Sheet atlas(size,names.size(),1);
    Json report{{"version",1},{"before",before.revision()},{"after",after.revision()},{"frames",Json::array()}};
    int i=0;
    for (const auto& id:names) {
        auto exists=[&](const auto& frames){return std::ranges::find(frames,id)!=frames.end();};
        Image old(size.x,size.y), now(size.x,size.y), diff(size.x,size.y), overlay(size.x,size.y);
        if (exists(oldNames)) blit(old,before.composite(id),0,0);
        if (exists(newNames)) blit(now,after.composite(id),0,0);
        int count=0;
        for (size_t n=0;n<old.pixels.size();++n) {
            auto a=old.pixels[n],b=now.pixels[n];
            if (a==b) { if (a.a) overlay.pixels[n]={a.r,a.g,a.b,80}; continue; }
            ++count;
            auto signal=!a.a?Pixel{67,238,163,255}:!b.a?Pixel{242,74,119,255}:Pixel{255,190,54,255};
            diff.pixels[n]=signal;
            overlay.pixels[n]=signal;
        }
        Json layers=Json::array();
        if (exists(oldNames) && exists(newNames) && before.size.x==after.size.x && before.size.y==after.size.y)
            for (const auto& layer:before.doc["layers"]) {
                auto name=layer["id"].get<std::string>();
                bool present=std::ranges::any_of(after.doc["layers"],[&](const auto& l){return l["id"]==name;});
                if (!present) {layers.push_back(name);continue;}
                if (layer.value("representation",std::string("indexed"))=="rgba" ||
                    after.layer(name).value("representation",std::string("indexed"))=="rgba") {
                    auto authored=[&](const Asset& a) {
                        auto key=a.frame(id)["cels"].value(name,std::string{});
                        bool rich=a.layer(name).value("representation",std::string("indexed"))=="rgba";
                        return key.empty()?Json():a.doc.at(rich?"rgba_cels":"cels").at(key);
                    };
                    if (authored(before)!=authored(after) || layer!=after.layer(name)) layers.push_back(name);
                } else if (before.cel(id,name)!=after.cel(id,name) || layer!=after.layer(name)) layers.push_back(name);
            }
        atlas.add(i,overlay,1);
        report["frames"].push_back({{"id",id},{"changed_pixels",count},{"layers_changed",layers},{"clusters",clusters(diff)},
                                     {"rect",{atlas.position(i,1).x,atlas.position(i,1).y,size.x,size.y}}});
        ++i;
    }
    report["output"]=out.empty()?Json(nullptr):Json(out.string());
    if (!out.empty()) bundle(out,[&](const Path& root){
        rgbaPng(root/"overlay.png",atlas.image);
        writeText(root/"diff.json",report.dump(2)+"\n");
    });
    return report;
}
Json reviewAsset(const Asset& asset,const Path& out) {
    auto frames=asset.frames();
    Json report{{"version",1},{"asset",asset.doc["id"]},{"revision",asset.revision()},{"frames",Json::array()},
                {"review_views",{"composition","pixel_art","animation","small_screen"}},{"output",out.string()}};
    bundle(out,[&](const Path& root){
        renderAsset(asset,root/"art");
        Region previous{};
        for (const auto& frame:frames) {
            auto image=asset.composite(frame);
            auto b=bounds(image);
            int isolated=0,edges=0,dimEdges=0,unsafe=0;
            auto safe=asset.doc.contains("safe_region")?region(asset.doc["safe_region"],image.w,image.h,"/safe_region"):Region{0,0,image.w,image.h};
            const Pixel bg{32,36,49,255};
            auto luminance=[](Pixel p){return .2126*p.r+.7152*p.g+.0722*p.b;};
            for (int y=0;y<image.h;++y) for (int x=0;x<image.w;++x) {
                auto color=image.at(x,y);
                if (!color.a) continue;
                unsafe+=x<safe.x || y<safe.y || x>=safe.x+safe.w || y>=safe.y+safe.h;
                int neighbors=0;
                for (Point d:std::array<Point,4>{{{1,0},{-1,0},{0,1},{0,-1}}}) {
                    int sx=x+d.x,sy=y+d.y;
                    if (sx>=0 && sy>=0 && sx<image.w && sy<image.h && image.at(sx,sy).a) ++neighbors;
                }
                isolated+=neighbors==0;
                if (neighbors<4) {++edges;dimEdges+=std::abs(luminance(color)-luminance(bg))<20;}
            }
            Json warnings=Json::array();
            if (isolated) warnings.push_back({{"severity","info"},{"code","isolated_pixels"},{"count",isolated}});
            if (dimEdges) warnings.push_back({{"severity","info"},{"code","low_contrast_on_dark"},{"count",dimEdges}});
            if (unsafe) warnings.push_back({{"severity","warning"},{"code","outside_safe_region"},{"count",unsafe}});
            if (previous.w && (std::abs(b.w-previous.w)>2 || std::abs(b.h-previous.h)>2))
                warnings.push_back({{"severity","info"},{"code","silhouette_extent_changed"}});
            previous=b;
            report["frames"].push_back({{"id",frame},{"bounds",box(b)},{"boundary_pixels",edges},{"warnings",warnings}});
        }
        if (asset.doc.value("kind",std::string("sprite"))=="icon") {
            for (int extent:{24,32,40}) {
                Sheet samples({extent,extent},frames.size(),1);
                for (size_t i=0;i<frames.size();++i) {
                    auto image=asset.composite(frames[i]);
                    Image view(extent,extent);
                    double fit=std::min({1.,double(extent)/image.w,double(extent)/image.h});
                    int w=std::max(1,int(image.w*fit)),h=std::max(1,int(image.h*fit));
                    for (int y=0;y<h;++y) for (int x=0;x<w;++x) view.at(x+(extent-w)/2,y+(extent-h)/2)=image.at(x*image.w/w,y*image.h/h);
                    samples.add(i,view,1);
                }
                rgbaPng(root/("icons-"+std::to_string(extent)+".png"),samples.image);
            }
        }
        writeText(root/"review.json",report.dump(2)+"\n");
    });
    return report;
}
}
