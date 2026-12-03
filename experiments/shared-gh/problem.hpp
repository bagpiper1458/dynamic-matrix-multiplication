#pragma once
#include "shared_matrix.hpp"
#include <random>
#include <string>
namespace shared_gh_experiment {
using namespace dynamic_matrix;
struct Problem {
    Vector column, row;
    bool circular, unit;
    Problem(std::size_t n, const std::string& kind, std::mt19937& rng)
        : column(n), row(n), circular(kind != "toeplitz"), unit(kind == "unit-circulant") {
        for (auto& a : column) a = static_cast<Byte>(rng()&255);
        for (auto& a : row) a = static_cast<Byte>(rng()&255);
        if (unit) { Byte sum = 1; for (std::size_t i = 0; i+1 < n; ++i) sum ^= column[i]; column.back() = sum; }
        row[0] = column[0];
    }
    PackedPlan packed() const {
        return circular ? PackedPlan::circulant(column,unit,Preparation::iterative) :
                          PackedPlan::toeplitz(column,row,Preparation::iterative);
    }
    SharedPlan shared(SharingStorage mode) const {
        return circular ? SharedPlan::circulant(column,unit,mode) : SharedPlan::toeplitz(column,row,mode);
    }
    Vector brute(const Vector& x) const {
        return circular ? brute_force_circulant(column,x) : brute_force_toeplitz(column,row,x);
    }
    void brute_into(const Vector& x, Vector& out) const {
        if (circular) brute_force_circulant_into(column,x,out); else brute_force_toeplitz_into(column,row,x,out);
    }
};
}
