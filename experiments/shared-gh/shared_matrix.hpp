#pragma once

// Experimental G/H coefficient sharing. The published packed baseline is unchanged.
#include "../../cpp/packed_matrix.hpp"

namespace dynamic_matrix {
enum class SharingStorage { expanded, compact };

namespace shared_gh_detail {
template<bool Track>
inline Byte add(Byte a, Byte b, Counts* operations) {
    if constexpr (Track) ++operations->additions;
    return a ^ b;
}

// Same level order and leaf order as packed_detail::compile_iterative, but
// accepting a span and caller-owned temporary memory instead of a Vector.
template<bool Track>
inline void compile_toeplitz(Byte* data, std::size_t n, Byte* temporary, Counts* operations) {
    for (std::size_t width = n, groups = 1; width > 1; width /= 2, groups *= 3) {
        const auto child = width-1, half = width/2;
        for (std::size_t group = groups; group-- > 0;) {
            const auto from = group*(2*width-1), to = group*3*child;
            if (width == 2) {
                const Byte a = data[from+1], upper = data[from], lower = data[from+2];
                data[to] = a;
                data[to+1] = add<Track>(a,upper,operations);
                data[to+2] = add<Track>(a,lower,operations);
            } else {
                std::copy_n(data+from,2*width-1,temporary);
                for (std::size_t i = 0; i < child; ++i) {
                    const Byte a = temporary[half+i];
                    data[to+i] = a;
                    data[to+child+i] = add<Track>(a,temporary[i],operations);
                    data[to+2*child+i] = add<Track>(a,temporary[width+i],operations);
                }
            }
        }
    }
}

template<bool Unit>
inline void recursive(const Byte* coefficients, std::size_t leaves, const Byte* x,
                      Byte* out, Byte* scratch, std::size_t n) {
    if (n == 1) {
        if constexpr (Unit) out[0] = x[0];
        else out[0] = gf_mul(coefficients[0],x[0]);
        return;
    }
    if (n == 2) {
        const Byte f = gf_mul(coefficients[0],x[0]^x[1]);
        if constexpr (Unit) { out[0] = f^x[1]; out[1] = f^x[0]; }
        else { out[0] = f^gf_mul(coefficients[1],x[1]); out[1] = f^gf_mul(coefficients[1],x[0]); }
        return;
    }
    const auto half = n/2, child = leaves/3;
    Byte* mixed = scratch;
    Byte* f = scratch+half;
    Byte* next = scratch+n;
    for (std::size_t i = 0; i < half; ++i) mixed[i] = x[i]^x[half+i];
    // F has a full Toeplitz coefficient block. G and H use the SAME suffix.
    packed_detail::evaluate_recursive<false>(coefficients,child,mixed,f,next,half);
    recursive<Unit>(coefficients+child,child,x+half,out,next,half);
    recursive<Unit>(coefficients+child,child,x,out+half,next,half);
    for (std::size_t i = 0; i < half; ++i) { out[i] ^= f[i]; out[half+i] ^= f[i]; }
}

inline std::size_t ternary_increment(std::size_t next_ordinal) {
    std::size_t power3 = 1;
    while (!(next_ordinal & 1)) { power3 *= 3; next_ordinal >>= 1; }
    return (power3+1)/2;
}
inline void multiply_block(const Byte* coefficients, Byte* values, std::size_t size) {
    for (std::size_t i = 0; i < size; ++i) values[i] = gf_mul(coefficients[i],values[i]);
}

// Visit the full product slots without a retained per-product index map.
// At depth d, 2^d G/H prefixes share one F coefficient block. Prefixes use
// only ternary digits 1/2; the terminal coefficient is shared by N products.
inline void multiply_compact(const Byte* coefficients, Byte* values,
                             std::size_t leaves, std::size_t n, bool unit) {
    std::size_t span = leaves, prefixes = 1, power3 = 1, offset = 0;
    while (span > 1) {
        const auto block = span/3;
        std::size_t prefix = (power3-1)/2;
        for (std::size_t ordinal = 0; ordinal < prefixes; ++ordinal) {
            multiply_block(coefficients+offset,values+prefix*span,block);
            if (ordinal+1 < prefixes) prefix += ternary_increment(ordinal+1);
        }
        offset += block;
        span /= 3; prefixes *= 2; power3 *= 3;
    }
    if (!unit) {
        std::size_t position = (leaves-1)/2;
        const Byte coefficient = coefficients[offset];
        for (std::size_t ordinal = 0; ordinal < n; ++ordinal) {
            values[position] = gf_mul(coefficient,values[position]);
            if (ordinal+1 < n) position += ternary_increment(ordinal+1);
        }
    }
}

inline void iterative(const Vector& coefficients, const Vector& x, Vector& out,
                      Vector& work, std::size_t leaves, bool unit) {
    // Expansion/contraction are intentionally identical to the packed baseline.
    std::copy(x.begin(),x.end(),work.begin());
    Byte* buffer = work.data();
    for (std::size_t stride = 1, groups = x.size()/2; groups; stride *= 3, groups /= 2) {
        for (std::size_t group = groups; group-- > 0;) {
            const auto from = group*2*stride, to = group*3*stride;
            for (std::size_t i = stride; i-- > 0;) {
                const Byte a = buffer[from+i], b = buffer[from+stride+i];
                buffer[to+i] = a^b;
                buffer[to+stride+i] = b;
                buffer[to+2*stride+i] = a;
            }
        }
    }
    multiply_compact(coefficients.data(),buffer,leaves,x.size(),unit);
    for (std::size_t stride = 1, groups = leaves/3; groups; stride *= 2, groups /= 3) {
        for (std::size_t group = 0; group < groups; ++group) {
            const auto from = group*3*stride, to = group*2*stride;
            for (std::size_t i = 0; i < stride; ++i) {
                const Byte a = buffer[from+i], b = buffer[from+stride+i], c = buffer[from+2*stride+i];
                buffer[to+i] = a^b;
                buffer[to+stride+i] = a^c;
            }
        }
    }
    std::copy_n(buffer,x.size(),out.begin());
}
} // namespace shared_gh_detail

class SharedPlan {
    std::size_t size_, leaves_;
    bool circular_, unit_;
    SharingStorage storage_;
    Vector coefficients_;

