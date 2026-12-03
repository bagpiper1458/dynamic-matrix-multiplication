#include "../../tools/tracked_heap.hpp"
#include "problem.hpp"
#include "../../tools/vector_allocation_probe.hpp"
#include <iostream>
using namespace shared_gh_experiment;
template<class Factory>
void report(Factory factory, const Vector& x, const Vector& truth, const std::string& kind,
            const std::string& variant, bool iterative) {
    tracked::begin(); auto plan = factory();
    const auto retained_request = tracked::live, prepare_peak = tracked::peak; tracked::end();
    const auto retained = plan.retained_payload_bytes();
    if (retained_request != vector_allocation_request(retained))
        throw std::runtime_error("coefficient allocation calibration failed");
    Counts counts;
    tracked::begin(); auto result = iterative ? plan.iterative(x,&counts) : plan.recursive(x,&counts);
    const auto extra = tracked::peak; tracked::end();
    tracked::begin(); auto cold = iterative ? factory().iterative(x) : factory().recursive(x);
    const auto cold_peak = tracked::peak; tracked::end();
    Vector out(x.size()), work(iterative ? plan.iterative_workspace_bytes() : plan.recursive_workspace_bytes());
    const auto extra_payload = out.capacity()+work.capacity();
    const auto extra_request = vector_allocation_request(out.capacity())+vector_allocation_request(work.capacity());
    tracked::begin();
    if (iterative) plan.iterative_into(x,out,work); else plan.recursive_into(x,out,work);
    const auto allocations = tracked::allocations; tracked::end();
    if (out != truth || result != truth || cold != truth || allocations ||
        retained != plan.coefficients().size() || extra != extra_request ||
        cold_peak != std::max(prepare_peak,retained_request+extra)) throw std::runtime_error("memory/result invariant failed");
    std::cout << x.size() << ',' << kind << ',' << variant << ',' << retained << ',' << prepare_peak << ','
              << extra_payload << ',' << retained+extra_payload << ',' << cold_peak << ',' << allocations << ','
              << plan.preparation_additions() << ',' << counts.multiplications << ',' << counts.additions << ','
              << counts.identity_copies << ',' << sizeof(plan) << ',' << retained_request << ',' << extra
              << ',' << retained_request+extra << ',' << retained_request+extra-retained-extra_payload << '\n';
}
int main() {
    try {
        std::cout << "N,kind,variant,coefficient_bytes,prepare_peak_bytes,apply_extra_bytes,steady_heap_bytes,cold_peak_bytes,reuse_allocations,prepare_xors,multiplications,vector_xors,identity_copies,plan_object_bytes,coefficient_requested_bytes,apply_requested_bytes,steady_requested_bytes,vector_allocator_extra_bytes\n";
        std::mt19937 rng(20261121);
        for (const std::string kind : {"toeplitz","circulant","unit-circulant"}) for (int exponent = 0; exponent <= 10; ++exponent) {
            const auto n = std::size_t(1)<<exponent;
            Problem problem(n,kind,rng); Vector x(n), out(n);
            const auto output_request = vector_allocation_request(out.capacity());
            for (auto& value : x) value = static_cast<Byte>(rng()&255);
            tracked::begin(); auto truth = problem.brute(x); const auto peak = tracked::peak; tracked::end();
            tracked::begin(); problem.brute_into(x,out); const auto allocations = tracked::allocations; tracked::end();
            if (peak != output_request || allocations || out != truth) throw std::runtime_error("brute profiler invariant failed");
            std::cout << n << ',' << kind << ",brute,0,0," << out.capacity() << ',' << out.capacity() << ',' << peak << ',' << allocations
                      << ",0," << n*n << ',' << n*(n-1) << ",0,0,0," << peak << ',' << peak << ',' << peak-out.capacity() << '\n';
            for (bool iterative : {false,true}) {
                const std::string evaluator = iterative ? "_iterative" : "_recursive";
                report([&]{ return problem.packed(); },x,truth,kind,"packed"+evaluator,iterative);
                report([&]{ return problem.shared(SharingStorage::expanded); },x,truth,kind,"expanded"+evaluator,iterative);
                report([&]{ return problem.shared(SharingStorage::compact); },x,truth,kind,"compact"+evaluator,iterative);
            }
        }
        std::cerr << "PASS: 231 memory cases; retained/extra/cold peak invariants; all reuse paths allocate zero times\n";
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
