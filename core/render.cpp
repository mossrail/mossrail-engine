#include "core/scene.hpp"
#include "core/profile.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <bit>
#include <cmath>

namespace pixel {
namespace {
int wavePixels(int tick, int phase, int amplitude) {
    return std::lround(std::sin((tick + phase) * .105) * amplitude);
}
Point screen(Point world, Point camera) { return {world.x - camera.x, world.y - camera.y}; }
int repeatAnchor(int origin, int span, int pivot, bool repeat) {
    if (!repeat) return origin;
    int first = ((origin - pivot) % span + span) % span;
    return first + pivot - span;
}
}

Canvas Scene::render(int frame,bool exportFrame,bool neutralLighting,std::span<uint8_t> owners) {
    // Callers may request the owner plane, always at native resolution.
    if(owners.size()==static_cast<std::size_t>(width*height))std::ranges::fill(owners,0);
    else owners={};
    Canvas canvas(p.background);
    Point pos = pivot();
    auto lightAt = [&](Point where) {
        if (neutralLighting || p.preset == Preset::sunset) return 0;
        if (p.preset == Preset::cyberpunkRain) return ((where.x / 44) % 4 == 1) ? 1 : -1;
        int distance = std::abs(pos.x - where.x) + std::abs(pos.y - where.y);
        return distance < 34 + (frame / 4 % 3) * 2 ? 1 : distance < 84 ? 0 : -2;
    };
    if (exportFrame) {
        profile::Span timing("raster_background");
        if (p.preset == Preset::sunset) {
            constexpr int steps = 8;
            for (int i = 0; i < steps; ++i)
                canvas.rect(0, i * height / steps, width, (i + 1) * height / steps - i * height / steps,
                            p.palette.tint(p.background, p.fog, .85 * i / steps));
        }
        for (size_t l = 0; l < p.layers.size(); ++l) {
            const auto& layer = p.layers[l];
            const auto& sprite = p.sprites.at(layer.sprite);
            const auto& pose = poseAt(sprite, frame);
            int w = pose.pixels.front().size(), h = pose.pixels.size();
            Point anchor{layer.at.x - int(std::lround(camera.x * layer.scroll.x)),
                         layer.at.y - int(std::lround(camera.y * layer.scroll.y))};
            int firstX = repeatAnchor(anchor.x, w, sprite.pivot.x, layer.repeatX);
            int firstY = repeatAnchor(anchor.y, h, sprite.pivot.y, layer.repeatY);
            int columns = layer.repeatX ? width / w + 3 : 1;
            int rows = layer.repeatY ? height / h + 3 : 1;
            Look look = layerLooks[l][(p.preset == Preset::dungeonTorch ? -1 : 0) + 2];
            if (layer.effect == Effect::sway) look.sway = wavePixels(frame, layer.at.x, layer.amplitude);
            if (layer.effect == Effect::squash) look.deformation = wavePixels(frame, layer.at.x, layer.amplitude);
            for (int y = 0; y < rows; ++y)
                for (int x = 0; x < columns; ++x)
                    drawSprite(canvas, sprite, pose, {firstX + x * w, firstY + y * h}, look);
        }
        const auto& visuals=p.visualMap.empty()?p.map:p.visualMap;
        for (int y = cameraPixel.y / tile; y < int(p.map.size()) && y * tile < cameraPixel.y + height; ++y) {
            for (int x = cameraPixel.x / tile; x < int(p.map[y].size()) && x * tile < cameraPixel.x + width; ++x) {
                int material = visuals[y][x];
                Point world{x * tile,y * tile}, at = screen(world, cameraPixel);
                int light = lightAt(world);
                if (p.genre == Genre::rogue) {
                    int seen = visibility[y][x];
                    if (seen == 0) { canvas.rect(at.x,at.y,tile,tile,p.background); continue; }
                    if (seen == 1) light = -2;
                    if (!material) {
                        int floor = p.palette.shade(p.background, seen == 2 ? (light > 0 ? 2 : 1) : 0);
                        canvas.rect(at.x,at.y,tile,tile,floor);
                        if ((x * 17 + y * 13) % 5 == 0) canvas.put(at.x + 4,at.y + 7,p.background);
                    }
                }
                if (material) {
                    const auto& style=p.materials[material];
                    std::string_view frame;
                    if (auto it=p.tileOverrides.find({x,y});it!=p.tileOverrides.end()) frame=it->second;
                    else for (const auto& transition:style.transitions) {
                        int sx=x+transition.offset.x,sy=y+transition.offset.y;
                        if (sx>=0 && sy>=0 && sy<int(visuals.size()) && sx<int(visuals[sy].size()) &&
                            visuals[sy][sx]==transition.target) {frame=transition.frame;break;}
                    }
                    drawTile(canvas,p.palette,style,masks[y][x],at,world,light,p.seed,frame);
                }
            }
        }
        if (p.destination.x >= 0 && (p.genre != Genre::rogue || visibility[p.destination.y / tile][p.destination.x / tile] == 2)) {
            Point flag = screen(p.destination,cameraPixel);
            canvas.rect(flag.x-3,flag.y-13,1,14,p.ink);
            canvas.rect(flag.x-2,flag.y-13,7,4,goal ? p.ink : p.fog);
            canvas.rect(flag.x-2,flag.y-9,4,1,goal ? p.ink : p.fog);
        }
        for (const auto& item : pickups) {
            if (item.collected || (p.genre == Genre::rogue && visibility[item.at.y / tile][item.at.x / tile] != 2)) continue;
            Point at = screen(item.at, cameraPixel);
            int dy = wavePixels(frame, item.at.x, 2);
            canvas.rect(at.x-1,at.y+dy-4,3,7,item.item->color);
            canvas.rect(at.x-2,at.y+dy-3,5,5,item.item->color);
            canvas.put(at.x-1,at.y+dy-2,p.ink);
        }
        for (size_t i = 0; i < p.platforms.size(); ++i) {
            const auto& box = inspectPlatform(i).bounds;
            Point at = screen({int(std::lround(box.x)),int(std::lround(box.y))},cameraPixel);
            int color = p.platforms[i].color;
            canvas.rect(at.x,at.y,int(box.w),int(box.h),p.palette.shade(color,-1));
            canvas.rect(at.x,at.y,int(box.w),1,p.palette.shade(color,2));
            for (int x = 3; x < int(box.w) - 2; x += 6) canvas.put(at.x + x,at.y + int(box.h) / 2,color);
        }
    }
    profile::Span actors("raster_actors_and_overlays");
    struct Entry { const Actor* actor; Point at; double bottom; size_t index; };
    std::vector<Entry> order;
    order.reserve(p.actors.size() + 1);
    for (size_t i = 0; i < p.actors.size(); ++i) {
        const auto& npc = p.actors[i];
        const auto& live=inspectNpc(i);
        if (p.genre != Genre::rogue || visibility[live.pivot.y / tile][live.pivot.x / tile] == 2)
            order.push_back({&npc,live.pivot,live.bounds.y + live.bounds.h,i + 1});
    }
    order.push_back({&p.player,pos,playerBody().bounds.y + playerBody().bounds.h,0});
    if (p.genre != Genre::platformer) std::ranges::stable_sort(order, {}, &Entry::bottom);
    std::ranges::fill(coverage, Coverage{});
    auto id = [&](size_t i) -> const std::string& { return i == 0 ? p.player.id : p.actors[i - 1].id; };
    for (const auto& entry : order) {
        const auto& sprite = p.sprites.at(entry.actor->sprite);
        const auto& pose = poseAt(sprite, frame);
        Look look = makeLook(p.palette, lightAt(entry.at));
        int amplitude = entry.actor->amplitude;
        if (entry.actor->effect == Effect::sway) look.sway = wavePixels(frame,entry.at.x,amplitude);
        if (entry.actor->effect == Effect::squash) {
            if (entry.index == 0 && p.genre == Genre::platformer) {
                if (controller().squash) look.deformation = -int(std::ceil(amplitude * controller().squash / 9.));
                else if (!playerBody().grounded && std::abs(playerBody().velocity.y) > 2) look.deformation = amplitude;
            } else look.deformation = wavePixels(frame,entry.at.x,amplitude);
        }
        look.flip = entry.index == 0 && controller().facing < 0;
        SpriteAudit audit{coverage,entry.index};
        audit.owners=owners;
        drawSprite(canvas,sprite,pose,screen(entry.at,cameraPixel),look,&audit);
        if (audit.clipped)
            warnings.push_back({{"type","offscreen_pixels"},{"entity",id(entry.index)},{"pixels",audit.clipped}});
        for (size_t i = 0; i <= p.actors.size(); ++i)
            if (audit.overlap[i])
                warnings.push_back({{"type","sprite_overlap"},{"front",id(entry.index)},{"back",id(i)},{"pixels",audit.overlap[i]}});
    }
    if (exportFrame) {
        for (const auto& part : particles) {
            Point at = screen({int(std::lround(part.at.x)),int(std::lround(part.at.y))},cameraPixel);
            canvas.put(at.x,at.y,p.palette.shade(part.color,part.life < 7 ? -1 : 0));
        }
        if (p.preset == Preset::cyberpunkRain) {
            for (int i = 0; i < 43; ++i) {
                int x = (i * 71 + frame * 2) % width, y = (i * 41 + frame * 5) % height;
                canvas.put(x,y,p.palette.shade(p.fog,1));
                canvas.put(x-1,y-1,p.fog);
            }
        }
        if(p.sceneEffects.active())
            renderSceneEffects2D(p.sceneEffects,canvas,p.palette,cameraPixel,frame,neutralLighting);
        if (speaker) {
            canvas.rect(4,height-43,width-8,39,p.ink);
            canvas.rect(5,height-42,width-10,37,p.background);
            drawText(canvas,{10,height-37},characterPrefix(speaker->dialogue,dialogueAge/2),p.ink);
        }
        if (goal) drawText(canvas,{7,7},"GOAL",p.ink);
    }
    return canvas;
}
Json Scene::visualReport(int frame,std::span<const std::uint8_t> owners) const {
    // Only actor sprites participate. No owner IDs are emitted in the JSON.
    if(owners.size()!=static_cast<std::size_t>(width*height))return {};
    struct Hit { int drawn{},visible{},minX=width,minY=height,maxX=-1,maxY=-1; };
    std::array<Hit,65> hits{};
    for(std::size_t offset=0;offset<owners.size();++offset){
        for(std::size_t word=0;word<coverage[offset].size();++word){
            auto bits=coverage[offset][word];
            while(bits){
                const auto index=word*64+std::countr_zero(bits);
                if(index<hits.size())++hits[index].drawn;
                bits&=bits-1;
            }
        }
        if(owners[offset]==0||owners[offset]>hits.size())continue;
        auto& hit=hits[owners[offset]-1];
        const int x=int(offset%width),y=int(offset/width);
        ++hit.visible;
        hit.minX=std::min(hit.minX,x);hit.maxX=std::max(hit.maxX,x);
        hit.minY=std::min(hit.minY,y);hit.maxY=std::max(hit.maxY,y);
    }
    std::array<int,65> clipped{};
    for(const auto& warning:warnings){
        if(warning.at("type")!="offscreen_pixels")continue;
        const auto& id=warning.at("entity");
        if(id==p.player.id)clipped[0]=warning.at("pixels");
        else for(std::size_t i=0;i<p.actors.size();++i)
            if(id==p.actors[i].id){clipped[i+1]=warning.at("pixels");break;}
    }
    auto report=Json::array();
    for(std::size_t i=0;i<=p.actors.size();++i){
        const auto wp=i==0?pivot():inspectNpc(i-1).pivot;
        const auto& id=i==0?p.player.id:p.actors[i-1].id;
        const auto& h=hits[i];
        const bool filtered=i>0&&p.genre==Genre::rogue&&visibility[wp.y/tile][wp.x/tile]!=2;
        report.push_back({{"id",id},{"world_pivot",{wp.x,wp.y}},
            {"screen_pivot",{wp.x-cameraPixel.x,wp.y-cameraPixel.y}},
            {"drawn_pixels_in_canvas",h.drawn},{"topmost_sprite_pixels",h.visible},
            {"covered_by_other_sprites",h.drawn-h.visible},{"clipped_pixels",clipped[i]},
            {"filtered_by_fog_of_war",filtered},
            {"topmost_rect",h.visible?Json::array({h.minX,h.minY,h.maxX+1,h.maxY+1}):Json(nullptr)}});
    }
    return {{"version",1},{"frame",frame},{"resolution",{width,height}},
        {"camera_offset",{cameraPixel.x,cameraPixel.y}},{"entities",std::move(report)}};
}

}
