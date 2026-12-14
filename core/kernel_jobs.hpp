#pragma once

#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <functional>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <thread>
#include <utility>
#include <variant>
#include <vector>

namespace pixel::kernel {

// A staged message is typed data. Only the owner draining completions decides
// when to publish events or apply commands; finishes on workers are not effects.
template<class Event, class Command>
using JobMessage = std::variant<Event, Command>;

template<class Event, class Command, std::size_t Limit = 32>
class StagedBatch {
    static_assert(Limit > 0 && Limit <= 256);
public:
    using Message = JobMessage<Event, Command>;

    void emit(Event event) {
        check();
        messages_.emplace_back(std::in_place_index<0>, std::move(event));
    }

    void command(Command command) {
        check();
        messages_.emplace_back(std::in_place_index<1>, std::move(command));
    }

    const std::vector<Message>& messages() const noexcept { return messages_; }

private:
    std::vector<Message> messages_;
    void check() const {
        if (messages_.size() == Limit) throw std::length_error("Kernel staged message limit reached.");
    }
};

template<class T>
class OrderedJobs {
public:
    using Ticket = std::uint64_t;
    using Work = std::function<T()>;

    struct Completion {
        Ticket ticket;
        std::unique_ptr<T> value;
        std::exception_ptr error;
        bool cancelled;
    };

    static constexpr std::size_t maxWorkers = 8;
    static constexpr std::size_t maxCapacity = 256;

    explicit OrderedJobs(std::size_t workers = 2, std::size_t capacity = 32)
        : capacity_(capacity) {
        if (workers == 0 || workers > maxWorkers || capacity == 0 || capacity > maxCapacity)
            throw std::invalid_argument("Invalid kernel job limits.");
        threads_.reserve(workers);
        try {
            for (std::size_t i = 0; i < workers; ++i)
                threads_.emplace_back([this] { worker(); });
        } catch (...) {
            close();
            for (auto& thread : threads_) thread.join();
            throw;
        }
    }

    OrderedJobs(const OrderedJobs&) = delete;
    OrderedJobs& operator=(const OrderedJobs&) = delete;
    OrderedJobs(OrderedJobs&&) = delete;
    OrderedJobs& operator=(OrderedJobs&&) = delete;

    // Running jobs are cooperative, never interrupted. Destruction by the
    // owner waits for them and drains queued work unless it was cancelled.
    ~OrderedJobs() {
        close();
        for (auto& thread : threads_) thread.join();
    }

    Ticket submit(Work work) {
        if (!work) throw std::invalid_argument("A kernel job requires callable work.");
        Ticket ticket;
        {
            std::lock_guard lock(mutex_);
            if (!open_) throw std::runtime_error("Kernel job queue is closed.");
            // Completed but unapplied results still occupy capacity.
            if (slots_.size() == capacity_)
                throw std::runtime_error("Kernel job queue capacity reached.");
            if (nextTicket_ == std::numeric_limits<Ticket>::max())
                throw std::overflow_error("Kernel job ticket space exhausted.");
            ticket = nextTicket_;
            slots_.try_emplace(ticket, std::move(work));
            ++nextTicket_;
        }
        pending_.notify_one();
        return ticket;
    }

    // Cancellation has a completion at the original ticket position. It
    // cannot discard a running job or change the order of later messages.
    bool cancel(Ticket ticket) {
        Work discarded;
        {
            std::lock_guard lock(mutex_);
            const auto item = slots_.find(ticket);
            if (item == slots_.end() || item->second.state != State::queued) return false;
            discarded = std::move(item->second.work);
            item->second.state = State::cancelled;
        }
        completed_.notify_all();
        return true;
    }

    // Stop accepting work. Existing tickets can still be drained by next().
    void close() {
        {
            std::lock_guard lock(mutex_);
            open_ = false;
        }
        pending_.notify_all();
        completed_.notify_all();
    }

    // Single owner consumes completions to apply them in order. An empty
    // optional means closed and fully drained; an open empty queue may wait.
    std::optional<Completion> next() {
        if (executing_ == this)
            throw std::logic_error("A worker cannot await its own ordered queue.");
        std::unique_lock lock(mutex_);
        completed_.wait(lock, [this] { return frontReady() || (!open_ && slots_.empty()); });
        if (slots_.empty()) return std::nullopt;
        return takeFront();
    }

    std::optional<Completion> try_next() {
        if (executing_ == this)
            throw std::logic_error("A worker cannot consume its own ordered queue.");
        std::lock_guard lock(mutex_);
        if (!frontReady()) return std::nullopt;
        return takeFront();
    }

private:
    enum class State { queued, running, complete, cancelled };

    struct Entry {
        explicit Entry(Work work_) noexcept : work(std::move(work_)) {}
        Work work;
        std::unique_ptr<T> value;
        std::exception_ptr error;
        State state = State::queued;
    };

    using Slots = std::map<Ticket, Entry>;
    static inline thread_local const OrderedJobs* executing_ = nullptr;
    const std::size_t capacity_;
    std::mutex mutex_;
    std::condition_variable pending_, completed_;
    Slots slots_;
    Ticket nextTicket_ = 1;
    bool open_ = true;
    std::vector<std::thread> threads_;

    typename Slots::iterator queued() {
        auto it = slots_.begin();
        while (it != slots_.end() && it->second.state != State::queued) ++it;
        return it;
    }

    bool frontReady() const {
        if (slots_.empty()) return false;
        const State s = slots_.begin()->second.state;
        return s == State::complete || s == State::cancelled;
    }

    Completion takeFront() {
        const auto it = slots_.begin();
        Entry& e = it->second;
        Completion out{it->first, std::move(e.value), std::move(e.error), e.state == State::cancelled};
        slots_.erase(it);
        if (!open_ && slots_.empty()) completed_.notify_all();
        return out;
    }

    void worker() {
        for (;;) {
            Work work;
            Entry* e;
            {
                std::unique_lock lock(mutex_);
                pending_.wait(lock, [this] { return !open_ || queued() != slots_.end(); });
                const auto it = queued();
                if (it == slots_.end()) return;
                e = &it->second;
                e->state = State::running;
                work = std::move(e->work);
            }
            std::unique_ptr<T> value;
            std::exception_ptr error;
            const auto* previous = executing_;
            executing_ = this;
            try {
                value = std::make_unique<T>(work());
            } catch (...) {
                error = std::current_exception();
            }
            work = {}; // Release captures outside the lock and before publishing.
            executing_ = previous;
            {
                std::lock_guard lock(mutex_);
                // Running entries cannot be erased or cancelled by the owner.
                e->value = std::move(value);
                e->error = std::move(error);
                e->state = State::complete;
            }
            completed_.notify_all();
        }
    }
};

} // namespace pixel::kernel
