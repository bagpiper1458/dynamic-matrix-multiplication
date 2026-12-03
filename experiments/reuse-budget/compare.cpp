#include "kernels.hpp"
#include <array>
#include <chrono>
#include <iomanip>
#include <iostream>

using namespace reuse_budget;
using Clock = std::chrono::steady_clock;
volatile std::uint64_t checksum_sink = 0;
constexpr std::array<const char*,6> names{{"brute","expanded_iterative","compact_iterative",
    "expanded_recursive","compact_recursive","empty_control"}};
void consume(const Vector& out) {
    std::uint64_t sum = 0;
    for (Byte b : out) sum += b;
    checksum_sink = sum;
}
struct Fixture {
    Problem problem;
    SharedPlan expanded, compact;
    std::array<Vector,16> inputs, expected;
    Vector out, recursive_work, iterative_work;
    Fixture(std::size_t n, const std::string& kind, std::mt19937& rng)
        : problem(n,kind,rng), expanded(problem.shared(SharingStorage::expanded)),
          compact(problem.shared(SharingStorage::compact)), out(n),
          recursive_work(expanded.recursive_workspace_bytes()), iterative_work(expanded.iterative_workspace_bytes()) {
        for (std::size_t k = 0; k < inputs.size(); ++k) {
            inputs[k].resize(n);
            for (auto& b : inputs[k]) b = static_cast<Byte>(rng()&255);
            expected[k] = problem.brute(inputs[k]);
        }
    }
    template<int Phase> void call(std::size_t k) {
        const auto& x = inputs[k&15];
        if constexpr (Phase == 0) evaluate_brute(problem,x,out);
        else if constexpr (Phase == 1) evaluate_iterative(expanded,x,out,iterative_work);
        else if constexpr (Phase == 2) evaluate_iterative(compact,x,out,iterative_work);
        else if constexpr (Phase == 3) evaluate_recursive(expanded,x,out,recursive_work);
        else if constexpr (Phase == 4) evaluate_recursive(compact,x,out,recursive_work);
        else empty_control(expanded,x,out,iterative_work);
    }
    template<int Phase> double batch(std::size_t iterations) {
        const auto start = Clock::now();
        for (std::size_t i = 0; i < iterations; ++i) call<Phase>(i);
        const auto end = Clock::now();
        // Validation and checksum are AFTER the timer. The separately compiled
        // evaluators cannot be elided by this translation unit (no LTO).
        if constexpr (Phase != 5)
            if (out != expected[(iterations-1)&15]) throw std::runtime_error("post-timing output mismatch");
        consume(out);
        return std::chrono::duration<double,std::nano>(end-start).count()/iterations;
    }
    template<int Phase> void verify() {
        for (std::size_t k = 0; k < inputs.size(); ++k) {
            call<Phase>(k);
            if (out != expected[k]) throw std::runtime_error("pre-timing output mismatch");
        }
    }
};
using Batch = double(Fixture::*)(std::size_t);
constexpr std::array<Batch,6> batches{{&Fixture::batch<0>,&Fixture::batch<1>,&Fixture::batch<2>,
    &Fixture::batch<3>,&Fixture::batch<4>,&Fixture::batch<5>}};
int main(int argc, char** argv) {
    try {
        const std::string kind = argc > 1 ? argv[1] : "circulant";
        const int repeats = argc > 2 ? std::stoi(argv[2]) : 11;
        if (argc > 3 || repeats < 3 || (kind != "circulant" && kind != "toeplitz" && kind != "unit-circulant"))
            throw std::invalid_argument("usage: reuse_compare [kind] [repeats >= 3]");
        std::mt19937 data_rng(20261130), order_rng(20261130);
        std::cout << "N,kind,repeat,variant,iterations,ns_per_call\n" << std::fixed << std::setprecision(6);
        for (int exponent = 0; exponent <= 10; ++exponent) {
            Fixture f(std::size_t(1)<<exponent,kind,data_rng);
            f.verify<0>(); f.verify<1>(); f.verify<2>(); f.verify<3>(); f.verify<4>();
            std::array<std::size_t,6> iterations{};
            std::array<int,6> order{{0,1,2,3,4,5}};
            for (int phase : order) {
                // All batches cover complete cycles of the same 16 vectors.
                // Calibration is discarded; the count stays fixed thereafter.
                auto count = std::size_t(128);
                while ((f.*batches[phase])(count)*count < 5000000.0 && count < 262144) count *= 2;
                iterations[phase] = count;
            }
            for (int repeat = 0; repeat < repeats; ++repeat) {
                std::shuffle(order.begin(),order.end(),order_rng);
                for (int phase : order) {
                    const auto ns = (f.*batches[phase])(iterations[phase]);
                    std::cout << f.out.size() << ',' << kind << ',' << repeat << ',' << names[phase]
                              << ',' << iterations[phase] << ',' << ns << '\n';
                }
            }
        }
        std::cerr << "PASS: all 880 pre-timing outputs and all timed-batch final outputs; compiler="
#if defined(__clang__)
                  << __clang_version__
#elif defined(__GNUC__)
                  << __VERSION__
#else
                  << "see build metadata"
#endif
                  << "; seed=20261130; 16 rotating vectors; checksum outside timer; public API validation included\n";
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
