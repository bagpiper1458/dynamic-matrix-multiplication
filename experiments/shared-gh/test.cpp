#include "shared_matrix.hpp"
#include <fstream>
#include <iostream>
#include <random>
#include <sstream>
#include <string>
using namespace dynamic_matrix;

void require(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
template<class F> void rejects(F fn) {
    bool caught = false; try { fn(); } catch (const std::invalid_argument&) { caught = true; }
    require(caught,"invalid input not rejected");
}
Byte oracle(Byte a, Byte b) {
    unsigned product = 0;
    for (int bit = 0; bit < 8; ++bit) if ((b>>bit)&1) product ^= unsigned(a)<<bit;
    for (int degree = 14; degree >= 8; --degree)
        if ((product>>degree)&1) product ^= 0x11Bu<<(degree-8);
    return static_cast<Byte>(product);
}
std::size_t compact_index(std::size_t index, std::size_t leaves) {
    std::size_t offset = 0;
    while (leaves > 1) {
        const auto child = leaves/3;
        if (index < child) return offset+index;
        offset += child; index %= child; leaves = child;
    }
    return offset;
}
Vector read_vector(std::istream& input, std::size_t n) {
    Vector result(n);
    for (auto& value : result) { int v = -1; require(bool(input>>v) && v >= 0 && v <= 255,"bad fixture"); value = static_cast<Byte>(v); }
    return result;
}
int main(int argc, char** argv) {
    try {
        for (int a = 0; a < 256; ++a) for (int b = 0; b < 256; ++b)
            require(gf_mul(static_cast<Byte>(a),static_cast<Byte>(b)) == oracle(static_cast<Byte>(a),static_cast<Byte>(b)),"scalar oracle mismatch");
        std::mt19937 rng(20261121);
        for (int exponent = 0; exponent <= 10; ++exponent) {
            const auto n = std::size_t(1)<<exponent, leaves = packed_detail::leaf_count(n);
            for (int kind = 0; kind < 3; ++kind) for (int repetition = 0; repetition < 3; ++repetition) {
                const bool circular = kind != 0, unit = kind == 2;
                Vector column(n), row(n), x(n), out(n);
                for (auto& value : column) value = static_cast<Byte>(rng()&255);
                for (auto& value : row) value = static_cast<Byte>(rng()&255);
                if (unit) { Byte sum = 1; for (std::size_t i = 0; i+1 < n; ++i) sum ^= column[i]; column.back() = sum; }
                row[0] = column[0];
                const auto baseline = circular ? PackedPlan::circulant(column,unit) : PackedPlan::toeplitz(column,row);
                for (auto storage : {SharingStorage::expanded, SharingStorage::compact}) {
                    Counts preparation;
                    auto plan = circular ? SharedPlan::circulant(column,unit,storage,&preparation) : SharedPlan::toeplitz(column,row,storage,&preparation);
                    std::size_t expected_preparation = 0;
                    if (circular) {
                        for (std::size_t width = n, count = leaves; width > 1; width /= 2, count /= 3)
                            expected_preparation += 3*(count/3)-4*(width/2)+1+width/2;
                    } else expected_preparation = 3*leaves-4*n+1;
                    require(preparation.additions == expected_preparation && preparation.additions == plan.preparation_additions(),"instrumented preparation XOR count mismatch");
                    require(preparation.multiplications == 0,"preparation must not multiply");
                    require(plan.coefficients().size() == (circular && storage == SharingStorage::compact ? (leaves+1)/2 : leaves),"coefficient slot count mismatch");
                    for (std::size_t i = 0; i < leaves; ++i) {
                        const auto index = circular && storage == SharingStorage::compact ? compact_index(i,leaves) : i;
                        require(plan.coefficients().at(index) == baseline.coefficients()[i],"full leaf coefficient correspondence mismatch");
                    }
                    Vector rw(plan.recursive_workspace_bytes()+8,0xa5), iw(plan.iterative_workspace_bytes()+8,0xa5);
                    for (int sample = 0; sample < 4; ++sample) {
                        for (auto& value : x) value = sample == 0 ? 0 : static_cast<Byte>(rng()&255);
                        const auto truth = circular ? brute_force_circulant(column,x) : brute_force_toeplitz(column,row,x);
                        if (n <= 32) {
                            Vector independent(n,0);
                            for (std::size_t i = 0; i < n; ++i) for (std::size_t j = 0; j < n; ++j) {
                                const Byte a = circular ? column[(i+n-j)%n] : (i >= j ? column[i-j] : row[j-i]);
                                independent[i] ^= oracle(a,x[j]);
                            }
                            require(independent == truth,"independent dense oracle mismatch");
                        }
                        Counts rc,ic;
                        require(plan.recursive(x,&rc) == truth && plan.iterative(x,&ic) == truth,"shared evaluation mismatch");
                        require(rc.multiplications == leaves-(unit ? n : 0) && ic.multiplications == rc.multiplications &&
                                rc.additions == 3*(leaves-n) && ic.additions == rc.additions &&
                                rc.identity_copies == (unit ? n : 0) && ic.identity_copies == rc.identity_copies,"application count mismatch");
                        plan.recursive_into(x,out,rw); require(out == truth,"recursive reuse mismatch");
                        plan.iterative_into(x,out,iw); require(out == truth,"iterative reuse mismatch");
                        require(std::all_of(rw.end()-8,rw.end(),[](Byte a){return a == 0xa5;}) &&
                                std::all_of(iw.end()-8,iw.end(),[](Byte a){return a == 0xa5;}),"workspace guard overwritten");
                    }
                }
            }
        }
        for (auto storage : {SharingStorage::expanded, SharingStorage::compact}) {
            const auto example = SharedPlan::circulant({2,1,1,3},false,storage);
            require(example.preparation_additions() == 5,"4x4 must use five coefficient XORs");
            if (storage == SharingStorage::compact)
                require(example.coefficients() == Vector({2,1,3,3,1}),"4x4 compact order mismatch");
            Vector out(4), work(example.iterative_workspace_bytes()), x(4);
            rejects([&]{ example.iterative_into(x,x,work); });
            rejects([&]{ example.recursive_into(x,out,out); });
            Vector short_work(example.iterative_workspace_bytes()-1);
            rejects([&]{ example.iterative_into(x,out,short_work); });
            Vector short_recursive(example.recursive_workspace_bytes()-1);
            rejects([&]{ example.recursive_into(x,out,short_recursive); });
            rejects([&]{ example.iterative({1,2}); });
            rejects([&]{ SharedPlan::circulant({1,2,3},false,storage); });
            rejects([&]{ SharedPlan::circulant({0,0},true,storage); });
            rejects([&]{ SharedPlan::toeplitz({1,2},{2,3},storage); });
            rejects([&]{ SharedPlan::circulant({},false,storage); });
        }
        std::ifstream fixture(argc > 1 ? argv[1] : "tests/fixtures.txt");
        require(bool(fixture),"cannot open fixtures");
        std::string line; std::size_t cases = 0;
        while (std::getline(fixture,line)) {
            if (line.empty() || line[0] == '#') continue;
            std::istringstream input(line); char kind; std::size_t n;
            require(bool(input>>kind>>n) && n > 0 && n <= 128,"bad fixture header");
            auto column = read_vector(input,n), row = read_vector(input,n), x = read_vector(input,n), expected = read_vector(input,n);
            for (auto storage : {SharingStorage::expanded, SharingStorage::compact}) {
                auto plan = kind == 'T' ? SharedPlan::toeplitz(column,row,storage) : SharedPlan::circulant(column,kind == 'U',storage);
                require(plan.recursive(x) == expected && plan.iterative(x) == expected,"shared fixture mismatch");
            }
            ++cases;
        }
        require(cases == 72,"fixture count mismatch");
        std::cout << "PASS: 65536 scalar products; expanded/compact G/H sharing and both evaluators through N=1024; instrumented preparation XORs; full coefficient correspondence; dense oracle through N=32; changing/zero inputs; workspace guards; invalid inputs; 72 shared fixtures\n";
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
