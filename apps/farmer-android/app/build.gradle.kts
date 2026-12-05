plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}
android {
    namespace = "org.mandimitra.farmer"
    compileSdk = 35
    bundle { language { enableSplit = false } }
    defaultConfig {
        applicationId = "org.mandimitra.farmer"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1"
        for (name in listOf("SUPABASE_URL","SUPABASE_PUBLISHABLE_KEY","TRUSTED_PORTAL","FCM_PROJECT_ID","FCM_APP_ID","FCM_API_KEY","FCM_SENDER_ID")) {
            val value = System.getenv(name).orEmpty()
            require(!value.contains('"') && !value.contains('\\') && !value.contains('\n'))
            buildConfigField("String", name, "\"$value\"")
        }
    }
    buildFeatures { compose = true; buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    implementation("com.google.firebase:firebase-messaging:24.1.1")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation(platform("androidx.compose:compose-bom:2025.04.01"))
    implementation("androidx.compose.material3:material3")
}