    template<bool Track>
    void prepare(const Vector& column, const Vector& row, Counts* operations) {
        if (size_ == 1) { coefficients_[0] = column[0]; return; }
        Byte* data = coefficients_.data();
        if (!circular_) {
            for (std::size_t i = 0; i < size_-1; ++i) data[i] = row[size_-1-i];
            std::copy(column.begin(),column.end(),data+size_-1);
            Vector temporary(size_ > 2 ? 2*size_-1 : 0);
            shared_gh_detail::compile_toeplitz<Track>(data,size_,temporary.data(),operations);
            return;
        }
        Vector folded = column;
        Vector temporary(size_ > 4 ? size_-1 : 0);
        std::size_t offset = 0;
        for (std::size_t width = size_, leaves = leaves_; width > 1; width /= 2, leaves /= 3) {
            const auto half = width/2, child = leaves/3;
            // F=A0 is Toeplitz. Its diagonals come from the current circulant.
            for (std::size_t i = 0; i < half-1; ++i) data[offset+i] = folded[half+1+i];
            std::copy_n(folded.data(),half,data+offset+half-1);
            shared_gh_detail::compile_toeplitz<Track>(data+offset,half,temporary.data(),operations);
            // First column of C=A0 XOR A1. Prepare C ONCE for both G and H.
            for (std::size_t i = 0; i < half; ++i)
                folded[i] = shared_gh_detail::add<Track>(folded[i],folded[half+i],operations);
            offset += child;
        }
        data[offset] = folded[0];
        if (storage_ == SharingStorage::expanded) {
            // Ablation: copy shared coefficients into the old full leaf order.
            // These are disjoint ranges; no coefficient XOR is repeated.
            for (std::size_t span = 1; span < leaves_; span *= 3) {
                std::copy_n(data+offset,span,data+offset+span);
                offset -= span;
            }
        }
    }
    SharedPlan(const Vector& column, const Vector& row, bool circular, bool unit,
               SharingStorage storage, Counts* preparation_counts)
        : size_(column.size()), leaves_(packed_detail::leaf_count(size_)), circular_(circular),
          unit_(unit), storage_(storage),
          coefficients_(circular && storage == SharingStorage::compact ? (leaves_+1)/2 : leaves_) {
        if (!circular) detail::check_toeplitz(column,row);
        if (unit) {
            Byte sum = 0; for (Byte value : column) sum ^= value;
            if (sum != 1) throw std::invalid_argument("column XOR must equal one");
        }
        if (preparation_counts) prepare<true>(column,row,preparation_counts);
        else prepare<false>(column,row,nullptr);
    }
    void check(const Vector& x, const Vector& out, const Vector& work, std::size_t required) const {
        if (x.size() != size_ || out.size() != size_ || work.size() < required)
            throw std::invalid_argument("input/output size or workspace size mismatch");
        packed_detail::separate(x,out,work);
    }
    void count(Counts* counts) const {
        if (!counts) return;
        counts->multiplications += leaves_-(unit_ ? size_ : 0);
        counts->additions += 3*(leaves_-size_);
        counts->identity_copies += unit_ ? size_ : 0;
    }
public:
    static SharedPlan circulant(const Vector& column, bool unit = false,
                                SharingStorage storage = SharingStorage::compact,
                                Counts* preparation_counts = nullptr) {
        detail::check_size(column.size());
        return SharedPlan(column,{},true,unit,storage,preparation_counts);
    }
    static SharedPlan toeplitz(const Vector& column, const Vector& row,
                               SharingStorage storage = SharingStorage::compact,
                               Counts* preparation_counts = nullptr) {
        detail::check_toeplitz(column,row);
        return SharedPlan(column,row,false,false,storage,preparation_counts);
    }
    std::size_t size() const { return size_; }
    const Vector& coefficients() const { return coefficients_; }
    std::size_t retained_payload_bytes() const { return coefficients_.capacity(); }
    std::size_t recursive_workspace_bytes() const { return size_ <= 2 ? 0 : 2*size_-4; }
    std::size_t iterative_workspace_bytes() const { return leaves_; }
    std::size_t preparation_additions() const {
        if (!circular_) return 3*leaves_-4*size_+1;
        std::size_t exponent = 0;
        for (auto width = size_; width > 1; width /= 2) ++exponent;
        return (3*leaves_+3)/2-3*size_+exponent;
    }
    void recursive_into(const Vector& x, Vector& out, Vector& work, Counts* counts = nullptr) const {
        check(x,out,work,recursive_workspace_bytes());
        if (circular_ && storage_ == SharingStorage::compact) {
            if (unit_) shared_gh_detail::recursive<true>(coefficients_.data(),leaves_,x.data(),out.data(),work.data(),size_);
            else shared_gh_detail::recursive<false>(coefficients_.data(),leaves_,x.data(),out.data(),work.data(),size_);
        } else {
            if (unit_) packed_detail::evaluate_recursive<true>(coefficients_.data(),leaves_,x.data(),out.data(),work.data(),size_);
            else packed_detail::evaluate_recursive<false>(coefficients_.data(),leaves_,x.data(),out.data(),work.data(),size_);
        }
        count(counts);
    }
    void iterative_into(const Vector& x, Vector& out, Vector& work, Counts* counts = nullptr) const {
        check(x,out,work,iterative_workspace_bytes());
        if (circular_ && storage_ == SharingStorage::compact)
            shared_gh_detail::iterative(coefficients_,x,out,work,leaves_,unit_);
        else packed_detail::evaluate_iterative(coefficients_,x,out,work,unit_);
        count(counts);
    }
    Vector recursive(const Vector& x, Counts* counts = nullptr) const {
        Vector out(size_), work(recursive_workspace_bytes());
        recursive_into(x,out,work,counts); return out;
    }
    Vector iterative(const Vector& x, Counts* counts = nullptr) const {
        Vector out(size_), work(iterative_workspace_bytes());
        iterative_into(x,out,work,counts); return out;
    }
};
} // namespace dynamic_matrix
