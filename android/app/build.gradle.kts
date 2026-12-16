import java.io.File

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

// Lee la versión oficial de juego/__init__.py para mantenerse siempre sincronizada con Windows.
val versionJuego: String = run {
    val initPy = rootProject.file("../juego/__init__.py")
    val match = if (initPy.isFile) Regex("""VERSION\s*=\s*"([^"]+)"""").find(initPy.readText()) else null
    match?.groupValues?.get(1) ?: "1.8.7"
}

val codigoVersion: Int = run {
    val partes = versionJuego.split(".").mapNotNull { it.toIntOrNull() }
    val maj = partes.getOrElse(0) { 1 }
    val min = partes.getOrElse(1) { 8 }
    val pat = partes.getOrElse(2) { 7 }
    maj * 10000 + min * 100 + pat
}

// Las ruedas de NumPy para Python 3.13 admiten páginas de 16 KiB y requieren 64 bits.
val paginas16k = project.findProperty("paginas16k") == "true"
val abisObjetivo: List<String> = (project.findProperty("abis") as String?)
    ?.split(",")
    ?.map { it.trim() }
    ?.filter { it.isNotEmpty() }
    ?: if (paginas16k) listOf("arm64-v8a") else listOf("arm64-v8a", "armeabi-v7a")

if (paginas16k) {
    require(abisObjetivo.all { it in listOf("arm64-v8a", "x86_64") })
    layout.buildDirectory.set(project.file("build/modernos"))
}

val contenidoCompleto: Boolean = (project.findProperty("contenidoCompleto") as String?)?.toBoolean() ?: false

val pythonCompilacion: String = run {
    val prop = (project.findProperty("buildPython") as String?)?.takeIf { it.isNotBlank() }
    val candidatos = listOfNotNull(
        prop,
        System.getenv("PUERTOBRAVO_BUILD_PYTHON"),
        "/opt/pyenv/versions/3.10.22/bin/python",
        "/usr/bin/python3.10",
        "/usr/bin/python3"
    )
    candidatos.firstOrNull { File(it).canExecute() } ?: "python3"
}

val dirPythonGenerado = layout.buildDirectory.dir("pb_python")
val dirAssetsGenerados = layout.buildDirectory.dir("pb_assets")

val prepararPuertoBravo by tasks.registering(Exec::class) {
    val script = rootProject.file("preparar_datos.py")
    val pyOut = dirPythonGenerado.get().asFile
    val assetsOut = dirAssetsGenerados.get().asFile
    val args = mutableListOf(
        pythonCompilacion,
        script.absolutePath,
        "--python-out", pyOut.absolutePath,
        "--assets-out", assetsOut.absolutePath
    )
    if (contenidoCompleto) args.add("--completo")
    commandLine(args)
}

android {
    namespace = "dev.puertobravo"
    compileSdk = 34

    defaultConfig {
        applicationId = "dev.puertobravo"
        minSdk = 26
        targetSdk = 34
        versionCode = codigoVersion
        versionName = versionJuego
        ndk {
            abiFilters += abisObjetivo
        }
    }

    sourceSets {
        getByName("main") {
            assets.srcDirs("src/main/assets", dirAssetsGenerados)
        }
    }

    androidResources {
        noCompress += listOf("zip", "wav", "ogg", "flac", "mp3", "imy")
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }

    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            it.systemProperty(
                "robolectric.dependency.repo.url",
                "https://maven-central.storage-download.googleapis.com/maven2"
            )
            it.systemProperty("robolectric.dependency.repo.id", "google-maven-central")
        }
    }
}

chaquopy {
    defaultConfig {
        version = if (paginas16k) "3.13" else "3.10"
        buildPython(pythonCompilacion)
        pip {
            install("numpy==1.26.2")
        }
    }
    sourceSets {
        getByName("main") {
            srcDirs("src/main/python", dirPythonGenerado.get().asFile)
        }
    }
}

tasks.configureEach {
    if (name.startsWith("generate") || name.startsWith("merge") || name.startsWith("extract")) {
        if (name != "prepararPuertoBravo") {
            dependsOn(prepararPuertoBravo)
        }
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.14.1")
    testImplementation("org.json:json:20240303")
}
