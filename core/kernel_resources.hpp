#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <future>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace pixel::kernel {

using ResourceBytes = std::vector<std::uint8_t>;
using ResourceAssets = std::map<std::string, ResourceBytes, std::less<>>;

enum class ResourceStatus {
    Idle, Started, Pending, Applied, Unchanged, Stale, Invalid, LoadFailed, Busy, RevisionLimit
};

struct ResourceResult {
    ResourceStatus status;
    std::uint64_t revision;
};

struct ResourceSnapshot {
    std::uint64_t revision{};
    std::size_t bytes{};
    ResourceAssets assets;

    // The returned pointer is valid for as long as the caller keeps this snapshot.
    [[nodiscard]] const ResourceBytes* find(std::string_view name) const noexcept {
        const auto match = assets.find(name);
        return match == assets.end() ? nullptr : &match->second;
    }
};

// Bounded, in-memory resource snapshots. Revisions are monotonic CAS tokens,
// not cryptographic identities. Bytes remain immutable after publication.
class ResourceStore {
public:
    using Loader = std::function<ResourceAssets()>;
    static constexpr std::size_t MaxAssets = 128;
    static constexpr std::size_t MaxAssetBytes = 2 * 1024 * 1024;
    static constexpr std::size_t MaxTotalBytes = 16 * 1024 * 1024;
    static constexpr std::size_t MaxNameBytes = 160;

    ResourceStore() : current_(std::make_shared<const ResourceSnapshot>()) {}
    ResourceStore(const ResourceStore&) = delete;
    ResourceStore& operator=(const ResourceStore&) = delete;

    [[nodiscard]] std::shared_ptr<const ResourceSnapshot> snapshot() const {
        std::lock_guard lock(mutex_);
        return current_;
    }

    // Resource names are portable logical labels, not filesystem access.
    [[nodiscard]] static bool validName(std::string_view name) noexcept {
        if (name.empty() || name.size() > MaxNameBytes) return false;
        std::size_t depth = 1, length = 0;
        char last = '\0';
        for (const char ch : name) {
            if (ch == '/') {
                if (length == 0 || last == '.' || ++depth > 8) return false;
                length = 0;
                continue;
            }
            const bool alpha = (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z');
            const bool digit = ch >= '0' && ch <= '9';
            if (!(alpha || digit || ch == '-' || ch == '_' || (ch == '.' && length > 0)) ||
                ++length > 64) return false;
            last = ch;
        }
        return length > 0 && last != '.';
    }

    [[nodiscard]] ResourceResult replace(std::uint64_t expected, ResourceAssets assets) {
        std::lock_guard lock(mutex_);
        if (expected != current_->revision) return result(ResourceStatus::Stale);
        try {
            const auto staged = prepare(std::move(assets));
            return staged ? publish(staged) : result(ResourceStatus::Invalid);
        } catch (...) {
            return result(ResourceStatus::LoadFailed);
        }
    }

    // One explicit staged operation per store. The callback runs outside
    // the store lock; bind trusted, bounded I/O in the caller. The store
    // does not open files or limit memory allocated inside a callback.
    // Loaders must finish cooperatively; future destruction can join them.
    [[nodiscard]] ResourceResult loadAsync(std::uint64_t expected, Loader loader) {
        std::lock_guard lock(mutex_);
        if (expected != current_->revision) return result(ResourceStatus::Stale);
        if (pending_) return result(ResourceStatus::Busy);
        if (!loader) return result(ResourceStatus::Invalid);
        try {
            auto job = std::make_shared<Job>();
            job->expected = expected;
            job->future = std::async(std::launch::async, [loader = std::move(loader)]() {
                try {
                    auto staged = prepare(loader());
                    return Stage{staged ? ResourceStatus::Started : ResourceStatus::Invalid,
                                 std::move(staged)};
                } catch (...) {
                    return Stage{ResourceStatus::LoadFailed, {}};
                }
            }).share();
            pending_ = std::move(job);
            return result(ResourceStatus::Started);
        } catch (...) {
            return result(ResourceStatus::LoadFailed);
        }
    }

    // Poll or explicitly wait, then commit with an exact expected revision.
    // Never wait for a user-supplied loader while holding the store lock.
    [[nodiscard]] ResourceResult finish(bool wait = false) {
        std::shared_ptr<Job> job;
        {
            std::lock_guard lock(mutex_);
            job = pending_;
            if (!job) return result(ResourceStatus::Idle);
            if (!wait && job->future.wait_for(std::chrono::seconds(0)) != std::future_status::ready)
                return result(ResourceStatus::Pending);
        }
        Stage stage{ResourceStatus::LoadFailed, {}};
        try {
            stage = job->future.get();
        } catch (...) {
            // A system future failure is still fail-closed, not a publication.
        }
        std::lock_guard lock(mutex_);
        if (pending_ != job) return result(ResourceStatus::Idle);
        pending_.reset();
        if (job->expected != current_->revision) return result(ResourceStatus::Stale);
        return stage.snapshot ? publish(stage.snapshot) : result(stage.status);
    }

private:
    struct Stage {
        ResourceStatus status;
        std::shared_ptr<ResourceSnapshot> snapshot;
    };
    struct Job {
        std::uint64_t expected{};
        std::shared_future<Stage> future;
    };

    mutable std::mutex mutex_;
    std::shared_ptr<const ResourceSnapshot> current_;
    std::shared_ptr<Job> pending_;

    [[nodiscard]] ResourceResult result(ResourceStatus status) const noexcept {
        return {status, current_->revision};
    }

    [[nodiscard]] static std::shared_ptr<ResourceSnapshot> prepare(ResourceAssets assets) {
        if (assets.size() > MaxAssets) return {};
        std::size_t total = 0;
        for (const auto& [name, bytes] : assets) {
            if (!validName(name) || bytes.size() > MaxAssetBytes || bytes.size() > MaxTotalBytes - total)
                return {};
            total += bytes.size();
        }
        return std::make_shared<ResourceSnapshot>(ResourceSnapshot{0, total, std::move(assets)});
    }

    [[nodiscard]] ResourceResult publish(const std::shared_ptr<ResourceSnapshot>& stage) {
        if (current_->assets == stage->assets) return result(ResourceStatus::Unchanged);
        if (current_->revision == std::numeric_limits<std::uint64_t>::max())
            return result(ResourceStatus::RevisionLimit);
        stage->revision = current_->revision + 1;
        current_ = stage;
        return result(ResourceStatus::Applied);
    }
};

} // namespace pixel::kernel
