
// RAII wrappers for native handles.
//
// The generic unique_resource closes through a Traits type. Windows handle and
// registry-key traits are defined only on Windows; tests use a fake traits
// type so ownership, move and release behaviour is checked on every platform.

#pragma once

#include <utility>

#if defined(_WIN32)

#ifndef NOMINMAX
#define NOMINMAX
#endif

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

// Windows SDK headers must be included outside project namespaces.
#include <windows.h>

#endif

namespace windowspulse {

template <typename Traits>
class unique_resource {
public:
    using handle_type = typename Traits::handle_type;

    unique_resource() noexcept : value_(Traits::invalid()) {}

    explicit unique_resource(handle_type value) noexcept : value_(value) {}

    ~unique_resource() {
        reset();
    }

    unique_resource(const unique_resource&) = delete;
    unique_resource& operator=(const unique_resource&) = delete;

    unique_resource(unique_resource&& other) noexcept
        : value_(other.release()) {}

    unique_resource& operator=(unique_resource&& other) noexcept {
        if (this != &other) {
            reset(other.release());
        }
        return *this;
    }

    [[nodiscard]] handle_type get() const noexcept {
        return value_;
    }

    [[nodiscard]] explicit operator bool() const noexcept {
        return value_ != Traits::invalid();
    }

    handle_type release() noexcept {
        handle_type value = value_;
        value_ = Traits::invalid();
        return value;
    }

    void reset(handle_type value = Traits::invalid()) noexcept {
        if (value_ != Traits::invalid()) {
            Traits::close(value_);
        }
        value_ = value;
    }

    void swap(unique_resource& other) noexcept {
        std::swap(value_, other.value_);
    }

private:
    handle_type value_;
};

#if defined(_WIN32)

struct WinHandleTraits {
    using handle_type = HANDLE;

    static handle_type invalid() noexcept {
        return nullptr;
    }

    static void close(handle_type handle) noexcept {
        if (handle != nullptr && handle != INVALID_HANDLE_VALUE) {
            ::CloseHandle(handle);
        }
    }
};

struct RegistryKeyTraits {
    using handle_type = HKEY;

    static handle_type invalid() noexcept {
        return nullptr;
    }

    static void close(handle_type key) noexcept {
        if (key != nullptr) {
            ::RegCloseKey(key);
        }
    }
};

using unique_win_handle = unique_resource<WinHandleTraits>;
using unique_registry_key = unique_resource<RegistryKeyTraits>;

#endif

}  // namespace windowspulse
