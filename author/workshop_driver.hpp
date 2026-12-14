#pragma once
#include "author/io.hpp"
#include "graphics/graphics.hpp"
#include <memory>

namespace pixel::author {
class WorkshopDriver {
    struct Impl;
    std::unique_ptr<Impl> impl;
public:
    WorkshopDriver(const Path& world,const Path& script,int ticks);
    ~WorkshopDriver();
    Json step(int tick,std::string_view overrideAction={});
    static bool validAction(std::string_view action);
    Json dependencies() const;
    Point player() const;
    Point camera() const;
    int draw(Canvas& target,const Palette& palette,Point origin,bool exact,int tick,bool debug) const;
};
}
