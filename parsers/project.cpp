#include "core/project.hpp"
#include "core/scene_graph.hpp"
#include "author/asset.hpp"
#include "graphics/utf8.hpp"
#include "parsers/data.hpp"
#include "parsers/project_manifest.hpp"
#include "physics/physics.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <set>
#include <sstream>
#include <stdexcept>

namespace pixel {
namespace {
using Path = std::filesystem::path;
using project_manifest::SourceRoot;
using Fields = std::initializer_list<std::string_view>;
[[noreturn]] void fail(const std::string& message) { throw std::runtime_error(message); }
void fields(const Json& value, Fields allowed) {
    if (!value.is_object()) fail("expected a JSON object");
    for (const auto& item : value.items())
        if (std::ranges::find(allowed, item.key()) == allowed.end()) fail("unknown field: " + item.key());
}
void array(const Json& value, size_t low, size_t high, std::string_view label) {
    if (!value.is_array() || value.size() < low || value.size() > high)
        fail(std::string(label) + ": expected array of " + std::to_string(low) + ".." + std::to_string(high) + " entries");
}
template<typename T> T number(const Json& value, T low, T high, std::string_view label) {
    if ((std::is_integral_v<T> && !value.is_number_integer()) || !value.is_number())
        fail(std::string(label) + ": expected a number");
    double result = value.get<double>();
    if (!std::isfinite(result) || result < low || result > high)
        fail(std::string(label) + ": number outside " + std::to_string(low) + ".." + std::to_string(high));
    return static_cast<T>(result);
}
template<typename T> T param(const Json& object, std::string_view name, T fallback, T low, T high) {
    auto it = object.find(name);
    return it == object.end() ? fallback : number(*it, low, high, name);
}
Point point(const Json& value, int low = -8192, int high = 8192) {
    array(value, 2, 2, "coordinate");
    return {number(value[0], low, high, "x"), number(value[1], low, high, "y")};
}
Box box(const Json& value) {
    array(value, 4, 4, "AABB");
    return {double(number(value[0], -8192, 8192, "box.x")), double(number(value[1], -8192, 8192, "box.y")),
            double(number(value[2], 1, 2048, "box.w")), double(number(value[3], 1, 2048, "box.h"))};
}
Path asset(const SourceRoot& root, const Json& value) {
    const auto raw=value.get<std::string>();
    if(root.manifestMode)return project_manifest::strictFile(root.path,raw);
    auto path = Path(raw);
    if (path.empty() || path.is_absolute()) fail("expected relative asset path");
    Path normalized;
    for (const auto& part : path) {
        if (part == "..") fail("asset path may not contain '..'");
        if (!part.empty() && part != ".") normalized /= part;
    }
    // The caller selected the legacy project root. Imported dependency names
    // still must resolve to ordinary, unaliased files beneath it.
    return project_manifest::strictFile(root.path, normalized.generic_string());
}
Vec geometryPoint(const Json& raw) {
    array(raw,2,2,"editor_geometry point");
    return {number(raw[0],-1000000.,1000000.,"editor_geometry x"),
            number(raw[1],-1000000.,1000000.,"editor_geometry y")};
}
bool geometryId(std::string_view id) {
    const auto lower=[](char ch){return ch>='a'&&ch<='z';};
    return !id.empty()&&id.size()<=32&&lower(id.front())&&std::ranges::all_of(id,[&](char ch){
        return lower(ch)||(ch>='0'&&ch<='9')||ch=='-';
    });
}
bool esWhitespace(char32_t ch) {
    return (ch>=0x9&&ch<=0xD)||ch==0x20||ch==0xA0||ch==0x1680||
        (ch>=0x2000&&ch<=0x200A)||ch==0x2028||ch==0x2029||ch==0x202F||
        ch==0x205F||ch==0x3000||ch==0xFEFF;
}
bool geometryLabel(std::string_view label) {
    if(label.empty()||label.size()>288)return false;
    const auto text=utf8(label);
    if(esWhitespace(text.front())||esWhitespace(text.back()))return false;
    int units=0;
    for(const auto ch:text){
        if(ch<0x20||ch==0x7F)return false;
        units+=ch>0xFFFF?2:1;
    }
    return units<=72;
}
std::vector<AreaVolume2D> areaVolumes(const Json& raw) {
    if(!raw.contains("editor_geometry"))return {};
    const auto& geom=raw.at("editor_geometry");
    fields(geom,{"version","splines","volumes"});
    if(geom.size()!=3||!geom.contains("version")||!geom.contains("splines")||!geom.contains("volumes")||
       !geom.at("version").is_number()||geom.at("version")!=1)
        fail("editor_geometry: expected version 1 with splines and volumes");
    const auto& splines=geom.at("splines");
    const auto& volumes=geom.at("volumes");
    array(splines,0,32,"editor_geometry splines");
    array(volumes,0,32,"editor_geometry volumes");
    std::set<std::string> ids;
    std::vector<AreaVolume2D> result;
    auto named=[&](const Json& value) {
        if(!value.contains("id")||!value["id"].is_string()||!geometryId(value["id"].get_ref<const std::string&>())||
           !value.contains("label")||!value["label"].is_string()||!geometryLabel(value["label"].get_ref<const std::string&>()))
            fail("editor_geometry: invalid feature ID or label");
        auto id=value["id"].get<std::string>();
        if(!ids.insert(id).second)fail("editor_geometry: duplicate feature ID");
        return id;
    };
    // Splines are validated against the same editor format, but do not move
    // bodies in this runtime. IDs are unique across both feature kinds.
    for(const auto& value:splines){
        fields(value,{"id","label","closed","points"});
        (void)named(value);
        if(!value.contains("closed")||!value["closed"].is_boolean()||!value.contains("points"))
            fail("editor_geometry spline: missing closed flag or anchors");
        const auto closed=value["closed"].get<bool>();
        const auto& points=value["points"];
        array(points,closed?3:2,32,"editor_geometry spline anchors");
        Vec first{},prev{};
        for(std::size_t i=0;i<points.size();++i){
            const auto point=geometryPoint(points[i]);
            if(i==0)first=point;
            else if(point.x==prev.x&&point.y==prev.y)fail("editor_geometry spline: repeated consecutive anchors");
            prev=point;
        }
        if(closed&&prev.x==first.x&&prev.y==first.y)fail("editor_geometry spline: do not repeat the first closed anchor");
    }
    for(const auto& value:volumes){
        fields(value,{"id","label","min","max"});
        auto id=named(value);
        if(!value.contains("min")||!value.contains("max"))fail("editor_geometry volume: missing min or max");
        const auto min=geometryPoint(value["min"]),max=geometryPoint(value["max"]);
        if(min.x>=max.x||min.y>=max.y)fail("editor_geometry volume: width and height must be positive");
        result.push_back({std::move(id),value["label"].get<std::string>(),{min.x,min.y,max.x-min.x,max.y-min.y}});
    }
    return result;
}
std::vector<std::string> lines(const Path& path) {
    std::istringstream data(readText(path));
    std::vector<std::string> result;
    std::string line;
    while (std::getline(data, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        result.push_back(line);
    }
    return result;
}
int tintIndex(const Json& value, int colors) {
    return number(value, 0, colors - 1, "palette index");
}
std::vector<std::string> matrix(const SourceRoot& root, const Json& node) {
    return node.is_string() ? lines(asset(root, node)) : node.get<std::vector<std::string>>();
}
Sprite sprite(const SourceRoot& root, const Json& json, int colors) {
    fields(json, {"pivot_point", "hitbox", "frames"});
    Sprite result{point(json.at("pivot_point"), 0, 127), box(json.at("hitbox")), {}};
    if (result.hitbox.w > 128 || result.hitbox.h > 128 ||
        std::abs(result.hitbox.x) > 128 || std::abs(result.hitbox.y) > 128)
        fail("sprite hitbox exceeds 128 pixels");
    const auto& frames = json.at("frames");
    array(frames, 1, 256, "frames");
    for (const auto& frame : frames) {
        fields(frame, {"pixels", "ascii", "frame_duration"});
        if (frame.contains("pixels") == frame.contains("ascii")) fail("frame needs exactly one of pixels or ascii");
        bool ascii = frame.contains("ascii");
        const auto& source = frame.at(ascii ? "ascii" : "pixels");
        if ((ascii && !source.is_string()) || (!ascii && !source.is_array()))
            fail("ascii requires a file path and pixels requires an array of rows");
        auto pixels = matrix(root, source);
        if (pixels.empty() || pixels.size() > 128 || pixels.front().empty() || pixels.front().size() > 128)
            fail("sprite matrix dimensions must be 1..128");
        for (size_t y = 0; y < pixels.size(); ++y) {
            const auto& row = pixels[y];
            if (row.size() != pixels.front().size()) fail("ragged sprite matrix at row " + std::to_string(y + 1));
            for (size_t x = 0; x < row.size(); ++x) {
                char c = row[x];
                if (c != '.' && (colorIndex(c) < 0 || colorIndex(c) >= colors))
                    fail("invalid pixel index at row " + std::to_string(y + 1) + " column " + std::to_string(x + 1));
            }
        }
        if (result.pivot.x >= int(pixels.front().size()) || result.pivot.y >= int(pixels.size()))
            fail("pivot_point outside frame");
        result.frames.push_back({std::move(pixels), number(frame.at("frame_duration"), 1, 3600, "frame_duration")});
    }
    return result;
}
Effect effect(const Json& value) {
    auto name = value.value("effect", std::string("none"));
    if (name == "none") return Effect::none;
    if (name == "sway") return Effect::sway;
    if (name == "squash") return Effect::squash;
    fail("unknown effect: " + name);
}
Actor actor(const Project& p, const Json& value, std::string fallbackId) {
    fields(value, {"id", "sprite", "at", "dialogue", "effect", "amplitude"});
    Actor result;
    result.id = value.value("id", fallbackId);
    result.sprite = value.at("sprite").get<std::string>();
    if (!p.sprites.contains(result.sprite)) fail("unknown sprite: " + result.sprite);
    result.at = value.contains("at") ? point(value.at("at"), 0) : Point{-1,-1};
    result.dialogue = value.value("dialogue", std::string{});
    if (result.id.empty() || result.id.size() > 64 || characterCount(result.dialogue) > 200) fail("invalid actor id or dialogue length");
    for (char32_t c : utf8(result.dialogue))
        if (c < 32 && c != '\n') fail("dialogue contains a control character");
    result.effect = effect(value);
    result.amplitude = param(value, "amplitude", 2, 0, 8);
    return result;
}
Rules rules(const Json& json, Genre genre) {
    fields(json, {"speed","gravity","jump_speed","terminal_velocity","coyote_frames","buffer_frames","look_ahead","fov"});
    return {param(json,"speed", genre == Genre::platformer ? 2.25 : 1.55, .1, 12.),
            param(json,"gravity", .39, .01, 4.), param(json,"jump_speed", 6.5, 1., 20.),
            param(json,"terminal_velocity", 8., 1., 24.), param(json,"coyote_frames", 6, 0, 30),
            param(json,"buffer_frames", 6, 0, 30), param(json,"look_ahead", 44, 0, width / 2),
            param(json,"fov", 8, 1, 18)};
}
Sfx sound(const Json& json) {
    fields(json, {"wave","freq_start","freq_end","attack","decay","sustain","hold","release","gain","duty"});
    Sfx s;
    s.shape = wave(json.value("wave", std::string("square")));
    s.from = param(json,"freq_start",s.from,10.,12000.);
    s.to = param(json,"freq_end",s.from,10.,12000.);
    s.attack = param(json,"attack",s.attack,0.,4.);
    s.decay = param(json,"decay",s.decay,0.,4.);
    s.sustain = param(json,"sustain",s.sustain,0.,1.);
    s.hold = param(json,"hold",s.hold,0.,4.);
    s.release = param(json,"release",s.release,0.,4.);
    s.gain = param(json,"gain",s.gain,0.,1.);
    s.duty = param(json,"duty",s.duty,.05,.95);
    if (std::lround((s.attack + s.decay + s.hold + s.release) * sampleRate) == 0) fail("SFX envelope is empty");
    return s;
}
Rgb rgb(const std::string& hex) {
    if (hex.size() != 7 || hex[0] != '#') fail("palette expects #RRGGBB");
    unsigned value{};
    auto [p, err] = std::from_chars(hex.data() + 1, hex.data() + hex.size(), value, 16);
    if (p != hex.data() + hex.size() || err != std::errc{}) fail("invalid palette RGB: " + hex);
    return {uint8_t(value >> 16), uint8_t(value >> 8), uint8_t(value)};
}
Map readMap(const SourceRoot& root, const Json& value, int materials) {
    Json data = value;
    if (value.is_string()) data = lines(asset(root, value));
    array(data, 1, 256, "map");
    Map map;
    for (const auto& row : data) {
        std::vector<int> cells;
        if (row.is_string()) {
            for (char c : row.get<std::string>()) cells.push_back(colorIndex(c));
        } else {
            array(row, 1, 256, "map row");
            for (const auto& cell : row) cells.push_back(number(cell, 0, materials, "map cell"));
        }
        if (cells.empty() || cells.size() > 256 || (!map.empty() && cells.size() != map.front().size()))
            fail("invalid or ragged map dimensions");
        for (int cell : cells) if (cell < 0 || cell > materials) fail("unknown material in map row " + std::to_string(map.size()+1));
        map.push_back(std::move(cells));
    }
    return map;
}
}

Project loadProject(const std::filesystem::path& path) {
    const auto [root,manifest]=project_manifest::resolve(path);
    try {
        const Json json = readData(manifest);
        fields(json, {"version","genre","preset","seed","palette","background","fog","ink","map","dungeon",
                      "materials","visual_map","tile_overrides","art_profile","sprites","player","actors","layers","platforms","collision_scene","player_collision","goal","loot","loot_at","rules","sfx","music"});
        if (number(json.at("version"), 1, 1, "version") != 1) fail("unsupported schema");
        Project p;
        auto mode = json.at("genre").get<std::string>();
        if (mode == "platformer") p.genre = Genre::platformer;
        else if (mode == "topdown-rpg") p.genre = Genre::topdown;
        else if (mode == "roguelike") p.genre = Genre::rogue;
        else fail("unknown genre: " + mode);
        auto preset = json.value("preset", std::string("sunset"));
        if (preset == "sunset") p.preset = Preset::sunset;
        else if (preset == "dungeon_torch") p.preset = Preset::dungeonTorch;
        else if (preset == "cyberpunk_rain") p.preset = Preset::cyberpunkRain;
        else fail("unknown lighting preset: " + preset);
        p.seed = param<uint32_t>(json, "seed", 1, 0, UINT32_MAX);
        for (const auto& color : json.at("palette").get<std::vector<std::string>>()) {
            Rgb c = rgb(color);
            if (std::ranges::find(p.palette.colors, c) != p.palette.colors.end()) fail("duplicate palette color");
            p.palette.colors.push_back(c);
        }
        int colors = static_cast<int>(p.palette.colors.size());
        if (colors != 16 && colors != 32 && colors != 64) fail("palette must contain 16, 32 or 64 unique colors");
        p.palette.build();
        p.background = tintIndex(json.at("background"), colors);
        p.fog = tintIndex(json.value("fog", Json(p.background)), colors);
        p.ink = tintIndex(json.value("ink", Json(colors - 1)), colors);
        const auto& materials = json.at("materials");
        array(materials, 1, 16, "materials");
        auto profile=json.value("art_profile",Json::object());
        fields(profile,{"reference_height","outline","light_dir","detail_density","ramps","shapes"});
        param(profile,"reference_height",16,1,128);
        if (profile.contains("outline")) profile.at("outline").get<std::string>();
        if (profile.contains("shapes")) profile.at("shapes").get<std::string>();
        auto direction=profile.contains("light_dir")?point(profile.at("light_dir"),-1,1):Point{-1,-1};
        double detail=param(profile,"detail_density",1.,0.,1.);
        auto ramps=profile.value("ramps",Json::object());
        if (!ramps.is_object()) fail("art_profile ramps must be a map");
        for (const auto& r:ramps) {
            array(r,5,5,"art ramp");
            for (const auto& color:r) tintIndex(color,colors);
        }
        p.materials.emplace_back();
        for (const auto& material : materials) {
            fields(material, {"base","top","detail","ramp","atlas","variants","transitions"});
            Material m;
            m.base=tintIndex(material.at("base"),colors);
            m.top=material.contains("top")?tintIndex(material.at("top"),colors):-1;
            m.detail=param(material,"detail",detail,0.,1.);
            m.lightDirection=direction;
            if (material.contains("ramp")) {
                auto name=material.at("ramp").get<std::string>();
                if (!ramps.contains(name)) fail("unknown material art ramp");
                for (int i=0;i<5;++i) m.ramp[i]=tintIndex(ramps[name][i],colors);
            }
            if (material.contains("atlas")) {
                auto doc=author::loadAsset(asset(root,material.at("atlas")));
                if (doc.size.x!=tile || doc.size.y!=tile) fail("material atlas frames must be 16x16");
                for (auto& f:doc.doc["frames"]) f["hitbox"]={0,0,1,1};
                auto names=doc.frames();
                auto poses=author::indexedSprite(doc,p.palette).frames;
                for (size_t i=0;i<names.size();++i) m.atlas.emplace(names[i],std::move(poses[i]));
            }
            auto patterns=material.value("variants",Json::object());
            if (!patterns.is_object()) fail("material variants must be a map");
            for (const auto& [key,items]:patterns.items()) {
                int blob=-1;
                if (key!="default") {
                    auto [end,err]=std::from_chars(key.data(),key.data()+key.size(),blob);
                    if (err!=std::errc{} || end!=key.data()+key.size() || blob<0 || blob>46) fail("invalid Blob 47 id");
                }
                array(items,1,32,"tile variants");
                for (const auto& item:items) {
                    fields(item,{"frame","weight"});
                    auto frame=item.at("frame").get<std::string>();
                    if (!m.atlas.contains(frame)) fail("unknown tile frame: "+frame);
                    m.variants[blob].push_back({frame,param(item,"weight",1,1,1000)});
                }
            }
            auto transitions=material.value("transitions",Json::array());
            array(transitions,0,16,"tile transitions");
            for (const auto& def:transitions) {
                fields(def,{"frame","target","offset"});
                auto frame=def.at("frame").get<std::string>();
                if (!m.atlas.contains(frame)) fail("unknown transition frame: "+frame);
                auto offset=point(def.at("offset"),-1,1);
                if (offset.x==0 && offset.y==0) fail("transition offset cannot be zero");
                m.transitions.push_back({number(def.at("target"),0,int(materials.size()),"target material"),offset,frame});
            }
            p.materials.push_back(std::move(m));
        }
        const auto& sprites = json.at("sprites");
        if (!sprites.is_object() || sprites.empty() || sprites.size() > 64) fail("expected 1..64 named sprites");
        for (const auto& [name, source] : sprites.items()) {
            try {
                auto definition=source.is_string() ? readData(asset(root,source)) : source;
                if (definition.contains("cels")) p.sprites.emplace(name,author::indexedSprite(author::Asset(std::move(definition)),p.palette));
                else p.sprites.emplace(name,sprite(root,definition,colors));
            } catch (const std::exception& e) { fail("sprite " + name + ": " + e.what()); }
        }
        p.player = actor(p, json.at("player"), "player");
        p.rules = rules(json.value("rules", Json::object()), p.genre);
        if (json.contains("goal")) p.destination = point(json.at("goal"), 0);
        const auto lootAt = json.value("loot_at", Json::array());
        array(lootAt, 0, 64, "loot_at");
        for (const auto& at : lootAt) p.lootAt.push_back(point(at, 0, 255));
        if (json.contains("map") == json.contains("dungeon")) fail("provide exactly one of map or dungeon");
        if (json.contains("map")) p.map = readMap(root, json["map"], static_cast<int>(p.materials.size()) - 1);
        else {
            if (p.genre != Genre::rogue || p.materials.size() < 3) fail("dungeon requires roguelike and stone material 2");
            if (json.contains("goal") || json.at("player").contains("at"))
                fail("procedural dungeon selects player and goal coordinates");
            if (!p.lootAt.empty()) fail("procedural dungeon selects its own loot positions");
            const auto& setup = json["dungeon"];
            fields(setup, {"columns","rows"});
            Point spawn, exit;
            p.map = dungeon(param(setup,"columns",32,20,128), param(setup,"rows",22,11,128), p.seed, spawn, exit, p.lootAt);
            p.player.at = {spawn.x * tile + tile / 2, spawn.y * tile + tile / 2};
            p.destination = {exit.x * tile + tile / 2, exit.y * tile + tile / 2};
        }
        if (json.contains("visual_map")) {
            p.visualMap=readMap(root,json.at("visual_map"),int(p.materials.size())-1);
            if (p.visualMap.size()!=p.map.size() || p.visualMap.front().size()!=p.map.front().size())
                fail("visual_map dimensions must match collision map");
        }
        auto overrides=json.value("tile_overrides",Json::array());
        array(overrides,0,4096,"tile overrides");
        const auto& visual=p.visualMap.empty()?p.map:p.visualMap;
        for (const auto& o:overrides) {
            fields(o,{"at","frame"});
            auto at=point(o.at("at"),0,255);
            if (at.y>=int(visual.size()) || at.x>=int(visual[at.y].size())) fail("tile override outside map");
            auto frame=o.at("frame").get<std::string>();
            if (!p.materials[visual[at.y][at.x]].atlas.contains(frame) ||
                !p.tileOverrides.emplace(std::pair{at.x,at.y},frame).second) fail("unknown or duplicate tile override");
        }
        const auto actors = json.value("actors", Json::array());
        array(actors, 0, 64, "actors");
        std::set<std::string> ids{p.player.id};
        for (const auto& value : actors) {
            auto npc = actor(p, value, {});
            if (!ids.insert(npc.id).second) fail("duplicate entity id: " + npc.id);
            p.actors.push_back(std::move(npc));
        }
        auto validateActor = [&](const Actor& npc) {
            if (npc.at.x < 0 || npc.at.y < 0) fail(npc.id + " requires an at coordinate");
            if (npc.at.x >= int(p.map.front().size()) * tile || npc.at.y >= int(p.map.size()) * tile)
                fail(npc.id + " pivot outside map");
            if (p.genre == Genre::rogue && p.map[npc.at.y / tile][npc.at.x / tile])
                fail(npc.id + " pivot inside solid terrain");
            Box bounds = p.sprites.at(npc.sprite).hitbox;
            if (p.genre == Genre::rogue && (bounds.x < -tile/2 || bounds.y < -tile/2 ||
                bounds.x + bounds.w > tile/2 || bounds.y + bounds.h > tile/2))
                fail(npc.id + " hitbox must fit one tile around the pivot in roguelike mode");
            bounds.x += npc.at.x; bounds.y += npc.at.y;
            if (blocked(p.map, bounds)) fail(npc.id + " starts inside solid terrain or outside the map");
        };
        validateActor(p.player);
        if (p.genre == Genre::rogue && (p.player.at.x % tile != tile / 2 || p.player.at.y % tile != tile / 2))
            fail("roguelike player must stand at the center of a tile");
        for (const auto& npc : p.actors) validateActor(npc);
        if (p.destination.x >= 0 && blocked(p.map, {double(p.destination.x), double(p.destination.y), 1, 1}))
            fail("goal inside solid terrain or outside the map");
        const auto layers = json.value("layers", Json::array());
        array(layers, 0, 24, "layers");
        for (const auto& value : layers) {
            fields(value, {"sprite","at","scroll","fog","repeat_x","repeat_y","effect","amplitude"});
            auto name = value.at("sprite").get<std::string>();
            if (!p.sprites.contains(name)) fail("unknown layer sprite: " + name);
            const auto scroll = value.value("scroll", Json::array({1,1}));
            array(scroll, 2, 2, "scroll");
            p.layers.push_back({name, point(value.at("at")),
                                {number(scroll[0],0.,2.,"scroll x"), number(scroll[1],0.,2.,"scroll y")},
                                param(value,"fog",0.,0.,1.), value.value("repeat_x",false), value.value("repeat_y",false),
                                effect(value), param(value,"amplitude",2,0,8)});
        }
        const auto platforms = json.value("platforms", Json::array());
        array(platforms, 0, 32, "platforms");
        if (!platforms.empty() && p.genre != Genre::platformer) fail("platforms require platformer mode");
        for (const auto& value : platforms) {
            fields(value, {"id","box","travel","period","color"});
            auto id = value.at("id").get<std::string>();
            if (id.empty() || id.size() > 64 || !ids.insert(id).second) fail("invalid or duplicate platform id: " + id);
            Box bounds = box(value.at("box"));
            Point travel = point(value.at("travel"), -512, 512);
            int period = param(value,"period",120,30,3600);
            int steps = std::max({1,std::abs(travel.x),std::abs(travel.y)});
            if (2. * steps / period > 12.) fail("platform " + id + " exceeds 12 pixels per frame");
            for (int i = 0; i <= steps; ++i) {
                double t = double(i) / steps;
                if (blocked(p.map, {bounds.x + t * travel.x, bounds.y + t * travel.y, bounds.w, bounds.h}))
                    fail("platform " + id + " intersects terrain on its route");
            }
            p.platforms.push_back({id, bounds, travel, period, tintIndex(value.at("color"),colors)});
        }
        Box playerStart = p.sprites.at(p.player.sprite).hitbox;
        playerStart.x += p.player.at.x;
        playerStart.y += p.player.at.y;
        for (const auto& platform : p.platforms) if (overlaps(playerStart, platform.bounds))
            fail("player starts inside platform " + platform.id);
        if (json.contains("player_collision")) {
            if (!json.contains("collision_scene")) fail("player_collision requires collision_scene");
            const auto& filter=json.at("player_collision");
            fields(filter,{"layer","mask"});
            p.playerLayer=param(filter,"layer",p.playerLayer,uint32_t{1},uint32_t{0xffffffffu});
            p.playerMask=param(filter,"mask",p.playerMask,uint32_t{0},uint32_t{0xffffffffu});
        }
        if (json.contains("collision_scene")) {
            if (p.genre==Genre::rogue) fail("collision_scene requires platformer or topdown-rpg mode");
            const auto base=std::filesystem::canonical(root.path.empty()?Path("."):root.path);
            const auto source=std::filesystem::canonical(asset({base,root.manifestMode},json.at("collision_scene")));
            const auto relative=source.lexically_relative(base);
            if (relative.empty()||*relative.begin()==".."||!std::filesystem::is_regular_file(source)||
                std::filesystem::file_size(source)>8u*1024u*1024u)
                fail("collision_scene must be a regular JSON file within the project, at most 8 MiB");
            const auto sceneDoc=readJson(source);
            const auto result=scene_graph::resolveDocument(sceneDoc);
            p.areaVolumes=areaVolumes(sceneDoc);
            p.sceneEffects=parseSceneEffects2D(sceneDoc);
            const double mapW=p.map.front().size()*tile,mapH=p.map.size()*tile;
            for (const auto& row : result.at("nodes")) {
                if (!row.contains("collider2d_world")) continue;
                if (p.staticColliders.size()==128) fail("collision_scene allows at most 128 authored static colliders");
                const auto& c=row.at("collider2d_world");
                auto id=row.at("id").get<std::string>();
                if (!ids.insert(id).second) fail("duplicate entity id: "+id);
                const auto& b=c.at("box");
                const Box bounds{b[0].get<double>(),b[1].get<double>(),b[2].get<double>(),b[3].get<double>()};
                if (bounds.x<0||bounds.y<0||bounds.x+bounds.w>mapW||bounds.y+bounds.h>mapH)
                    fail("authored collider outside map: "+id);
                const auto layer=c.at("layer").get<uint32_t>(),mask=c.at("mask").get<uint32_t>();
                if ((layer&p.playerMask)&&(mask&p.playerLayer)&&overlaps(playerStart,bounds))
                    fail("player starts inside authored collider "+id);
                if (mask&1u) for (const auto& platform:p.platforms)
                    if (overlaps(platform.bounds,bounds)) fail("platform starts inside authored collider "+id);
                p.staticColliders.push_back({std::move(id),bounds,layer,mask});
            }
        }
        if (json.contains("loot")) {
            auto value = readData(asset(root, json["loot"]));
            array(value, 1, 64, "loot table");
            std::set<std::string> items;
            for (const auto& entry : value) {
                fields(entry, {"id","weight","color"});
                auto id = entry.at("id").get<std::string>();
                if (id.empty() || id.size() > 64 || !items.insert(id).second) fail("invalid or duplicate loot id");
                p.loot.push_back({id, number(entry.at("weight"),1,1000,"loot weight"), tintIndex(entry.at("color"), colors)});
            }
        }
        if (!p.lootAt.empty() && p.loot.empty()) fail("loot positions require a loot table");
        for (Point at : p.lootAt)
            if (blocked(p.map, {double(at.x * tile), double(at.y * tile), tile, tile})) fail("loot inside wall or outside map");
        if (json.contains("sfx")) {
            const auto& sfx = json["sfx"];
            if (!sfx.is_object() || sfx.size() > 32) fail("sfx must map event names to files or SFX objects");
            for (const auto& [name, value] : sfx.items()) {
                try { p.sounds.emplace(name, sound(value.is_string() ? readData(asset(root, value)) : value)); }
                catch (const std::exception& e) { fail("SFX " + name + ": " + e.what()); }
            }
        }
        if (json.contains("music")) {
            const auto& music = json["music"];
            fields(music, {"tracks","scale","loop"});
            const auto& tracks = music.at("tracks");
            array(tracks,4,4,"music tracks");
            auto scale = music.value("scale", std::string("chromatic"));
            p.musicLoop = music.value("loop", false);
            for (int i = 0; i < 4; ++i) {
                Path track = asset(root, tracks[i]);
                try { p.song[i] = parseMml(readText(track), scale, i); }
                catch (const std::exception& e) { fail(track.string() + ": " + e.what()); }
            }
        }
        return p;
    } catch (const std::exception& e) {
        fail(manifest.string() + ": " + e.what());
    }
}

Sfx loadSfx(const std::filesystem::path& path) {
    try { return sound(readData(path)); }
    catch (const std::exception& e) { fail(path.string() + ": " + e.what()); }
}

std::vector<Input> loadInput(const std::filesystem::path& path, int frames) {
    std::vector<Input> result(frames);
    if (path.empty()) return result;
    auto json = readData(path);
    fields(json, {"events"});
    const auto& events = json.at("events");
    array(events, 0, 100000, "input events");
    int previous = -1;
    for (const auto& event : events) {
        fields(event, {"frame","keys"});
        int frame = number(event.at("frame"),0,1000000,"input frame");
        if (frame <= previous) fail("input frames must be strictly increasing");
        previous = frame;
        Input state;
        const auto& keys = event.at("keys");
        array(keys,0,6,"keys");
        std::set<std::string> used;
        for (const auto& item : keys) {
            auto key = item.get<std::string>();
            if (!used.insert(key).second) fail("duplicate input key: " + key);
            if (key == "left") state.left = true;
            else if (key == "right") state.right = true;
            else if (key == "up") state.up = true;
            else if (key == "down") state.down = true;
            else if (key == "jump") state.jump = true;
            else if (key == "interact") state.interact = true;
            else fail("unknown input key: " + key);
        }
        if (frame < frames) result[frame] = state;
    }
    size_t index = 0;
    for (int f = 0; f < frames; ++f) {
        if (index < events.size() && events[index].at("frame").get<int>() == f) ++index;
        else if (f > 0) result[f] = result[f - 1];
    }
    return result;
}
}
