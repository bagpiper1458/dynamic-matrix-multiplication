#include "../../tools/tracked_heap.hpp"
#include "kernels.hpp"
#include "../../tools/vector_allocation_probe.hpp"
#include <iostream>
using namespace reuse_budget;
void emit(const Problem& problem, const Vector& x, const Vector& expected,
          const std::string& kind, const std::string& name, SharingStorage storage, bool iterative) {
    tracked::begin();
    const auto plan = problem.shared(storage);
    const auto coeff_request = tracked::live, prep_peak = tracked::peak, prep_allocs = tracked::allocations;
    tracked::end();
    const auto coeff = plan.retained_payload_bytes();
    if (coeff_request != vector_allocation_request(coeff))
        throw std::runtime_error("coefficient allocation differs from calibrated byte-vector request");
    Vector out(x.size()), work(iterative ? plan.iterative_workspace_bytes() : plan.recursive_workspace_bytes());
    const auto output_request = vector_allocation_request(out.capacity());
    const auto work_request = vector_allocation_request(work.capacity());
    tracked::begin();
    for (int i = 0; i < 16; ++i) {
        if (iterative) evaluate_iterative(plan,x,out,work); else evaluate_recursive(plan,x,out,work);
    }
    const auto allocations = tracked::allocations, extra_peak = tracked::peak;
    tracked::end();
    if (out != expected || allocations || extra_peak)
        throw std::runtime_error("reuse allocation/output invariant failed");
    const auto data = coeff+out.capacity()+work.capacity();
    // plan includes the coefficient Vector object. Do NOT add that object again.
    const auto objects = sizeof(plan)+2*sizeof(Vector);
    std::cout << x.size() << ',' << kind << ',' << name << ',' << coeff << ',' << out.capacity()
              << ',' << work.capacity() << ',' << data << ',' << sizeof(plan) << ',' << 2*sizeof(Vector)
              << ',' << objects << ',' << (2+(work.capacity()!=0)) << ',' << prep_peak << ',' << prep_allocs
              << ',' << allocations << ',' << extra_peak << ',' << coeff_request << ',' << output_request
              << ',' << work_request << ',' << coeff_request+output_request+work_request
              << ',' << coeff_request+output_request+work_request-data << '\n';
}
int main() {
    try {
        std::cout << "N,kind,variant,coefficient_bytes,output_bytes,workspace_bytes,retained_heap_payload_bytes,plan_object_bytes,output_workspace_objects_bytes,total_owner_object_bytes,retained_heap_blocks,prepare_peak_payload_bytes,prepare_allocations,reuse_allocations_16_calls,reuse_extra_peak_bytes,coefficient_requested_bytes,output_requested_bytes,workspace_requested_bytes,steady_requested_bytes,vector_allocator_extra_bytes\n";
        std::mt19937 rng(20261130);
        for (const std::string kind : {"toeplitz","circulant","unit-circulant"}) for (int exponent = 0; exponent <= 10; ++exponent) {
            const auto n = std::size_t(1)<<exponent;
            Problem problem(n,kind,rng);
            Vector x(n), out(n);
            for (auto& b : x) b = static_cast<Byte>(rng()&255);
            const auto expected = problem.brute(x);
            const auto output_request = vector_allocation_request(out.capacity());
            tracked::begin();
            for (int i = 0; i < 16; ++i) evaluate_brute(problem,x,out);
            const auto allocations = tracked::allocations, extra_peak = tracked::peak;
            tracked::end();
            if (out != expected || allocations || extra_peak) throw std::runtime_error("brute reuse invariant failed");
            std::cout << n << ',' << kind << ",brute,0," << out.capacity() << ",0," << out.capacity()
                      << ",0," << sizeof(Vector) << ',' << sizeof(Vector) << ",1,0,0,0,0,0,"
                      << output_request << ",0," << output_request << ',' << output_request-out.capacity() << '\n';
            emit(problem,x,expected,kind,"expanded_iterative",SharingStorage::expanded,true);
            emit(problem,x,expected,kind,"compact_iterative",SharingStorage::compact,true);
            emit(problem,x,expected,kind,"expanded_recursive",SharingStorage::expanded,false);
            emit(problem,x,expected,kind,"compact_recursive",SharingStorage::compact,false);
        }
        std::cerr << "PASS: 165 cases / 2640 reuse calls; zero allocations and zero additional heap payload; sizeof(Vector)="
                  << sizeof(Vector) << "; sizeof(SharedPlan)=" << sizeof(SharedPlan) << '\n';
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
