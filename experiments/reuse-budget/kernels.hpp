#pragma once
#include "../shared-gh/problem.hpp"

namespace reuse_budget {
using namespace shared_gh_experiment;
// Out-of-line calls in a separate translation unit keep the timed work observable
// without checksumming outputs inside the timed region. Build without LTO.
void evaluate_brute(const Problem&, const Vector&, Vector&);
void evaluate_recursive(const SharedPlan&, const Vector&, Vector&, Vector&);
void evaluate_iterative(const SharedPlan&, const Vector&, Vector&, Vector&);
void empty_control(const SharedPlan&, const Vector&, Vector&, Vector&);
}
