#include "problem.hpp"
#include <array>
#include <chrono>
#include <iomanip>
#include <iostream>
#if defined(_MSC_VER) && !defined(__clang__)
#include <intrin.h>
#endif
using namespace shared_gh_experiment;
volatile std::uint64_t sink = 0;
const void* volatile escaped = nullptr;
void escape(const void* pointer) {
#if defined(__clang__) || defined(__GNUC__)
    asm volatile("" : : "g"(pointer) : "memory");
#else
    escaped = pointer;
    _ReadWriteBarrier();
#endif
}
void consume(const Vector& values) { std::uint64_t sum = 0; for (Byte x : values) sum += x; sink = sum; }
int integer(const char* value) {
    std::size_t used; const int result = std::stoi(value,&used);
    if (used != std::string(value).size()) throw std::invalid_argument("invalid integer");
    return result;
}
int main(int argc, char** argv) {
    try {
        const int maximum = argc > 1 ? integer(argv[1]) : 10;
        const int repeats = argc > 2 ? integer(argv[2]) : 9;
        const int iterations = argc > 3 ? integer(argv[3]) : 64;
        const std::string kind = argc > 4 ? argv[4] : "circulant";
        if (argc > 5 || maximum < 0 || maximum > 10 || repeats < 1 || iterations < 1 ||
            (kind != "toeplitz" && kind != "circulant" && kind != "unit-circulant"))
            throw std::invalid_argument("usage: shared_gh_compare [max_exponent 0..10] [repeats>0] [iterations>0] [kind]");
#if defined(__clang__)
        std::cerr << "compiler=Clang " << __clang_version__ << '\n';
#elif defined(__GNUC__)
        std::cerr << "compiler=GCC " << __VERSION__ << '\n';
#elif defined(_MSC_VER)
        std::cerr << "compiler=MSVC " << _MSC_VER << '\n';
#endif
        std::cerr << "seed=20261121 repeats=" << repeats << " iterations=" << iterations
                  << " vectors_per_size=16 warmup_calls_per_phase=3 units=ms_per_call counters=disabled preparation=iterative_for_all field_kernel=gf_mul_0x11B\n";
        const std::array<const char*,23> names{{
            "brute_apply","brute_reuse","packed_prepare","expanded_prepare","compact_prepare",
            "packed_recursive_apply","packed_recursive_reuse","packed_recursive_cold",
            "packed_iterative_apply","packed_iterative_reuse","packed_iterative_cold",
            "expanded_recursive_apply","expanded_recursive_reuse","expanded_recursive_cold",
            "expanded_iterative_apply","expanded_iterative_reuse","expanded_iterative_cold",
            "compact_recursive_apply","compact_recursive_reuse","compact_recursive_cold",
            "compact_iterative_apply","compact_iterative_reuse","compact_iterative_cold"}};
        std::mt19937 rng(20261121);
        std::cout << "exponent,N,kind,repeat,phase,ms_per_call\n" << std::fixed << std::setprecision(9);
        for (int exponent = 0; exponent <= maximum; ++exponent) {
            const auto n = std::size_t(1)<<exponent;
            Problem problem(n,kind,rng);
            std::array<Vector,16> inputs;
            for (auto& x : inputs) { x.resize(n); for (auto& value : x) value = static_cast<Byte>(rng()&255); }
            const auto packed = problem.packed();
            const auto expanded = problem.shared(SharingStorage::expanded);
            const auto compact = problem.shared(SharingStorage::compact);
            Vector out(n), rw(packed.recursive_workspace_bytes()), iw(packed.iterative_workspace_bytes());
            if (packed.coefficients() != expanded.coefficients()) throw std::runtime_error("expanded coefficient mismatch before timing");
            for (const auto& x : inputs) {
                const auto expected = problem.brute(x);
                auto check = [&](const auto& plan) {
                    if (plan.recursive(x) != expected || plan.iterative(x) != expected) throw std::runtime_error("allocating result mismatch before timing");
                    plan.recursive_into(x,out,rw); if (out != expected) throw std::runtime_error("recursive reuse mismatch before timing");
                    plan.iterative_into(x,out,iw); if (out != expected) throw std::runtime_error("iterative reuse mismatch before timing");
                };
                check(packed); check(expanded); check(compact);
                problem.brute_into(x,out); if (out != expected) throw std::runtime_error("brute mismatch before timing");
            }
            auto run = [&](int phase, std::size_t index) {
                const auto& x = inputs[index%inputs.size()];
                switch (phase) {
                case 0: consume(problem.brute(x)); break;
                case 1: problem.brute_into(x,out); consume(out); break;
                case 2: { auto p = problem.packed(); escape(&p); break; }
                case 3: { auto p = problem.shared(SharingStorage::expanded); escape(&p); break; }
                case 4: { auto p = problem.shared(SharingStorage::compact); escape(&p); break; }
                case 5: consume(packed.recursive(x)); break;
                case 6: packed.recursive_into(x,out,rw); consume(out); break;
                case 7: consume(problem.packed().recursive(x)); break;
                case 8: consume(packed.iterative(x)); break;
                case 9: packed.iterative_into(x,out,iw); consume(out); break;
                case 10: consume(problem.packed().iterative(x)); break;
                case 11: consume(expanded.recursive(x)); break;
                case 12: expanded.recursive_into(x,out,rw); consume(out); break;
                case 13: consume(problem.shared(SharingStorage::expanded).recursive(x)); break;
                case 14: consume(expanded.iterative(x)); break;
                case 15: expanded.iterative_into(x,out,iw); consume(out); break;
                case 16: consume(problem.shared(SharingStorage::expanded).iterative(x)); break;
                case 17: consume(compact.recursive(x)); break;
                case 18: compact.recursive_into(x,out,rw); consume(out); break;
                case 19: consume(problem.shared(SharingStorage::compact).recursive(x)); break;
                case 20: consume(compact.iterative(x)); break;
                case 21: compact.iterative_into(x,out,iw); consume(out); break;
                case 22: consume(problem.shared(SharingStorage::compact).iterative(x)); break;
                }
            };
            std::array<int,23> order{};
            for (int i = 0; i < 23; ++i) { order[i] = i; for (int warm = 0; warm < 3; ++warm) run(i,warm); }
            for (int repeat = 0; repeat < repeats; ++repeat) {
                std::shuffle(order.begin(),order.end(),rng);
                for (int phase : order) {
                    const auto start = std::chrono::steady_clock::now();
                    for (int i = 0; i < iterations; ++i) run(phase,static_cast<std::size_t>(repeat)*iterations+i);
                    const double ms = std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count()/iterations;
                    std::cout << exponent << ',' << n << ',' << kind << ',' << repeat << ',' << names[phase] << ',' << ms << '\n';
                }
            }
        }
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
