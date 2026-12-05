package com.openauto.dash

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONArray
import org.json.JSONObject

/*
 * Folders in the all-apps drawer: the categories a driver makes for their own
 * apps (Calls, Music, Radio...), what each is called and which apps are in it.
 * The rules are pure and stand here beside the store, so what the drawer draws
 * can be checked without a screen.
 */

/**
 * One folder of the drawer: the [name] the driver gave it, and its apps — the
 * drawer's own keys ([AppEntry.packageName], which may be "package/activity") —
 * in the order the driver put them in, not the alphabet's.
 */
internal data class AppFolder(val name: String, val packages: List<String> = emptyList())

/** Most folders the drawer holds: past this the list is longer to read than the apps in it. */
internal const val MAX_APP_FOLDERS = 12

/** Longest folder name kept; a longer one is cut, the drawer's heading being one line. */
internal const val MAX_FOLDER_NAME = 24

/**
 * One part of the drawer as it draws: a folder ([folder] its place, [name] what
 * it is called) with the apps under it, or the apps that are in no folder
 * ([folder] null) last.
 */
internal data class DrawerPart(val folder: Int?, val name: String?, val packages: List<String>)

// --- the rules ---------------------------------------------------------------

/** The folder [key] is in, or null when it is in none. */
internal fun folderOf(folders: List<AppFolder>, key: String): Int? =
    folders.indexOfFirst { key in it.packages }.takeIf { it >= 0 }

/**
 * [folders] with [key] in folder [to]; null takes it out of every folder. An
 * app is in one folder at most, so it leaves the one it was in first.
 */
internal fun fileApp(folders: List<AppFolder>, key: String, to: Int?): List<AppFolder> {
    if (to != null && to !in folders.indices) return folders
    val cleared = folders.map { if (key in it.packages) it.copy(packages = it.packages - key) else it }
    if (to == null) return cleared
    return cleared.mapIndexed { i, folder -> if (i == to) folder.copy(packages = folder.packages + key) else folder }
}


/** [name] as the drawer shows and saves it: trimmed, one line, at most [MAX_FOLDER_NAME]; blank stays blank. */
internal fun folderName(name: String): String = name.replace('\n', ' ').trim().take(MAX_FOLDER_NAME).trim()

/**
 * [folders] with a new folder called [name] at the end, holding [packages] in
 * that order; those apps leave the folder they were in. Unchanged for a blank
 * name, or when the drawer is full ([MAX_APP_FOLDERS]).
 */
internal fun addFolder(folders: List<AppFolder>, name: String, packages: List<String>): List<AppFolder> {
    val called = folderName(name).ifEmpty { return folders }
    if (folders.size >= MAX_APP_FOLDERS) return folders
    val kept = packages.distinct()
    // The folder is new, so no app can be in it yet: taking them out of theirs is all it takes.
    return kept.fold(folders) { acc, key -> fileApp(acc, key, null) } + AppFolder(called, kept)
}

/**
 * [folders] with folder [index] called [name] and holding [packages] in that
 * order; an app it no longer lists goes back to the plain list, one it lists
 * leaves the folder it was in. A blank [name] keeps the name it had.
 */
internal fun setFolder(folders: List<AppFolder>, index: Int, name: String, packages: List<String>): List<AppFolder> {
    if (index !in folders.indices) return folders
    val called = folderName(name).ifEmpty { folders[index].name }
    val kept = packages.distinct()
    // Out of every folder first, its own included, then back into this one in the driver's order.
    val cleared = kept.fold(folders) { acc, key -> fileApp(acc, key, null) }
    return cleared.mapIndexed { i, folder -> if (i == index) AppFolder(called, kept) else folder }
}

/** [folders] without folder [index]: its apps are back in the plain list, under no heading. */
internal fun removeFolder(folders: List<AppFolder>, index: Int): List<AppFolder> =
    folders.filterIndexed { i, _ -> i != index }

/** [folders] with folder [from] at [to]: the drawer's own order, which the driver sets. */
internal fun moveFolder(folders: List<AppFolder>, from: Int, to: Int): List<AppFolder> = folders.swap(from, to)

