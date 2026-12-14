#include "core/kernel_jobs.hpp"
#include <cassert>
#include <future>
#include <stdexcept>
using pixel::kernel::OrderedJobs;
using pixel::kernel::StagedBatch;

int main() {
    {
        std::promise<void> gate,fast;
        auto firstGate=gate.get_future().share();
        auto fastDone=fast.get_future();
        using Batch=StagedBatch<int,bool>;
        OrderedJobs<Batch> jobs(2,4);
        auto first=jobs.submit([firstGate]{firstGate.wait();Batch b;b.emit(12);b.command(true);return b;});
        auto second=jobs.submit([&fast]{Batch b;b.emit(21);b.command(false);fast.set_value();return b;});
        fastDone.get();
        assert(!jobs.try_next());
        gate.set_value();
        jobs.close();
        auto a=jobs.next(),b=jobs.next();
        assert(a&&b&&a->ticket==first&&b->ticket==second&&!a->cancelled&&!b->cancelled&&a->value&&b->value);
        assert(std::get<0>(a->value->messages().at(0))==12);
        assert(std::get<1>(a->value->messages().at(1)));
        assert(!std::get<1>(b->value->messages().at(1))&&!jobs.next());
    }
    {
        std::promise<void> gate,started;
        auto gateFuture=gate.get_future().share();
        auto startedFuture=started.get_future();
        OrderedJobs<int> jobs(1,3);
        jobs.submit([gateFuture,&started]{started.set_value();gateFuture.wait();return 1;});
        startedFuture.get();
        const auto cancelled=jobs.submit([]{return 2;});
        jobs.submit([]()->int{throw std::runtime_error("typed worker error");});
        assert(jobs.cancel(cancelled));
        bool full=false;
        try{jobs.submit([]{return 5;});}catch(const std::exception&){full=true;}
        assert(full);
        jobs.close();gate.set_value();
        auto first=jobs.next(),second=jobs.next(),third=jobs.next();
        assert(first&&*first->value==1);
        assert(second&&second->ticket==cancelled&&second->cancelled&&!second->value);
        assert(third&&third->error&&!third->value&&!jobs.next());
    }
}
