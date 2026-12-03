#include "kernels.hpp"
#if defined(_MSC_VER) && !defined(__clang__)
#include <intrin.h>
#endif
namespace reuse_budget {
void evaluate_brute(const Problem& problem, const Vector& x, Vector& out) {
    problem.brute_into(x,out);
}
void evaluate_recursive(const SharedPlan& plan, const Vector& x, Vector& out, Vector& work) {
    plan.recursive_into(x,out,work);
}
void evaluate_iterative(const SharedPlan& plan, const Vector& x, Vector& out, Vector& work) {
    plan.iterative_into(x,out,work);
}
void empty_control(const SharedPlan& plan, const Vector& x, Vector& out, Vector& work) {
#if defined(__clang__) || defined(__GNUC__)
    asm volatile("" : : "g"(&plan), "g"(&x), "g"(&out), "g"(&work) : "memory");
#else
    (void)plan; (void)x; (void)out; (void)work;
    _ReadWriteBarrier();
#endif
}
}
