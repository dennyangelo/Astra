@file:OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)

package com.openauto.dash

import android.graphics.drawable.Drawable
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CreateNewFolder
import androidx.compose.material.icons.filled.KeyboardArrowLeft
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FormatSize
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.SortByAlpha
import androidx.compose.material.icons.filled.Splitscreen
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.core.graphics.drawable.toBitmap
import kotlinx.coroutines.launch
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue

/*
 * App shortcut, split-pair and launch-bar tiles, the app picker and the all-apps drawer.
 */

/**
 * A dock: an editable row of app icons. Tap an icon to launch; the pencil at
 * the end opens [LaunchBarEditorDialog] (adding, ordering and removing apps).
 * Icons scale with the tile height and show labels when there is room.
 */
@Composable
internal fun LaunchBarTile(
    item: DashboardItem.LaunchBar,
    appsByPackage: Map<String, AppEntry>,
    editing: Boolean,
    onLaunch: (String) -> Unit,
    onEdit: () -> Unit,
    modifier: Modifier = Modifier
) {
    val tap = rememberTapFeedback()
    Card(modifier = modifier) {
        BoxWithConstraints(modifier = Modifier.fillMaxSize().padding(horizontal = 10.dp, vertical = 6.dp)) {
            val showLabels = maxHeight >= 110.dp
            val iconSize = (maxHeight.value * if (showLabels) 0.42f else 0.62f).coerceIn(32f, 64f).dp
            Row(
                modifier = Modifier.fillMaxSize(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                if (item.packages.isEmpty()) {
                    Text(
                        stringResource(R.string.apps_launch_bar_empty),
                        color = DashColors.Muted,
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.weight(1f).padding(start = 8.dp)
                    )
                } else {
                    Row(
                        modifier = Modifier.weight(1f).fillMaxHeight(),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        item.packages.forEach { pkg ->
                            val app = appsByPackage[pkg]
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .fillMaxHeight()
                                    .clip(DashShape.Medium)
                                    .clickable(enabled = !editing) { tap(); onLaunch(pkg) }
                                    .padding(vertical = 4.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.Center
                            ) {
                                Box(
                                    modifier = Modifier
                                        .size(iconSize + 14.dp)
                                        .clip(CircleShape)
                                        .itemFill(DashColors.CardHi, CircleShape),
                                    contentAlignment = Alignment.Center
                                ) {
                                    // No disc on bare themes, so the icon takes its room.
                                    if (app != null) AppIcon(icon = app.icon, size = if (DashColors.Bare) iconSize + 10.dp else iconSize)
                                    else Icon(Icons.Filled.Apps, contentDescription = null, tint = DashColors.Muted, modifier = Modifier.size(iconSize * 0.7f))
                                }
                                if (showLabels) {
                                    Spacer(Modifier.height(4.dp))
                                    Text(
                                        text = app?.label ?: pkg.substringAfterLast('.'),
                                        color = DashColors.TextSecondary,
                                        style = MaterialTheme.typography.labelSmall,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }
                        }
                    }
                }
                IconButton(onClick = onEdit, modifier = Modifier.size(48.dp)) {
                    Icon(
                        Icons.Filled.Edit,
                        contentDescription = stringResource(R.string.apps_launch_bar_edit),
                        tint = DashColors.Muted,
                        modifier = Modifier.size(22.dp)
                    )
                }
            }
        }
    }
}

/** Editor for a launch bar's apps: add, reorder with the arrows, remove, save. */
@Composable
internal fun LaunchBarEditorDialog(
    apps: List<AppEntry>,
    appsByPackage: Map<String, AppEntry>,
    packages: List<String>,
    onSave: (List<String>) -> Unit,
    onDismiss: () -> Unit
) {
    var current by remember { mutableStateOf(packages) }
    var showPicker by remember { mutableStateOf(false) }

    AlertDialog(
        modifier = Modifier.keepClearOfWindows(),
        onDismissRequest = onDismiss,
        containerColor = DashColors.Card,
        title = { Text(stringResource(R.string.apps_launch_bar_editor_title), color = DashColors.TextPrimary) },
        text = {
            Column(
                modifier = Modifier
                    .heightIn(max = 380.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                if (current.isEmpty()) {
                    Text(stringResource(R.string.apps_launch_bar_editor_empty), color = DashColors.Muted)
                }
                current.forEachIndexed { i, pkg ->
                    val app = appsByPackage[pkg]
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(DashShape.Small)
                            .background(DashColors.CardHi)
                            .padding(start = 10.dp, end = 2.dp, top = 4.dp, bottom = 4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (app != null) AppIcon(icon = app.icon, size = 30.dp)
                        else Icon(Icons.Filled.Apps, contentDescription = null, tint = DashColors.Muted, modifier = Modifier.size(30.dp))
                        Spacer(Modifier.width(10.dp))
                        Text(
                            app?.label ?: pkg,
                            color = DashColors.TextPrimary,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f)
                        )
                        IconButton(onClick = { current = current.swap(i, i - 1) }, enabled = i > 0, modifier = Modifier.size(40.dp)) {
                            Icon(Icons.Filled.KeyboardArrowLeft, contentDescription = stringResource(R.string.apps_move_left), tint = if (i > 0) DashColors.TextSecondary else DashColors.Muted)
                        }
                        IconButton(onClick = { current = current.swap(i, i + 1) }, enabled = i < current.lastIndex, modifier = Modifier.size(40.dp)) {
                            Icon(Icons.Filled.KeyboardArrowRight, contentDescription = stringResource(R.string.apps_move_right), tint = if (i < current.lastIndex) DashColors.TextSecondary else DashColors.Muted)
                        }
                        IconButton(onClick = { current = current.filterIndexed { j, _ -> j != i } }, modifier = Modifier.size(40.dp)) {
                            Icon(Icons.Filled.Close, contentDescription = stringResource(R.string.apps_remove), tint = DashColors.Warning)
                        }
                    }
                }
                TextButton(onClick = { showPicker = true }, enabled = current.size < MAX_LAUNCH_BAR_APPS) {
                    Icon(Icons.Filled.Add, contentDescription = null, tint = DashColors.Accent, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(
                        if (current.size < MAX_LAUNCH_BAR_APPS) stringResource(R.string.apps_add_app)
                        else pluralStringResource(R.plurals.apps_launch_bar_full, MAX_LAUNCH_BAR_APPS, MAX_LAUNCH_BAR_APPS),
                        color = DashColors.AccentInk
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onSave(current) }) { Text(stringResource(R.string.apps_save), color = DashColors.AccentInk) }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(stringResource(R.string.apps_cancel), color = DashColors.Muted) }
        }
    )

    if (showPicker) {
        AppPickerDialog(
            apps = apps.filter { it.packageName !in current },
            title = stringResource(R.string.apps_launch_bar_add_title),
            onPick = { app ->
                showPicker = false
                if (app.packageName !in current) current = current + app.packageName
            },
            onDismiss = { showPicker = false }
        )
    }
}

/** Most icons a launch bar holds; beyond that they get too small to hit while driving. */
internal const val MAX_LAUNCH_BAR_APPS = 10

internal fun <T> List<T>.swap(a: Int, b: Int): List<T> {
    if (a !in indices || b !in indices) return this
    return toMutableList().also { val t = it[a]; it[a] = it[b]; it[b] = t }
}

@Composable
internal fun AppShortcutTile(
    app: AppEntry?,
    packageName: String,
    editing: Boolean = false,
    /** Bigger than usual, in the drawer when the driver asked for it ([DrawerIconSize]). */
    scale: Float = 1f,
    onClick: () -> Unit
) {
    val tap = rememberTapFeedback()
    Column(
        modifier = Modifier
            .clip(DashShape.Medium)
            // Disable launching while editing so the tile's long-press starts a
            // drag (to reorder / stack) instead of opening the app.
            .clickable(enabled = !editing) { tap(); onClick() }
            .padding(vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .size(64.dp * scale)
                .clip(CircleShape)
                .itemFill(DashColors.CardHi, CircleShape),
            contentAlignment = Alignment.Center
        ) {
            if (app != null) {
                AppIcon(icon = app.icon, size = (if (DashColors.Bare) 56.dp else 44.dp) * scale)
            } else {
                Icon(Icons.Filled.Apps, contentDescription = null, tint = DashColors.Muted, modifier = Modifier.size(30.dp * scale))
            }
        }
        Spacer(Modifier.height(6.dp))
        Text(
            text = app?.label ?: packageName.substringAfterLast('.'),
            color = DashColors.TextSecondary,
            style = if (scale > 1f) MaterialTheme.typography.labelLarge else MaterialTheme.typography.labelMedium,
            textAlign = TextAlign.Center,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
internal fun SplitPairTile(
    primaryApp: AppEntry?,
    secondaryApp: AppEntry?,
    primaryPackage: String,
    secondaryPackage: String,
    editing: Boolean = false,
    onClick: () -> Unit
) {
    Column(
        modifier = Modifier
            .clip(DashShape.Medium)
            // Disabled while editing so a long-press starts a drag, not a launch.
            .clickable(enabled = !editing, onClick = onClick)
            .padding(vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .height(64.dp)
                .clip(DashShape.Medium)
                .itemFill(DashColors.CardHi, DashShape.Medium, rim = null)
                .padding(horizontal = 8.dp),
            contentAlignment = Alignment.Center
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(2.dp)
            ) {
                PairIcon(primaryApp)
                Icon(
                    Icons.Filled.Splitscreen,
                    contentDescription = null,
                    tint = DashColors.Accent,
                    modifier = Modifier.size(16.dp)
                )
                PairIcon(secondaryApp)
            }
        }
        Spacer(Modifier.height(6.dp))
        Text(
            text = "${primaryApp?.label ?: primaryPackage.substringAfterLast('.')} | " +
                (secondaryApp?.label ?: secondaryPackage.substringAfterLast('.')),
            color = DashColors.TextSecondary,
            style = MaterialTheme.typography.labelMedium,
            textAlign = TextAlign.Center,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
internal fun PairIcon(app: AppEntry?) {
    Box(
        modifier = Modifier
            .size(34.dp)
            .clip(CircleShape)
            .itemFill(DashColors.Card, CircleShape, rim = null),
        contentAlignment = Alignment.Center
    ) {
        if (app != null) {
            AppIcon(icon = app.icon, size = 26.dp)
        } else {
            Icon(
                Icons.Filled.Apps,
                contentDescription = null,
                tint = DashColors.Muted,
                modifier = Modifier.size(18.dp)
            )
        }
    }
}

@Composable
internal fun AddChoiceRow(icon: ImageVector, label: String, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(DashShape.Small)
            .clickable(onClick = onClick)
            .background(DashColors.CardHi)
            .padding(horizontal = 16.dp, vertical = 14.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Icon(icon, contentDescription = null, tint = DashColors.Accent, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(14.dp))
        Text(label, color = DashColors.TextPrimary, fontWeight = FontWeight.Medium)
    }
}

@Composable
internal fun AppPickerDialog(
    apps: List<AppEntry>,
    onPick: (AppEntry) -> Unit,
    onDismiss: () -> Unit,
    title: String = stringResource(R.string.apps_choose_app),
    /** An extra choice beside Cancel ("the unit's own choice"...). */
    neutral: (@Composable () -> Unit)? = null
) {
    AlertDialog(
        modifier = Modifier.keepClearOfWindows(),
        onDismissRequest = onDismiss,
        containerColor = DashColors.Card,
        title = { Text(title, color = DashColors.TextPrimary) },
        text = {
            LazyVerticalGrid(
                columns = GridCells.Adaptive(minSize = 84.dp),
                contentPadding = PaddingValues(4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .height(360.dp)
            ) {
                items(apps, key = { it.packageName }) { app ->
                    AppShortcutTile(app = app, packageName = app.packageName, onClick = { onPick(app) })
                }
            }
        },
        confirmButton = { neutral?.invoke() },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.apps_cancel), color = DashColors.Muted)
            }
        }
    )
}

@Composable
internal fun AppDrawer(
    apps: List<AppEntry>,
    onLaunch: (AppEntry) -> Unit,
    onClose: () -> Unit,
    modifier: Modifier = Modifier,
    /** The car is moving: one app per 64 dp row, big icon and name, instead of the grid. */
    moving: Boolean = false
) {
    val context = androidx.compose.ui.platform.LocalContext.current
    LaunchedEffect(Unit) { AppUsage.load(context); DrawerIconSize.load(context); AppFolders.load(context) }
    val counts by AppUsage.counts.collectAsState()
    val iconScale by DrawerIconSize.scale.collectAsState()
    val folders by AppFolders.folders.collectAsState()
    // An app taken off the unit leaves its folder with it. Once per app list, not once a frame:
    // the folder itself stays, its name being the driver's.
    LaunchedEffect(apps) {
        AppFolders.load(context)
        val installed = apps.mapTo(HashSet()) { it.packageName }
        if (AppFolders.folders.value.any { folder -> folder.packages.any { it !in installed } }) {
            AppFolders.edit(context) { pruneFolders(it, installed) }
        }
    }
    // The apps opened most come first, as they were when the drawer opened:
    // an app just launched does not reshuffle the row under the finger.
    // An app in a folder is reached there, so it is not repeated up here.
    val mostUsed = remember(apps, counts.isEmpty(), folders) {
        val byPackage = apps.associateBy { it.packageName }
        val free = if (folders.isEmpty()) null else unfiledApps(apps.map { it.packageName }, folders).toHashSet()
        AppUsage.mostUsed(apps.map { it.packageName }, counts)
            .filter { free == null || it in free }
            .mapNotNull { byPackage[it] }
    }
    // Typing waits for a stop (the drive lock): no search field on the move.
    var query by remember { mutableStateOf("") }
    val found = remember(apps, query, moving) {
        val q = query.trim()
        if (q.isEmpty() || moving) null else apps.filter { it.label.contains(q, ignoreCase = true) }
    }
    // Naming and filing are standing-still work as well: a name is typed and the
    // buttons for it are small, so neither is offered while the car moves.
    var arranging by remember { mutableStateOf(false) }
    LaunchedEffect(moving) { if (moving) arranging = false }
    var makingFolder by remember { mutableStateOf(false) }
    // The app a folder is being made for, so it starts with the app it was made from in it.
    var makingFor by remember { mutableStateOf<String?>(null) }
    var changingFolder by remember { mutableStateOf<Int?>(null) }
    var filing by remember { mutableStateOf<String?>(null) }

    SolidCard(modifier = modifier) {
        Column(modifier = Modifier.fillMaxSize()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 20.dp, end = 6.dp, top = 14.dp, bottom = 6.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = stringResource(R.string.apps_all_apps),
                    color = DashColors.TextPrimary,
                    fontWeight = FontWeight.Bold,
                    style = MaterialTheme.typography.titleLarge
                )
                Spacer(Modifier.width(20.dp))
                if (!moving && apps.isNotEmpty()) SearchField(query, { query = it }, Modifier.weight(1f)) else Spacer(Modifier.weight(1f))
                Spacer(Modifier.width(8.dp))
                if (!moving) IconButton(
                    onClick = { makingFor = null; makingFolder = true },
                    enabled = folders.size < MAX_APP_FOLDERS,
                    modifier = Modifier.size(DashSize.TouchPrimary)
                ) {
                    Icon(
                        imageVector = Icons.Filled.CreateNewFolder,
                        contentDescription = stringResource(R.string.apps_new_folder),
                        tint = if (folders.size < MAX_APP_FOLDERS) DashColors.TextSecondary else DashColors.Muted,
                        modifier = Modifier.size(28.dp)
                    )
                }
                if (!moving) IconButton(onClick = { arranging = !arranging }, modifier = Modifier.size(DashSize.TouchPrimary)) {
                    Icon(
                        imageVector = if (arranging) Icons.Filled.Check else Icons.Filled.Edit,
                        contentDescription = stringResource(if (arranging) R.string.apps_file_done else R.string.apps_file_apps),
                        tint = if (arranging) DashColors.Accent else DashColors.TextSecondary,
                        modifier = Modifier.size(28.dp)
                    )
                }
                if (!moving) IconButton(onClick = { DrawerIconSize.next(context) }, modifier = Modifier.size(DashSize.TouchPrimary)) {
                    Icon(
                        imageVector = Icons.Filled.FormatSize,
                        contentDescription = stringResource(R.string.apps_icon_size),
                        tint = DashColors.TextSecondary,
                        modifier = Modifier.size(28.dp)
                    )
                }
                IconButton(onClick = onClose, modifier = Modifier.size(DashSize.TouchPrimary)) {
                    Icon(
                        imageVector = Icons.Filled.Close,
                        contentDescription = stringResource(R.string.apps_close_drawer),
                        tint = DashColors.TextSecondary,
                        modifier = Modifier.size(28.dp)
                    )
                }
            }

            val shown = found ?: apps
            // Sections only when there is a row of favourites to tell apart from the rest.
            val sections = found == null && mostUsed.isNotEmpty()
            // What the drawer draws: the folders in the driver's order, then the apps in none.
            // A search is one flat answer: a folder's name is not what was typed.
            val parts = remember(apps, folders, found) {
                if (found != null) emptyList()
                else {
                    val byPackage = apps.associateBy { it.packageName }
                    drawerParts(apps.map { it.packageName }, folders).map { part ->
                        part to part.packages.mapNotNull { byPackage[it] }
                    }
                }
            }
            if (shown.isEmpty()) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(stringResource(R.string.apps_no_apps_found), color = DashColors.Muted)
                }
            } else if (moving) {
                LazyColumn(
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    modifier = Modifier.fillMaxSize()
                ) {
                    if (sections) {
                        item(key = "h:top") { DrawerSection(stringResource(R.string.apps_most_used)) }
                        items(mostUsed, key = { "top:" + it.packageName }) { app ->
                            AppRow(app = app, onClick = { onLaunch(app) })
                        }
                    }
                    parts.forEach { (part, inPart) ->
                        val folder = part.folder
                        val head = if (folder != null) "f:$folder" else "f:rest"
                        when {
                            folder != null -> item(key = "h:$head") { DrawerSection(part.name.orEmpty()) }
                            // Nothing left over: no heading over an empty stretch.
                            inPart.isNotEmpty() -> item(key = "h:$head") { DrawerSection(stringResource(R.string.apps_other_apps)) }
                        }
                        items(inPart, key = { "$head:${it.packageName}" }) { app ->
                            AppRow(app = app, onClick = { onLaunch(app) })
                        }
                        if (folder != null && inPart.isEmpty()) item(key = "e:$head") { FolderEmptyHint() }
                    }
                }
            } else {
                LazyVerticalGrid(
                    columns = GridCells.Adaptive(minSize = 92.dp * iconScale),
                    contentPadding = PaddingValues(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(18.dp),
                    modifier = Modifier.fillMaxSize()
                ) {
                    // While arranging, the folders are the whole story: no row of favourites to open by mistake.
                    if (sections && !arranging) {
                        item(key = "h:top", span = { GridItemSpan(maxLineSpan) }) { DrawerSection(stringResource(R.string.apps_most_used)) }
                        items(mostUsed, key = { "top:" + it.packageName }) { app ->
                            AppShortcutTile(app = app, packageName = app.packageName, scale = iconScale, onClick = { onLaunch(app) })
                        }
                    }
                    if (arranging) {
                        item(key = "h:filing", span = { GridItemSpan(maxLineSpan) }) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    stringResource(R.string.apps_file_hint),
                                    color = DashColors.TextSecondary,
                                    style = MaterialTheme.typography.bodySmall,
                                    modifier = Modifier
                                        .weight(1f)
                                        .padding(start = 4.dp, top = 2.dp)
                                )
                                // With two folders or more there is an order beyond the one the driver set.
                                if (folders.size > 1) {
                                    TextButton(onClick = { AppFolders.edit(context) { sortFolders(it) } }) {
                                        Icon(Icons.Filled.SortByAlpha, contentDescription = null, tint = DashColors.Accent, modifier = Modifier.size(18.dp))
                                        Spacer(Modifier.width(6.dp))
                                        Text(stringResource(R.string.apps_folder_sort_all), color = DashColors.AccentInk)
                                    }
                                }
                            }
                        }
                    }
                    parts.forEach { (part, inPart) ->
                        val folder = part.folder
                        val head = if (folder != null) "f:$folder" else "f:rest"
                        when {
                            folder != null -> item(key = "h:$head", span = { GridItemSpan(maxLineSpan) }) {
                                FolderHeading(
                                    name = part.name.orEmpty(),
                                    arranging = arranging,
                                    first = folder == 0,
                                    last = folder == folders.lastIndex,
                                    onChange = { changingFolder = folder },
                                    onLeft = { AppFolders.edit(context) { moveFolder(it, folder, folder - 1) } },
                                    onRight = { AppFolders.edit(context) { moveFolder(it, folder, folder + 1) } },
                                    onSort = {
                                        val labels = apps.associate { it.packageName to it.label }
                                        AppFolders.edit(context) { sortFolder(it, folder, labels::get) }
                                    },
                                    onRemove = { AppFolders.edit(context) { removeFolder(it, folder) } }
                                )
                            }
                            // Nothing left over: no heading over an empty stretch.
                            inPart.isNotEmpty() -> item(key = "h:$head", span = { GridItemSpan(maxLineSpan) }) {
                                DrawerSection(stringResource(R.string.apps_other_apps))
                            }
                        }
                        items(inPart, key = { "$head:${it.packageName}" }) { app ->
                            AppShortcutTile(
                                app = app,
                                packageName = app.packageName,
                                scale = iconScale,
                                onClick = {
                                    // While arranging, a tap says where the app goes instead of opening it.
                                    if (arranging) filing = app.packageName else onLaunch(app)
                                }
                            )
                        }
                        if (folder != null && inPart.isEmpty()) {
                            item(key = "e:$head", span = { GridItemSpan(maxLineSpan) }) { FolderEmptyHint() }
                        }
                    }
                }
            }
        }
    }
    if (makingFolder) {
        FolderDialog(
            title = stringResource(R.string.apps_new_folder),
            apps = apps,
            initialName = "",
            // A folder made from an app starts with that app in it.
            initialApps = listOfNotNull(makingFor),
            onSave = { name, picked ->
                makingFolder = false
                makingFor = null
                AppFolders.edit(context) { addFolder(it, name, picked) }
            },
            onDismiss = { makingFolder = false; makingFor = null }
        )
    }
    changingFolder?.let { index ->
        val folder = folders.getOrNull(index)
        if (folder != null) {
            FolderDialog(
                title = stringResource(R.string.apps_folder_edit),
                apps = apps,
                initialName = folder.name,
                initialApps = folder.packages,
                onSave = { name, picked ->
                    changingFolder = null
                    AppFolders.edit(context) { setFolder(it, index, name, picked) }
                },
                onDismiss = { changingFolder = null }
            )
        }
    }
    filing?.let { key ->
        val app = apps.firstOrNull { it.packageName == key }
        if (app != null) {
            FolderMoveDialog(
                app = app,
                folders = folders,
                filed = folderOf(folders, key),
                onPick = { to ->
                    filing = null
                    AppFolders.edit(context) { fileApp(it, key, to) }
                },
                onNewFolder = {
                    filing = null
                    makingFor = key
                    makingFolder = true
                },
                onDismiss = { filing = null }
            )
        }
    }

}

