package com.openauto.dash

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/*
 * Folders in the all-apps drawer: where an app is filed, what a folder is
 * called, how the drawer reads and what is saved (AppFolders.kt).
 */
class AppFoldersTest {

    private val calls = "com.android.dialer"
    private val music = "com.spotify.music"
    private val maps = "com.google.maps"
    private val radio = "com.qf.radio"
    private val all = listOf(calls, music, maps, radio)

    // --- one app -------------------------------------------------------------

    @Test
    fun anAppSitsInOneFolderAtMost() {
        val folders = listOf(AppFolder("Calls"), AppFolder("Music"))
        val filed = fileApp(folders, calls, 0)
        assertEquals(listOf(calls), filed[0].packages)
        assertEquals(0, folderOf(filed, calls))
        // Filed again elsewhere, it leaves the folder it was in.
        val moved = fileApp(filed, calls, 1)
        assertTrue(moved[0].packages.isEmpty())
        assertEquals(1, folderOf(moved, calls))
    }

    @Test
    fun anAppCanBeTakenOutOfItsFolder() {
        val folders = listOf(AppFolder("Calls", listOf(calls)))
        assertEquals(emptyList<String>(), fileApp(folders, calls, null)[0].packages)
        // An app that is in no folder, or a folder that is not there, changes nothing.
        assertEquals(folders, fileApp(folders, music, null))
        assertEquals(folders, fileApp(folders, calls, 3))
    }

    // --- what a folder is ----------------------------------------------------

    @Test
    fun aFolderIsNamedAndHoldsTheAppsItIsGiven() {
        val folders = addFolder(emptyList(), "  Calls  ", listOf(calls, music, calls))
        assertEquals(listOf(AppFolder("Calls", listOf(calls, music))), folders)
        // An app filed in a new folder leaves the one it was in.
        val both = addFolder(folders, "Everything", listOf(calls))
        assertEquals(listOf(music), both[0].packages)
        assertEquals(listOf(calls), both[1].packages)
    }

    @Test
    fun aBlankNameMakesNoFolder() {
        assertEquals(emptyList<AppFolder>(), addFolder(emptyList(), "   ", listOf(calls)))
        assertEquals(emptyList<AppFolder>(), addFolder(emptyList(), "\n", emptyList()))
    }

    @Test
    fun aNameIsOneLineAndAsLongAsTheHeadingShows() {
        assertEquals(MAX_FOLDER_NAME, folderName("x".repeat(80)).length)
        assertEquals("Calls Music", folderName("Calls\nMusic"))
        // The drawer holds so many folders, and the list stops there.
        val full = List(MAX_APP_FOLDERS) { AppFolder("F$it") }
        assertEquals(full, addFolder(full, "Radio", listOf(radio)))
    }

    @Test
    fun aFolderIsChangedInOneGo() {
        val folders = listOf(AppFolder("Calls", listOf(calls)), AppFolder("Music", listOf(music)))
        // Renamed, and the apps it lists are the ones it holds: music leaves its own folder for it.
        assertEquals(
            listOf(AppFolder("Phone", listOf(calls, music)), AppFolder("Music")),
            setFolder(folders, 0, "Phone", listOf(calls, music))
        )
        // A blank name keeps the name it had.
        assertEquals("Calls", setFolder(folders, 0, " ", listOf(calls))[0].name)
        // A folder that is not there changes nothing.
        assertEquals(folders, setFolder(folders, 5, "Nothing", listOf(maps)))
    }

    @Test
    fun aRemovedFolderHandsItsAppsBack() {
        val folders = listOf(AppFolder("Calls", listOf(calls)), AppFolder("Music", listOf(music)))
        val left = removeFolder(folders, 0)
        assertEquals(listOf(AppFolder("Music", listOf(music))), left)
        assertEquals(listOf(calls, maps, radio), unfiledApps(all, left))
    }

