#pragma once
#include "parsers/data.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <limits>
#include <stdexcept>
#include <utility>
#include <vector>

namespace pixel::profile {

#if defined(__wasm__)
// Web replay does not provide WASI clocks or profiler file output. Keep its
// instrumentation call sites identical without introducing runtime imports.
struct Capture {
    explicit Capture(bool) noexcept {}
    void tick(int) noexcept {}
    void write(const std::filesystem::path&) noexcept {}
};
inline void setTick(int) noexcept {}
struct Span {
    explicit Span(const char*) noexcept {}
};
#else

struct Event {
    const char* phase;
    int tick;
    std::uint64_t startNs,durationNs;
};

struct Capture;
inline thread_local Capture* current=nullptr;

struct Capture {
    // Envelope for 3,600 ticks × 18 sites plus startup/export phases.
    static constexpr std::size_t capacity=3600*18+32;
    std::vector<Event> events;

    explicit Capture(bool enabled):previous_(current),enabled_(enabled) {
        if(enabled_) {
            events.reserve(capacity);
            origin_=Clock::now();
        }
        current=enabled_?this:nullptr;
    }
    Capture(const Capture&)=delete;
    Capture& operator=(const Capture&)=delete;
    ~Capture(){current=previous_;}

    void tick(int tick) noexcept { if(enabled_)tick_=tick; }

    // The caller passes a path to the new profile.json file. Never truncate
    // a previous run or a manually created artifact.
    void write(const std::filesystem::path& path) {
        if(!enabled_)return;
        std::stable_sort(events.begin(),events.end(),[](const Event& a,const Event& b){
            if(a.startNs!=b.startNs)return a.startNs<b.startNs;
            return a.durationNs>b.durationNs;
        });
        Json rows=Json::array();
        for(const auto& e:events)
            rows.push_back({{"phase",e.phase},{"tick",e.tick},{"start_ns",e.startNs},
                            {"duration_ns",e.durationNs},{"thread","main"}});
        const auto bytes=Json{{"schema","mossrail.runtime-profile/v1"},{"events",std::move(rows)},
                              {"dropped",dropped_}}.dump()+"\n";
        const auto destination=path.string();
        auto* file=std::fopen(destination.c_str(),"wbx");
        if(!file)throw std::runtime_error("MR_RUNTIME_PROFILE_OUTPUT: cannot create a new profile file");
        const bool wrote=std::fwrite(bytes.data(),1,bytes.size(),file)==bytes.size();
        const bool closed=std::fclose(file)==0;
        if(!wrote||!closed)throw std::runtime_error("MR_RUNTIME_PROFILE_OUTPUT: cannot complete profile file");
    }

private:
    friend struct Span;
    using Clock=std::chrono::steady_clock;
    Capture* previous_;
    bool enabled_;
    Clock::time_point origin_{};
    int tick_=-1;
    std::uint64_t dropped_=0;

    std::uint64_t now() const noexcept {
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-origin_).count();
        return ns>0?static_cast<std::uint64_t>(ns):0;
    }

    void finish(const char* phase,int tick,std::uint64_t start) noexcept {
        if(events.size()>=capacity) {
            if(dropped_!=std::numeric_limits<std::uint64_t>::max())++dropped_;
            return;
        }
        const auto end=now();
        // Capacity is reserved when capture starts; Span teardown allocates nothing.
        events.push_back({phase,tick,start,end>=start?end-start:0});
    }
};

inline void setTick(int tick) noexcept { if(current)current->tick(tick); }

struct Span {
    // phase must be a stable, instrumented (typically literal) site name.
    explicit Span(const char* phase) noexcept:owner_(current),phase_(phase) {
        if(owner_) {
            tick_=owner_->tick_;
            start_=owner_->now();
        }
    }
    Span(const Span&)=delete;
    Span& operator=(const Span&)=delete;
    ~Span() noexcept { if(owner_)owner_->finish(phase_,tick_,start_); }
private:
    Capture* owner_;
    const char* phase_;
    int tick_=-1;
    std::uint64_t start_=0;
};

#endif

}