/** "Most used", "All apps": what the drawer's two parts are. */
@Composable
private fun DrawerSection(title: String) {
    Text(
        title.uppercase(),
        color = DashColors.AccentInk,
        style = MaterialTheme.typography.labelSmall,
        modifier = Modifier.padding(start = 4.dp, top = 2.dp)
    )
}

/**
 * A folder's heading in the drawer: what it is called, and while arranging the
 * arrows that put it before or after its neighbours, the alphabet for the apps
 * in it, the pencil that reopens it and the cross that takes it away.
 */
@Composable
private fun FolderHeading(
    name: String,
    arranging: Boolean,
    first: Boolean,
    last: Boolean,
    onChange: () -> Unit,
    onLeft: () -> Unit,
    onRight: () -> Unit,
    onSort: () -> Unit,
    onRemove: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 4.dp, top = 2.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            name.uppercase(),
            color = DashColors.AccentInk,
            style = MaterialTheme.typography.labelSmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier
                .weight(1f)
                // The name itself opens the folder's dialog, the way a heading usually does.
                .clip(DashShape.Small)
                .clickable(enabled = arranging, onClick = onChange)
                .padding(vertical = 4.dp)
        )
        if (arranging) {
            IconButton(onClick = onLeft, enabled = !first, modifier = Modifier.size(40.dp)) {
                Icon(Icons.Filled.KeyboardArrowLeft, contentDescription = stringResource(R.string.apps_move_left), tint = if (first) DashColors.Muted else DashColors.TextSecondary)
            }
            IconButton(onClick = onRight, enabled = !last, modifier = Modifier.size(40.dp)) {
                Icon(Icons.Filled.KeyboardArrowRight, contentDescription = stringResource(R.string.apps_move_right), tint = if (last) DashColors.Muted else DashColors.TextSecondary)
            }
            IconButton(onClick = onChange, modifier = Modifier.size(40.dp)) {
                Icon(Icons.Filled.Edit, contentDescription = stringResource(R.string.apps_folder_edit), tint = DashColors.TextSecondary)
            }
            IconButton(onClick = onSort, modifier = Modifier.size(40.dp)) {
                Icon(Icons.Filled.SortByAlpha, contentDescription = stringResource(R.string.apps_folder_sort), tint = DashColors.TextSecondary)
            }
            IconButton(onClick = onRemove, modifier = Modifier.size(40.dp)) {
                Icon(Icons.Filled.Close, contentDescription = stringResource(R.string.apps_folder_remove), tint = DashColors.Warning)
            }
        }
    }
}

