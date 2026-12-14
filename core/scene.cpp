#include "core/scene.hpp"
#include "core/profile.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <cmath>

namespace pixel {
namespace {
Box at(Box local, Point pos) {
    local.x += pos.x;
    local.y += pos.y;
    return local;
}
Point center(Point grid) { return {grid.x * tile + tile / 2, grid.y * tile + tile / 2}; }
int axis(bool positive, bool negative) { return int(positive) - int(negative); }
}

Scene::Scene(const Project& project, bool soundEnabled) : mixer(project.song, project.seed ^ 0xc622f137u, project.musicLoop),
    p(project), soundEnabled(soundEnabled), rng(p.seed ^ 0x991aU), playerHitbox(p.sprites.at(p.player.sprite).hitbox),
    coverage(width * height), visibility(p.map.size(), std::vector<uint8_t>(p.map.front().size())),
    masks(visibility) {
    activeAreas.resize(p.areaVolumes.size());
    playerEntity=runtime.spawn();
    runtime.emplace<Body>(playerEntity);
    runtime.emplace<PlayerController2D>(playerEntity);
    playerBody().bounds = at(playerHitbox, p.player.at);
    npcEntities.reserve(p.actors.size());
    platformEntities.reserve(p.platforms.size());
    for (const auto& npc : p.actors) {
        const auto e=runtime.spawn();
        runtime.emplace<RuntimeNpc2D>(e,npc.at,at(p.sprites.at(npc.sprite).hitbox,npc.at));
        npcEntities.push_back(e);
    }
    for (const auto& platform : p.platforms) {
        const auto e=runtime.spawn();
        runtime.emplace<RuntimePlatform2D>(e,platform.bounds);
        platformEntities.push_back(e);
    }
    staticEntities.reserve(p.staticColliders.size());
    for (std::size_t i=0;i<p.staticColliders.size();++i) {
        const auto& s=p.staticColliders[i];
        const auto e=runtime.spawn();
        const auto* collider=runtime.emplace<RuntimeStaticCollider2D>(e,s.bounds,s.layer,s.mask);
        staticEntities.push_back(e);
        if ((collider->layer&p.playerMask)&&(collider->mask&p.playerLayer)) activePlayerStatics.push_back(i);
    }
    if (p.genre == Genre::platformer) moveIndexed(playerBody(), {}, p.map, platformCollision());
    int total = 0;
    for (const auto& item : p.loot) total += item.weight;
    for (Point grid : p.lootAt) {
        int choice = rng.below(total);
        for (const auto& item : p.loot) {
            choice -= item.weight;
            if (choice < 0) { pickups.push_back({center(grid), &item}); break; }
        }
    }
    const auto& visuals=p.visualMap.empty()?p.map:p.visualMap;
    for (int y = 0; y < int(visuals.size()); ++y)
        for (int x = 0; x < int(visuals[y].size()); ++x)
            if (visuals[y][x]) masks[y][x] = blobMask(visuals,x,y);
    for (const auto& layer : p.layers) {
        auto& looks = layerLooks.emplace_back();
        for (int light = -2; light <= 2; ++light) looks.push_back(makeLook(p.palette, light, p.fog, layer.fog));
    }
    updateCamera(true);
    if (p.genre == Genre::rogue) updateFov();
}
Point Scene::pivot() const {
    return {int(std::lround(playerBody().bounds.x - playerHitbox.x)), int(std::lround(playerBody().bounds.y - playerHitbox.y))};
}
Point Scene::cell() const {
    return {int(std::floor((playerBody().bounds.x + playerBody().bounds.w / 2) / tile)),
            int(std::floor((playerBody().bounds.y + playerBody().bounds.h / 2) / tile))};
}
void Scene::emit(std::string_view name) {
    events.push_back({{"type", name}});
    if(!soundEnabled) return;
    auto sound = p.sounds.find(std::string(name));
    if (sound != p.sounds.end()) mixer.trigger(sound->second);
}
void Scene::burst(Point pos, int color, int count) {
    for (int i = 0; i < count && particles.size() < 256; ++i)
        particles.push_back({{double(pos.x), double(pos.y)}, {rng.below(25) / 10. - 1.2, -.4 - rng.below(18) / 10.},
                             12 + rng.below(18), color});
}

CollisionBoxes Scene::platformCollision() const noexcept {
    return {platformEntities.size()+activePlayerStatics.size(),this,[](const void* self,std::size_t i){
        const auto& s=*static_cast<const Scene*>(self);
        return i<s.platformEntities.size()?s.inspectPlatform(i).bounds:
            s.inspectStaticCollider(s.activePlayerStatics[i-s.platformEntities.size()]).bounds;
    }};
}
CollisionBoxes Scene::npcCollision() const noexcept {
    return {npcEntities.size()+activePlayerStatics.size(),this,[](const void* self,std::size_t i){
        const auto& s=*static_cast<const Scene*>(self);
        return i<s.npcEntities.size()?s.inspectNpc(i).bounds:
            s.inspectStaticCollider(s.activePlayerStatics[i-s.npcEntities.size()]).bounds;
    }};
}

void Scene::movePlatforms(int frame) {
    auto& body = playerBody();
    for (size_t i = 0; i < p.platforms.size(); ++i) {
        const Platform& def = p.platforms[i];
        Box& box = runtime.require<RuntimePlatform2D>(platformEntities[i]).bounds;
        double phase = double(frame % def.period) / def.period;
        double offset = 1 - std::abs(2 * phase - 1);
        Vec delta{std::clamp(def.bounds.x + offset * def.travel.x - box.x, -12., 12.),
                  std::clamp(def.bounds.y + offset * def.travel.y - box.y, -12., 12.)};
        int n = int(std::ceil(std::max(std::abs(delta.x), std::abs(delta.y))));
        if (n == 0) continue;
        Vec step{delta.x / n, delta.y / n};
        for (int j = 0; j < n; ++j) {
            const Box old = box;
            const Body before = body;
            box.x += step.x;
            box.y += step.y;
            bool obstructed = blocked(p.map, box);
            for (size_t k = 0; k < platformEntities.size(); ++k)
                if (k != i && overlaps(box, inspectPlatform(k).bounds)) obstructed = true;
            for (std::size_t k=0;!obstructed&&k<staticEntities.size();++k) {
                const auto& s=inspectStaticCollider(k);
                if ((s.mask&1u)&&overlaps(box,s.bounds)) obstructed=true;
            }
            if (!obstructed && before.support == int(i)) {
                moveIndexed(body, step, p.map, platformCollision(), int(i));
                Box floor = body.bounds;
                floor.y += .01;
                if (overlaps(floor, box) && !overlaps(body.bounds, box)) {
                    body.support = int(i);
                    body.grounded = true;
                }
            } else if (!obstructed && overlaps(box, body.bounds)) {
                Vec push;
                if (step.x > 0 && before.bounds.x >= old.x + old.w) push.x = box.x + box.w - before.bounds.x;
                if (step.x < 0 && before.bounds.x + before.bounds.w <= old.x) push.x = box.x - before.bounds.x - before.bounds.w;
                if (step.y > 0 && before.bounds.y >= old.y + old.h) push.y = box.y + box.h - before.bounds.y;
                if (step.y < 0 && before.bounds.y + before.bounds.h <= old.y) push.y = box.y - before.bounds.y - before.bounds.h;
                moveIndexed(body, push, p.map, platformCollision(), int(i));
                collisions.push_back({{"type","platform_push"},{"other",def.id}});
            }
            if (obstructed || overlaps(box, body.bounds)) {
                box = old;
                body = before;
                collisions.push_back({{"type","platform_blocked"},{"other",def.id}});
                break;
            }
        }
    }
}

void Scene::recordImpact(Impact impact, bool landing) {
    auto add = [&](const char* axisName, int obstacle, bool landed) {
        std::string_view other = "terrain";
        if (obstacle >= 0) {
            const auto i=std::size_t(obstacle);
            const bool side=p.genre==Genre::platformer;
            const auto base=side?p.platforms.size():p.actors.size();
            other=i<base?(side?p.platforms[i].id:p.actors[i].id):p.staticColliders[activePlayerStatics[i-base]].id;
        }
        collisions.push_back({{"type",landed ? "land" : "contact"},{"axis",axisName},{"other",other}});
    };
    if (impact.x) add("x",impact.obstacleX,false);
    if (impact.y) add("y",impact.obstacleY,landing);
}

void Scene::controls(int frame, Input input) {
    auto& body = playerBody();
    auto& control = controller();
    int x = axis(input.right, input.left), y = axis(input.down, input.up);
    if (x) control.facing = x;
    if (p.genre == Genre::platformer) {
        movePlatforms(frame);
        bool ground = body.grounded;
        int support = body.support;
        if (input.jump && !control.previous.jump) control.buffer = p.rules.buffer + 1;
        if (ground) control.coyote = p.rules.coyote + 1;
        if (control.buffer && control.coyote) {
            body.velocity.y = -p.rules.jump;
            body.grounded = false;
            control.buffer = control.coyote = 0;
            emit("jump");
            burst(pivot(), p.ink, 6);
        }
        if (control.buffer) --control.buffer;
        if (control.coyote) --control.coyote;
        body.velocity.x = x * p.rules.speed;
        body.velocity.y = std::min(body.velocity.y + p.rules.gravity, p.rules.terminal);
        bool descending = body.velocity.y >= 0;
        Impact impact = moveIndexed(body, body.velocity, p.map, platformCollision());
        bool landing = !ground && descending && body.grounded;
        if (landing) {
            control.squash = 9;
            emit("land");
            burst(pivot(), p.ink, 8);
        }
        impact.y = impact.y && (landing || !descending || support != body.support);
        recordImpact(impact, landing);
    } else if (p.genre == Genre::topdown) {
        double speed = p.rules.speed * (x && y ? std::sqrt(.5) : 1.);
        body.velocity = {x * speed, y * speed};
        recordImpact(moveIndexed(body, body.velocity, p.map, npcCollision()), false);
    } else {
        bool edgeX = (input.right && !control.previous.right) || (input.left && !control.previous.left);
        bool edgeY = (input.down && !control.previous.down) || (input.up && !control.previous.up);
        if ((edgeX && x) || (edgeY && y)) {
            ++control.turns;
            Point origin = cell();
            Point target{origin.x + (edgeX ? x : 0), origin.y + (!edgeX && edgeY ? y : 0)};
            Box next = at(playerHitbox, center(target));
            std::size_t occupant=0;
            while(occupant<npcEntities.size()&&!overlaps(next,inspectNpc(occupant).bounds))++occupant;
            if (blocked(p.map, next) || occupant != npcEntities.size()) {
                collisions.push_back({{"type","blocked_turn"},{"cell",{target.x,target.y}},
                                      {"other",occupant == npcEntities.size() ? "terrain" : p.actors[occupant].id}});
            } else {
                body.bounds = next;
                emit("step");
                updateFov();
            }
        } else if (input.interact && !control.previous.interact && !speaker) {
            ++control.turns;
        }
    }
    bool walking = body.velocity.x != 0 || (p.genre == Genre::topdown && body.velocity.y != 0);
    if (walking && (p.genre != Genre::platformer || body.grounded)) {
        if (++control.steps % 11 == 0) emit("step");
    } else control.steps = 0;
}

void Scene::updateCamera(bool immediate) {
    Point focus = pivot();
    double ahead = p.genre == Genre::platformer ? p.rules.lookAhead * controller().facing : 0;
    auto coordinate = [&](double current, double desired, int limit) {
        double target = std::clamp(desired, 0., double(std::max(0, limit)));
        return immediate ? target : std::lerp(current, target, .16);
    };
    camera.x = coordinate(camera.x, focus.x + ahead - width / 2., int(p.map.front().size()) * tile - width);
    camera.y = coordinate(camera.y, focus.y - height / 2., int(p.map.size()) * tile - height);
    cameraPixel = {int(std::lround(camera.x)), int(std::lround(camera.y))};
}
void Scene::updateFov() {
    Point origin = cell();
    int radius = p.rules.fov;
    for (int y = 0; y < int(visibility.size()); ++y) {
        for (int x = 0; x < int(visibility[y].size()); ++x) {
            int dx = x - origin.x, dy = y - origin.y;
            if (dx * dx + dy * dy <= radius * radius && visible(p.map, origin, {x,y})) visibility[y][x] = 2;
            else if (visibility[y][x] == 2) visibility[y][x] = 1;
        }
    }
}
void Scene::checkInteraction() {
    if (speaker) {
        if (dialogueAge / 2 < characterCount(speaker->dialogue)) dialogueAge = characterCount(speaker->dialogue) * 2;
        else { emit("dialogue_end"); speaker = nullptr; }
        return;
    }
    const Actor* closest = nullptr;
    int best = 24 * 24 + 1;
    Point source = pivot();
    for (std::size_t i=0;i<p.actors.size();++i) {
        const auto& npc=p.actors[i];
        const auto at=inspectNpc(i).pivot;
        int dx = at.x - source.x, dy = at.y - source.y;
        int dist = dx * dx + dy * dy;
        if (dist < best && !npc.dialogue.empty() && visible(p.map, cell(), {at.x / tile, at.y / tile})) {
            closest = &npc;
            best = dist;
        }
    }
    if (closest) {
        speaker = closest;
        playerBody().velocity.x = 0;
        if (p.genre != Genre::platformer) playerBody().velocity.y = 0;
        dialogueAge = 0;
        emit("interact");
        events.back()["actor"] = speaker->id;
    }
}
void Scene::updateAreaVolumes(bool notify) {
    for (std::size_t i=0; i<p.areaVolumes.size(); ++i) {
        const auto& area=p.areaVolumes[i];
        const auto now=overlaps(playerBody().bounds,area.bounds);
        if (notify && activeAreas[i]!=now)
            events.push_back({{"type",now?"volume_enter":"volume_exit"},{"volume",area.id},{"actor",p.player.id}});
        activeAreas[i]=now;
    }
}

void Scene::step(int frame, Input input) {
    if(soundEnabled) { profile::Span timing("audio_events"); playSceneEffects2D(p.sceneEffects,frame,mixer); }
    auto& body = playerBody();
    auto& control = controller();
    events = Json::array(); collisions = Json::array(); warnings = Json::array();
    if (control.squash > 0) --control.squash;
    {
        profile::Span timing("physics_input");
        if (!speaker) controls(frame, input);
        else if (p.genre == Genre::platformer) controls(frame, {});
    }
    {
    profile::Span timing("interactions");
    if (input.interact && !control.previous.interact) checkInteraction();
    control.previous = input;
    updateAreaVolumes(true);
    if (speaker) ++dialogueAge;
    Point pos = pivot();
    for (auto& pickup : pickups) {
        if (!pickup.collected && overlaps(body.bounds, {double(pickup.at.x - 5),double(pickup.at.y - 5),10,10})) {
            pickup.collected = true;
            emit("coin");
            events.back()["item"] = pickup.item->id;
            burst(pickup.at, pickup.item->color, 12);
        }
    }
    if (!goal && p.destination.x >= 0 && std::abs(pos.x - p.destination.x) <= 10 && std::abs(pos.y - p.destination.y) <= 10) {
        goal = true;
        emit("goal");
        burst(p.destination, p.ink, 24);
    }
    }
    {
    profile::Span timing("effects_camera");
    for (auto& part : particles) {
        part.at.x += part.speed.x;
        part.at.y += part.speed.y;
        part.speed.y += .12;
        --part.life;
    }
    std::erase_if(particles, [](const Particle& part) { return part.life <= 0; });
    updateCamera(false);
    }
}

RuntimePlayer2D Scene::inspectPlayer() const noexcept {
    return {playerEntity,playerBody(),controller()};
}

Json Scene::report(int frame) const {
    auto& body = playerBody();
    auto& control = controller();
    auto bounds = [](Box box) { return Json::array({box.x,box.y,box.w,box.h}); };
    Point pos = pivot();
    Json entities = Json::array({{{"id",p.player.id},{"pivot",{pos.x,pos.y}},{"aabb",bounds(body.bounds)},
                                  {"velocity",{body.velocity.x,body.velocity.y}},{"grounded",body.grounded}}});
    for (size_t i = 0; i < p.actors.size(); ++i) {
        const auto& npc=inspectNpc(i);
        entities.push_back({{"id",p.actors[i].id},{"pivot",{npc.pivot.x,npc.pivot.y}},{"aabb",bounds(npc.bounds)}});
    }
    for (size_t i = 0; i < p.platforms.size(); ++i)
        entities.push_back({{"id",p.platforms[i].id},{"aabb",bounds(inspectPlatform(i).bounds)}});
    for (std::size_t i=0;i<staticEntities.size();++i) {
        const auto& s=inspectStaticCollider(i);
        entities.push_back({{"id",p.staticColliders[i].id},{"aabb",bounds(s.bounds)},
                            {"collider2d",{{"layer",s.layer},{"mask",s.mask}}}});
    }
    Point grid = cell();
    Json result{{"frame",frame},{"camera",{cameraPixel.x,cameraPixel.y}},{"entities",std::move(entities)},
                {"collisions",collisions},{"warnings",warnings},{"events",events},{"particles",particles.size()},{"goal",goal}};
    if (!p.areaVolumes.empty()) {
        auto areas=Json::array();
        for (std::size_t i=0; i<p.areaVolumes.size(); ++i)
            if (activeAreas[i]) areas.push_back(p.areaVolumes[i].id);
        result["active_volumes"]=std::move(areas);
    }
    if (p.genre == Genre::rogue) result.update(Json{{"turn",control.turns},{"player_cell",{grid.x,grid.y}}});
    if (speaker) result["dialogue"] = {{"actor",speaker->id},{"visible_chars",std::min(dialogueAge / 2,characterCount(speaker->dialogue))}};
    return result;
}
}
