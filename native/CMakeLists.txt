cmake_minimum_required(VERSION 3.20)
project(WindowsPulseNative VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(WINDOWSPULSE_NATIVE_TESTS "Build the native module unit tests" ON)

add_library(windowspulse_native_core STATIC
    src/sysinfo.cpp
)
target_include_directories(windowspulse_native_core PUBLIC include)

if(MSVC)
    target_compile_options(windowspulse_native_core PRIVATE /W4 /permissive- /utf-8)
else()
    target_compile_options(windowspulse_native_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

# advapi32 = registry, kernel32 = memory/system/process/cpu APIs.
if(WIN32)
    target_link_libraries(windowspulse_native_core PUBLIC advapi32 kernel32)
    target_compile_definitions(windowspulse_native_core PUBLIC NOMINMAX WIN32_LEAN_AND_MEAN UNICODE _UNICODE)
endif()

add_executable(windowspulse_native src/main.cpp)
target_link_libraries(windowspulse_native PRIVATE windowspulse_native_core)
if(MSVC)
    target_compile_options(windowspulse_native PRIVATE /W4 /permissive- /utf-8)
else()
    target_compile_options(windowspulse_native PRIVATE -Wall -Wextra -Wpedantic)
endif()

if(WINDOWSPULSE_NATIVE_TESTS)
    enable_testing()
    add_executable(windowspulse_native_tests tests/test_native.cpp)
    target_link_libraries(windowspulse_native_tests PRIVATE windowspulse_native_core)
    if(MSVC)
        target_compile_options(windowspulse_native_tests PRIVATE /W4 /permissive- /utf-8)
    else()
        target_compile_options(windowspulse_native_tests PRIVATE -Wall -Wextra -Wpedantic)
    endif()
    add_test(NAME windowspulse_native_tests COMMAND windowspulse_native_tests)
endif()
