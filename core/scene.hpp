#pragma once
#include "core/project.hpp"
#include "core/runtime_ecs.hpp"
#include "parsers/data.hpp"
#include "physics/physics.hpp"

namespace pixel {
struct Particle {
    Vec at, speed;
    int life{}, color{};
};
struct Pickup {
    Point at;
    const Loot* item;
    bool collected{};
};
struct PlayerController2D {
    Input previous{};
    int facing=1, coyote{}, buffer{}, squash{}, turns{}, steps{};
};
struct RuntimePlayer2D {
    ecs::Entity entity;
    Body body;
    PlayerController2D controller;
};
struct RuntimeNpc2D { Point pivot; Box bounds; };
struct RuntimePlatform2D { Box bounds; };
struct RuntimeStaticCollider2D { Box bounds; uint32_t layer,mask; };

class Scene {
public:
    explicit Scene(const Project& project, bool soundEnabled=true);
    void step(int frame, Input input);
    Canvas render(int frame,bool exportFrame,bool neutralLighting=false,std::span<uint8_t> owners={});
    Json report(int frame) const;
    Json checkpoint(int nextFrame) const;
    int restoreCheckpoint(const Json& state);
    // Use ownership and coverage from the immediately preceding render.
    Json visualReport(int frame,std::span<const std::uint8_t> owners) const;
    RuntimePlayer2D inspectPlayer() const noexcept;
    const RuntimeNpc2D& inspectNpc(std::size_t i) const noexcept { return runtime.require<RuntimeNpc2D>(npcEntities.at(i)); }
    const RuntimePlatform2D& inspectPlatform(std::size_t i) const noexcept { return runtime.require<RuntimePlatform2D>(platformEntities.at(i)); }
    ecs::Entity npcHandle(std::size_t i) const { return npcEntities.at(i); }
    ecs::Entity platformHandle(std::size_t i) const { return platformEntities.at(i); }
    ecs::Entity staticColliderHandle(std::size_t i) const { return staticEntities.at(i); }
    const RuntimeStaticCollider2D& inspectStaticCollider(std::size_t i) const noexcept {
        return runtime.require<RuntimeStaticCollider2D>(staticEntities.at(i));
    }
    Mixer mixer;
private:
    const Project& p;
    bool soundEnabled;
    Random rng;
    ecs::RuntimeWorld<Body,PlayerController2D,RuntimeNpc2D,RuntimePlatform2D,RuntimeStaticCollider2D> runtime;
    ecs::Entity playerEntity;
    Body& playerBody() noexcept { return runtime.require<Body>(playerEntity); }
    const Body& playerBody() const noexcept { return runtime.require<Body>(playerEntity); }
    PlayerController2D& controller() noexcept { return runtime.require<PlayerController2D>(playerEntity); }
    const PlayerController2D& controller() const noexcept { return runtime.require<PlayerController2D>(playerEntity); }
    Box playerHitbox;
    Vec camera;
    Point cameraPixel;
    std::vector<ecs::Entity> npcEntities, platformEntities, staticEntities;
    std::vector<std::size_t> activePlayerStatics;
    std::vector<bool> activeAreas;
    void updateAreaVolumes(bool notify);
    CollisionBoxes platformCollision() const noexcept;
    CollisionBoxes npcCollision() const noexcept;
    std::vector<Pickup> pickups;
    std::vector<Particle> particles;
    std::vector<Coverage> coverage;
    std::vector<std::vector<uint8_t>> visibility;
    std::vector<std::vector<uint8_t>> masks;
    std::vector<std::vector<Look>> layerLooks;
    int dialogueAge{};
    bool goal{};
    const Actor* speaker{};
    Json events, collisions, warnings;
    Point pivot() const;
    Point cell() const;
    void controls(int frame, Input input);
    void movePlatforms(int frame);
    void updateCamera(bool immediate);
    void updateFov();
    void checkInteraction();
    void emit(std::string_view name);
    void burst(Point at, int color, int count);
    void recordImpact(Impact impact, bool landing);
};
}
