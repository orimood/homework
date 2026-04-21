cmake_minimum_required(VERSION 3.27)
project(pokemon C)

set(CMAKE_C_STANDARD 11)

include_directories(.)

add_executable(pokemon
        Defs.h
        Pokemon.c
        Pokemon.h)
