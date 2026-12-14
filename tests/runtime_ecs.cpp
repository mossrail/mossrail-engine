#include "core/runtime_ecs.hpp"
#include <cstdlib>
#include <iostream>
#include <vector>

namespace {
struct Position { int x; };
struct Input { bool jump; };
struct Tag {};
using pixel::ecs::Entity;
void check(bool value) { if(!value)std::exit(1); }
}

int main() {
    using pixel::ecs::RuntimeWorld;
    RuntimeWorld<Position, Input, Tag> world;
    const auto a=world.spawn(), b=world.spawn(), c=world.spawn();
    check(a==Entity{0,1}&&b==Entity{1,1}&&c==Entity{2,1});
    check(!world.alive(Entity{})&&!world.get<Position>(b));
    world.emplace<Position>(c,40);
    world.emplace<Position>(a,10);
    world.emplace<Input>(a,true);
    world.emplace<Input>(b,true);
    world.emplace<Input>(c,false);
    world.emplace<Tag>(c);
    std::vector<Entity> seen;
    world.each<Position,Input>([&](auto who,auto& at,auto& input){
        seen.push_back(who);
        if(input.jump)at.x+=5;
    });
    check(seen==std::vector<Entity>{a,c});
    check(world.require<Position>(a).x==15&&world.require<Position>(c).x==40);
    check(world.remove<Input>(a)&&!world.remove<Input>(a));
    check(world.destroy(c)&&!world.destroy(c));
    check(!world.get<Tag>(c)&&!world.emplace<Tag>(c));
    const auto fresh=world.spawn();
    check(fresh.slot==c.slot&&fresh.generation==c.generation+1);
    check(!world.get<Position>(fresh)&&!world.get<Tag>(fresh)&&!world.get<Input>(fresh));
    check(!world.remove<Tag>(c)&&!world.get<Position>(c));
    world.emplace<Position>(fresh,90);
    const auto& view=world;
    check(view.require<Position>(fresh).x==90&&view.alive(fresh));
    seen.clear();
    world.each<Position>([&](auto id,auto&){seen.push_back(id);});
    check(seen==std::vector<Entity>{a,fresh});
    std::cout<<"Runtime ECS: component query, mutation, stable order and stale handle isolation passed\n";
}