/** [folders] in A–Z order of their names, for a drawer that has grown past reading. */
internal fun sortFolders(folders: List<AppFolder>): List<AppFolder> = folders.sortedBy { it.name.lowercase() }

/**
 * [folders] with folder [index]'s apps in A–Z order of their labels ([labelOf],
 * an app that is gone sorting last), for a folder filled by hand whose order
 * the driver no longer wants.
 */
internal fun sortFolder(folders: List<AppFolder>, index: Int, labelOf: (String) -> String?): List<AppFolder> =
    folders.mapIndexed { i, folder ->
        if (i != index) folder
        else folder.copy(packages = folder.packages.sortedBy { labelOf(it)?.lowercase() ?: "\uFFFF" })
    }

/** [folders] with the apps [installed] still has; a folder left empty is kept, its name being the driver's. */
internal fun pruneFolders(folders: List<AppFolder>, installed: Set<String>): List<AppFolder> =
    folders.map { folder -> folder.copy(packages = folder.packages.filter { it in installed }) }

/** [installed] that is in no folder, in the order of [installed] (the drawer's: most used first, or A–Z). */
internal fun unfiledApps(installed: List<String>, folders: List<AppFolder>): List<String> {
    val filed = folders.flatMapTo(HashSet()) { it.packages }
    return installed.filter { it !in filed }
}

/**
 * The drawer as it draws: every folder in the driver's order with its own apps
 * in theirs, then the apps that are in no folder. With no folder at all, one
 * part with no heading: the plain list the drawer always was.
 */
internal fun drawerParts(installed: List<String>, folders: List<AppFolder>): List<DrawerPart> {
    if (folders.isEmpty()) return listOf(DrawerPart(null, null, installed))
    val there = installed.toSet()
    return folders.mapIndexed { i, folder -> DrawerPart(i, folder.name, folder.packages.filter { it in there }) } +
        DrawerPart(null, null, unfiledApps(installed, folders))
}

// --- what is saved -----------------------------------------------------------

/** The folders as they are saved: one object per folder, its name and its apps in their order. */
internal fun encodeFolders(folders: List<AppFolder>): String = JSONArray().apply {
    folders.forEach { folder ->
        put(JSONObject().apply {
            put("name", folder.name)
            put("apps", JSONArray().apply { folder.packages.forEach { put(it) } })
        })
    }
}.toString()

/** The folders [encodeFolders] wrote; nothing saved, or junk, is no folder at all. */
internal fun decodeFolders(raw: String?): List<AppFolder> {
    if (raw.isNullOrBlank()) return emptyList()
    return runCatching {
        val array = JSONArray(raw)
        (0 until array.length()).mapNotNull { i ->
            val saved = array.optJSONObject(i) ?: return@mapNotNull null
            val called = folderName(saved.optString("name"))
            if (called.isEmpty()) return@mapNotNull null
            val apps = saved.optJSONArray("apps")
            val packages = if (apps == null) emptyList()
            else (0 until apps.length()).mapNotNull { apps.optString(it).takeIf(String::isNotBlank) }.distinct()
            AppFolder(called, packages)
        }.take(MAX_APP_FOLDERS)
    }.getOrDefault(emptyList())
}

/**
 * The driver's folders, saved beside the drawer's icon size ([DrawerIconSize]):
 * read once, changed through [edit], written back as [encodeFolders] writes
 * them. Nothing here touches the system: a folder is only how the drawer
 * groups the apps it already lists.
 */
internal object AppFolders {
    private const val PREFS = "app_drawer"
    private const val KEY = "folders"

    private val _folders = MutableStateFlow<List<AppFolder>>(emptyList())
    val folders: StateFlow<List<AppFolder>> = _folders.asStateFlow()
    private var loaded = false

    @Synchronized
    fun load(context: Context) {
        if (loaded) return
        loaded = true
        _folders.value = decodeFolders(prefs(context).getString(KEY, null))
    }

    /** [change] over the folders as they stand now, saved when it changes them. */
    @Synchronized
    fun edit(context: Context, change: (List<AppFolder>) -> List<AppFolder>) {
        load(context)
        val next = change(_folders.value)
        if (next == _folders.value) return
        _folders.value = next
        prefs(context).edit().putString(KEY, encodeFolders(next)).apply()
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
