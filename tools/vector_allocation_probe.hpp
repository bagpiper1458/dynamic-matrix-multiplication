#pragma once
#include "../cpp/dynamic_matrix.hpp"
#include <stdexcept>

// Include tracked_heap.hpp before this header. Calibration is outside all
// measured phases. Some standard libraries overallocate large byte vectors to
// provide extra alignment, so capacity is not necessarily the operator-new size.
inline const void* volatile vector_allocation_probe_address = nullptr;
inline std::size_t vector_allocation_request(std::size_t capacity) {
    tracked::begin();
    dynamic_matrix::Vector probe(capacity);
    vector_allocation_probe_address = probe.data();
    const auto bytes = tracked::live, allocations = tracked::allocations;
    tracked::end();
    vector_allocation_probe_address = nullptr;
    if (probe.capacity() != capacity || bytes < capacity || allocations != (capacity != 0))
        throw std::runtime_error("byte-vector allocator calibration failed");
    return bytes;
}