    @Test
    fun foldersMoveAndKeepTheOrderOfTheirApps() {
        val folders = listOf(
            AppFolder("Calls", listOf(calls)),
            AppFolder("Music", listOf(music, maps)),
            AppFolder("Radio")
        )
        assertEquals(listOf("Music", "Calls", "Radio"), moveFolder(folders, 0, 1).map { it.name })
        // The apps keep the order the driver put them in, wherever the folder sits.
        assertEquals(listOf(music, maps), moveFolder(folders, 1, 0)[0].packages)
        // Past either end there is no move to make.
        assertEquals(folders, moveFolder(folders, 0, -1))
    }

    @Test
    fun aFolderAndTheDrawerSortByName() {
        val everything = listOf(AppFolder("Everything", listOf(maps, calls, music)))
        val labels = mapOf(calls to "Phone", maps to "Maps", music to "Spotify")
        assertEquals(listOf(maps, calls, music), sortFolder(everything, 0, labels::get)[0].packages)
        // An app that is gone sorts last instead of falling out.
        val gone = listOf(AppFolder("Everything", listOf(maps, "com.gone")))
        assertEquals(listOf(maps, "com.gone"), sortFolder(gone, 0, { if (it == maps) "Zebra" else null })[0].packages)
        assertEquals(
            listOf("Apps", "calls", "Radio"),
            sortFolders(listOf(AppFolder("Radio"), AppFolder("calls"), AppFolder("Apps"))).map { it.name }
        )
    }

    @Test
    fun appsThatAreGoneLeaveTheirFolder() {
        val folders = listOf(AppFolder("Calls", listOf(calls, "com.gone")), AppFolder("Music"))
        // The folder itself stays: its name is the driver's, and the app may come back.
        assertEquals(
            listOf(AppFolder("Calls", listOf(calls)), AppFolder("Music")),
            pruneFolders(folders, setOf(calls, music))
        )
    }

    // --- what the drawer draws ----------------------------------------------

    @Test
    fun theDrawerShowsTheFoldersThenTheRest() {
        // No folder at all: the plain list the drawer always was, with no heading over it.
        assertEquals(listOf(DrawerPart(null, null, all)), drawerParts(all, emptyList()))
        val folders = listOf(AppFolder("Music", listOf(music, maps)), AppFolder("Empty"))
        assertEquals(
            listOf(
                DrawerPart(0, "Music", listOf(music, maps)),
                DrawerPart(1, "Empty", emptyList()),
                DrawerPart(null, null, listOf(calls, radio))
            ),
            drawerParts(all, folders)
        )
        // A folder draws its apps in its own order, and an app off the unit is not drawn at all.
        assertEquals(
            listOf(DrawerPart(0, "Music", listOf(maps, music)), DrawerPart(null, null, emptyList())),
            drawerParts(listOf(music, maps), listOf(AppFolder("Music", listOf(maps, music, "com.gone"))))
        )
    }

    // --- what is saved -------------------------------------------------------

    @Test
    fun theSavedFoldersComeBack() {
        val folders = listOf(
            AppFolder("Calls & co", listOf(calls)),
            AppFolder("Camera", listOf("com.qf.backcar/com.qf.backcar.FrontVdoActivity"))
        )
        assertEquals(folders, decodeFolders(encodeFolders(folders)))
        // Nothing saved, or junk, is no folder at all.
        assertEquals(emptyList<AppFolder>(), decodeFolders(null))
        assertEquals(emptyList<AppFolder>(), decodeFolders(""))
        assertEquals(emptyList<AppFolder>(), decodeFolders("{not json"))
        // A folder saved without a name is no folder; a blank app in its list is dropped.
        assertEquals(emptyList<AppFolder>(), decodeFolders("""[{"apps":["com.android.dialer"]}]"""))
        assertEquals(
            listOf(AppFolder("Calls", listOf(calls))),
            decodeFolders("""[{"name":"Calls","apps":["com.android.dialer",""]}]""")
        )
    }
}
