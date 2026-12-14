#include "core/kernel_resources.hpp"
#include <cassert>
#include <future>
#include <stdexcept>

using namespace pixel::kernel;

int main() {
    ResourceStore resources;
    assert(resources.snapshot()->revision == 0);
    assert(resources.finish().status == ResourceStatus::Idle);
    const ResourceAssets original{{"project/hero.rgba", {0, 1, 2, 255}}};
    assert(resources.replace(0, original).status == ResourceStatus::Applied);
    const auto old = resources.snapshot();
    assert(old->revision == 1 && old->bytes == 4 && old->find("absent") == nullptr);
    assert(resources.replace(1, original).status == ResourceStatus::Unchanged);
    assert(resources.replace(0, original).status == ResourceStatus::Stale);
    for (const auto* bad : {"../secret", "asset//invalid", "/root", "safe/.hidden",
                            "safe/..", "safe/item.", "web://asset", "a\\b"}) {
        assert(resources.replace(1, ResourceAssets{{bad, {1}}}).status == ResourceStatus::Invalid);
        assert(resources.snapshot() == old);
    }
    assert(resources.replace(1, {{"huge", ResourceBytes(ResourceStore::MaxAssetBytes + 1)}}).status ==
           ResourceStatus::Invalid);
    std::promise<void> release;
    const auto gate = release.get_future().share();
    assert(resources.loadAsync(1, [gate] {
        gate.wait();
        return ResourceAssets{{"project/hero.rgba", {20, 30, 40, 255}}};
    }).status == ResourceStatus::Started);
    assert(resources.finish().status == ResourceStatus::Pending);
    assert(resources.loadAsync(1, [] { return ResourceAssets{}; }).status == ResourceStatus::Busy);
    assert(resources.snapshot() == old);
    release.set_value();
    assert(resources.finish(true).status == ResourceStatus::Applied);
    const auto revised = resources.snapshot();
    assert(revised->revision == 2 && revised->find("project/hero.rgba")->at(0) == 20);
    assert(old->find("project/hero.rgba")->at(0) == 0); // Readers keep immutable old snapshots.

    assert(resources.loadAsync(2, []() -> ResourceAssets {
        throw std::runtime_error("fixture read failure");
    }).status == ResourceStatus::Started);
    assert(resources.finish(true).status == ResourceStatus::LoadFailed);
    assert(resources.snapshot() == revised);

    assert(resources.loadAsync(2, [] { return ResourceAssets{{"invalid/../asset", {1}}}; }).status ==
           ResourceStatus::Started);
    assert(resources.finish(true).status == ResourceStatus::Invalid);
    assert(resources.snapshot() == revised);

    assert(resources.loadAsync(2, [] { return ResourceAssets{{"module/prepared", {18}}}; }).status ==
           ResourceStatus::Started);
    assert(resources.replace(2, {{"module/latest", {99}}}).status == ResourceStatus::Applied);
    assert(resources.finish(true).status == ResourceStatus::Stale);
    assert(resources.snapshot()->revision == 3 &&
           resources.snapshot()->find("module/latest")->at(0) == 99);
}