/**
 * A folder: its name, and the apps in it — tap an app to put it in or take it
 * out, the ticked ones in the order they were ticked. One dialog for making a
 * folder and for changing one, so a name is typed in the same place either way.
 */
@Composable
private fun FolderDialog(
    title: String,
    apps: List<AppEntry>,
    initialName: String,
    initialApps: List<String>,
    onSave: (String, List<String>) -> Unit,
    onDismiss: () -> Unit
) {
    var name by remember { mutableStateOf(initialName) }
    var picked by remember { mutableStateOf(initialApps) }
    AlertDialog(
        modifier = Modifier.keepClearOfWindows(),
        onDismissRequest = onDismiss,
        containerColor = DashColors.Card,
        title = { Text(title, color = DashColors.TextPrimary) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                FolderNameField(value = name, onChange = { name = it })
                Text(
                    stringResource(R.string.apps_folder_apps),
                    color = DashColors.TextSecondary,
                    style = MaterialTheme.typography.labelLarge
                )
                LazyVerticalGrid(
                    columns = GridCells.Adaptive(minSize = 84.dp),
                    contentPadding = PaddingValues(2.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(300.dp)
                ) {
                    items(apps, key = { it.packageName }) { app ->
                        FolderPickTile(
                            app = app,
                            picked = app.packageName in picked,
                            onClick = {
                                picked = if (app.packageName in picked) picked - app.packageName
                                else picked + app.packageName
                            }
                        )
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onSave(name, picked) }, enabled = name.isNotBlank()) {
                Text(
                    stringResource(R.string.apps_save),
                    color = if (name.isNotBlank()) DashColors.AccentInk else DashColors.Muted
                )
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(stringResource(R.string.apps_cancel), color = DashColors.Muted) }
        }
    )
}

/** The folder's name, typed: the drawer's field look, one line, and no longer than a heading shows. */
@Composable
private fun FolderNameField(value: String, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = value,
        onValueChange = { if (it.length <= MAX_FOLDER_NAME) onChange(it) },
        singleLine = true,
        placeholder = { Text(stringResource(R.string.apps_folder_name_hint), color = DashColors.Muted) },
        shape = DashShape.Small,
        colors = OutlinedTextFieldDefaults.colors(
            focusedTextColor = DashColors.TextPrimary,
            unfocusedTextColor = DashColors.TextPrimary,
            cursorColor = DashColors.Accent,
            focusedBorderColor = DashColors.Accent,
            unfocusedBorderColor = DashColors.Line,
            focusedContainerColor = DashColors.CardHi.copy(alpha = DashColors.CardHi.alpha * 0.4f),
            unfocusedContainerColor = DashColors.CardHi.copy(alpha = DashColors.CardHi.alpha * 0.4f)
        ),
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = DashSize.Touch)
    )
}
/** An app in the folder dialog: a ticked one wears the accent rim and a check. */
@Composable
private fun FolderPickTile(app: AppEntry, picked: Boolean, onClick: () -> Unit) {
    val tap = rememberTapFeedback()
    Column(
        modifier = Modifier
            .clip(DashShape.Medium)
            .clickable { tap(); onClick() }
            .padding(vertical = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .size(56.dp)
                .clip(CircleShape)
                .itemFill(DashColors.CardHi, CircleShape, rim = if (picked) DashColors.Accent else DashColors.Line),
            contentAlignment = Alignment.Center
        ) {
            AppIcon(icon = app.icon, size = 40.dp)
            if (picked) {
                Icon(
                    Icons.Filled.Check,
                    contentDescription = null,
                    tint = DashColors.Accent,
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .size(18.dp)
                        .clip(CircleShape)
                        .background(DashColors.Card)
                )
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(
            text = app.label,
            color = if (picked) DashColors.TextPrimary else DashColors.TextSecondary,
            style = MaterialTheme.typography.labelSmall,
            textAlign = TextAlign.Center,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

/**
 * Where one app goes: a folder of the driver's, a new one, or out of the folder
 * it sits in. A row each, so a tap is enough once the car has stopped.
 */
@Composable
private fun FolderMoveDialog(
    app: AppEntry,
    folders: List<AppFolder>,
    filed: Int?,
    onPick: (Int?) -> Unit,
    onNewFolder: () -> Unit,
    onDismiss: () -> Unit
) {
    AlertDialog(
        modifier = Modifier.keepClearOfWindows(),
        onDismissRequest = onDismiss,
        containerColor = DashColors.Card,
        title = { Text(stringResource(R.string.apps_move_to_folder, app.label), color = DashColors.TextPrimary) },
        text = {
            Column(
                modifier = Modifier
                    .heightIn(max = 380.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                folders.forEachIndexed { i, folder ->
                    AddChoiceRow(Icons.Filled.Folder, folder.name, onClick = { onPick(i) })
                }
                AddChoiceRow(Icons.Filled.CreateNewFolder, stringResource(R.string.apps_new_folder), onClick = onNewFolder)
                // Only when it is somewhere: an app out of every folder has nothing to be taken out of.
                if (filed != null) {
                    AddChoiceRow(Icons.Filled.Close, stringResource(R.string.apps_take_out_of_folder), onClick = { onPick(null) })
                }
            }
        },
        confirmButton = {},
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(stringResource(R.string.apps_cancel), color = DashColors.Muted) }
        }
    )
}

/** A folder with no app in it yet: what to do about it. */
@Composable
private fun FolderEmptyHint() {
    Text(
        stringResource(R.string.apps_folder_empty),
        color = DashColors.Muted,
        style = MaterialTheme.typography.bodySmall,
        modifier = Modifier.padding(start = 4.dp, top = 2.dp)
    )
}

/** One app on a 64 dp row: the drawer's layout while the car moves, hit without aiming. */
@Composable
private fun AppRow(app: AppEntry, onClick: () -> Unit) {
    val tap = rememberTapFeedback()
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 64.dp)
            .clip(DashShape.Medium)
            .clickable { tap(); onClick() }
            .padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(52.dp)
                .clip(CircleShape)
                .itemFill(DashColors.CardHi, CircleShape),
            contentAlignment = Alignment.Center
        ) {
            AppIcon(icon = app.icon, size = 40.dp)
        }
        Spacer(Modifier.width(16.dp))
        Text(
            text = app.label,
            color = DashColors.TextPrimary,
            style = MaterialTheme.typography.titleMedium,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

/**
 * Launcher icons already turned into bitmaps, keyed by the app's drawable and
 * the size drawn. Process-wide, so scrolling the drawer or paging the
 * dashboard back to an app doesn't rasterise its icon again; bounded to ~4 MB,
 * least recently used first out.
 */
private object IconBitmaps {
    private val cache = object : LruCache<Pair<Drawable, Int>, ImageBitmap>(4 * 1024 * 1024) {
        override fun sizeOf(key: Pair<Drawable, Int>, value: ImageBitmap): Int = value.width * value.height * 4
    }

    fun get(icon: Drawable, px: Int): ImageBitmap {
        val key = icon to px
        return cache.get(key) ?: icon.toBitmap(width = px, height = px).asImageBitmap().also { cache.put(key, it) }
    }
}

/** Renders an installed app's launcher [Drawable] as a Compose image. */
@Composable
internal fun AppIcon(icon: Drawable, size: androidx.compose.ui.unit.Dp) {
    val px = with(androidx.compose.ui.platform.LocalDensity.current) { size.roundToPx() }
    val bitmap = remember(icon, px) { IconBitmaps.get(icon, px.coerceAtLeast(1)) }
    Image(
        bitmap = bitmap,
        contentDescription = null,
        modifier = Modifier.size(size)
    )
}
