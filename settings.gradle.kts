pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
plugins {
    id("org.gradle.toolchains.foojay-resolver-convention") version "0.10.0"
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        // Only for the USB serial drivers (UsbObd.kt), which are published there alone.
        maven("https://jitpack.io") {
            content { includeGroup("com.github.mik3y") }
        }
    }
}

rootProject.name = "Astra"
include(":app", ":companion", ":link", ":display", ":unitproto", ":fakeunit", ":baselineprofile", ":roadreplay")

project(":app").projectDir = file("android/astra-launcher")
project(":companion").projectDir = file("android/astra-link")
project(":link").projectDir = file("android/protocol-link")
project(":display").projectDir = file("android/astra-display")
project(":unitproto").projectDir = file("android/protocol-unit")
project(":fakeunit").projectDir = file("android/emulator-unit")
project(":baselineprofile").projectDir = file("android/baselineprofile")
project(":roadreplay").projectDir = file("tools/roadwatch-replay")