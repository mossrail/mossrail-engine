#pragma once

// A private, build-time snapshot of validated Project values. Not an interchange
// format, nor a browser asset loader: the native parser remains source of truth.
#include "core/project.hpp"
#include <bit>
#include <cstdlib>
#include <cstring>
#include <type_traits>

namespace pixel::portable_runtime {
template<class A,class T> void fields(A&,T&) = delete;
template<class A> void fields(A& a, Rgb& x) { a(x.r,x.g,x.b); }
template<class A> void fields(A& a, Point& x) { a(x.x,x.y); }
template<class A> void fields(A& a, Vec& x) { a(x.x,x.y); }
template<class A> void fields(A& a, Box& x) { a(x.x,x.y,x.w,x.h); }
template<class A> void fields(A& a, Pose& x) { a(x.pixels,x.duration); }
template<class A> void fields(A& a, Sprite& x) { a(x.pivot,x.hitbox,x.frames); }
template<class A> void fields(A& a, TileVariant& x) { a(x.frame,x.weight); }
template<class A> void fields(A& a, TileTransition& x) { a(x.target,x.offset,x.frame); }
template<class A> void fields(A& a, Material& x) {
    a(x.base,x.top,x.detail,x.ramp,x.lightDirection,x.atlas,x.variants,x.transitions);
}
template<class A> void fields(A& a, Actor& x) { a(x.id,x.sprite,x.at,x.dialogue,x.effect,x.amplitude); }
template<class A> void fields(A& a, Layer& x) {
    a(x.sprite,x.at,x.scroll,x.fog,x.repeatX,x.repeatY,x.effect,x.amplitude);
}
template<class A> void fields(A& a, Platform& x) { a(x.id,x.bounds,x.travel,x.period,x.color); }
template<class A> void fields(A& a, StaticCollider2D& x) { a(x.id,x.bounds,x.layer,x.mask); }
template<class A> void fields(A& a, AreaVolume2D& x) { a(x.id,x.label,x.bounds); }
template<class A> void fields(A& a, SceneEffects2D& x) {
    a(x.origin,x.color,x.radius,x.power,x.level,x.rate,x.midi,x.loopTicks,x.light,x.particles,x.audio);
}
template<class A> void fields(A& a, Rules& x) {
    a(x.speed,x.gravity,x.jump,x.terminal,x.coyote,x.buffer,x.lookAhead,x.fov);
}
template<class A> void fields(A& a, Loot& x) { a(x.id,x.weight,x.color); }
template<class A> void fields(A& a, Sfx& x) {
    a(x.shape,x.from,x.to,x.attack,x.decay,x.sustain,x.hold,x.release,x.gain,x.duty);
}
template<class A> void fields(A& a, Note& x) { a(x.sample,x.length,x.midi,x.volume); }
template<class A,class T,class U> void fields(A& a,std::pair<T,U>& x) { a(x.first,x.second); }
template<class A> void fields(A& a,Project& p) {
    a(p.genre,p.preset,p.seed,p.palette.colors,p.background,p.fog,p.ink,p.map,p.visualMap,
      p.tileOverrides,p.materials,p.sprites,p.player,p.actors,p.layers,p.platforms,p.destination,
      p.lootAt,p.loot,p.rules,p.sounds,p.song,p.musicLoop,p.staticColliders,p.playerLayer,p.playerMask,
      p.areaVolumes,p.sceneEffects);
}
template<class T> inline constexpr bool unsignedValue =
    std::is_same_v<T,uint8_t> || std::is_same_v<T,uint32_t>;
template<class Dr> struct Codec {
    Dr& io() { return static_cast<Dr&>(*this); }
    template<class... T> void operator()(T&... x) { (one(x),...); }
    template<class T> void one(T& x) {
        if constexpr (std::is_enum_v<T> || std::is_same_v<T,int>) {
            static_assert(sizeof(int)==4);
            uint32_t raw=std::bit_cast<uint32_t>(static_cast<int>(x));
            io().word(raw);
            if constexpr (Dr::reading) x=static_cast<T>(std::bit_cast<int>(raw));
        } else if constexpr (std::is_same_v<T,bool>) {
            uint8_t raw=x?1:0; io().word(raw);
            if constexpr (Dr::reading) { if(raw>1) std::abort(); x=raw!=0; }
        } else if constexpr (unsignedValue<T>) {
            io().word(x);
        } else if constexpr (std::is_same_v<T,double>) {
            static_assert(sizeof(double)==8);
            uint64_t raw=std::bit_cast<uint64_t>(x); io().word(raw);
            if constexpr (Dr::reading) x=std::bit_cast<double>(raw);
        } else fields(*this,x);
    }
    uint32_t count(size_t size) {
        if (size > 4'194'304) std::abort();
        uint32_t n=static_cast<uint32_t>(size);
        io().word(n);
        if constexpr (Dr::reading) if (n > io().remaining()) std::abort();
        return n;
    }
    void one(std::string& x) {
        const uint32_t n=count(x.size());
        if constexpr (Dr::reading) x.resize(n);
        for(char& c:x) {
            uint8_t ch=static_cast<uint8_t>(c);
            io().word(ch);
            if constexpr (Dr::reading) std::memcpy(&c,&ch,1);
        }
    }
    template<class T, size_t N> void one(std::array<T,N>& x) { for(auto& v:x) one(v); }
    template<class T> void one(std::vector<T>& x) {
        const uint32_t n=count(x.size());
        if constexpr (Dr::reading) x.resize(n);
        for(auto& v:x) one(v);
    }
    template<class K,class V> void one(std::map<K,V>& x) {
        const uint32_t n=count(x.size());
        if constexpr (Dr::reading) {
            for(uint32_t i=0; i<n; ++i) {
                K k{}; V v{}; (*this)(k,v);
                if(!x.emplace(std::move(k),std::move(v)).second) std::abort();
            }
        } else {
            for(auto& [k,v]:x) { K mutableKey=k; (*this)(mutableKey,v); }
        }
    }
};
struct Writer : Codec<Writer> {
    static constexpr bool reading=false;
    std::vector<uint8_t> bytes;
    template<class T> void word(T& word) {
        for(size_t i=0;i<sizeof(T);++i) bytes.push_back(static_cast<uint8_t>(word>>(8*i)));
    }
};
struct Reader : Codec<Reader> {
    static constexpr bool reading=true;
    explicit Reader(std::span<const uint8_t> input): data(input) {}
    std::span<const uint8_t> data;
    size_t head{};
    size_t remaining() const { return data.size()-head; }
    template<class T> void word(T& word) {
        if(sizeof(T)>remaining()) std::abort();
        word=0;
        for(size_t i=0;i<sizeof(T);++i) word |= static_cast<T>(data[head++])<<(8*i);
    }
};
inline constexpr uint32_t snapshotVersion=0x3350464f; // OFP3, private snapshot bundled with its matching runtime
inline Project decode(std::span<const uint8_t> data) {
    Reader r(data);
    uint32_t v{}; r(v);
    if(v!=snapshotVersion) std::abort();
    Project p; r(p);
    if(r.remaining()) std::abort();
    p.palette.build();
    return p;
}
}
