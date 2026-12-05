package org.mandimitra.farmer

import android.content.Context
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import java.net.URL
import javax.net.ssl.HttpsURLConnection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

internal suspend fun exchange(
    url: String,
    token: String,
    method: String = "GET",
    data: JSONObject? = null,
    key: String = "",
    idempotency: String = "",
): String =
    withContext(Dispatchers.IO) {
        val c = URL(url).openConnection() as HttpsURLConnection
        try {
            c.connectTimeout = 5000
            c.readTimeout = 10000
            c.instanceFollowRedirects = false
            c.requestMethod = method
            if (token.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer " + token)
            if (key.isNotEmpty()) c.setRequestProperty("apikey", key)
            if (idempotency.isNotEmpty()) c.setRequestProperty("Idempotency-Key", idempotency)
            if (data != null) {
                c.doOutput = true
                c.setRequestProperty("Content-Type", "application/json")
                c.outputStream.use { it.write(data.toString().toByteArray(Charsets.UTF_8)) }
            }
            check(c.responseCode in 200..299)
            c.inputStream.bufferedReader().use { it.readText() }
        } finally {
            c.disconnect()
        }
    }

@Composable
internal fun FarmerDesk(origin: String, strings: Context) {
    val scope = rememberCoroutineScope()
    val prefs = remember { strings.getSharedPreferences("farmer-drafts", Context.MODE_PRIVATE) }
    var token by remember { mutableStateOf("") }
    var deviceId by remember { mutableStateOf("") }
    var uid by remember { mutableStateOf("") }
    var role by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var crops by remember { mutableStateOf(JSONArray()) }
    var lots by remember { mutableStateOf(JSONArray()) }
    var bids by remember { mutableStateOf(JSONArray()) }
    var selected by remember { mutableStateOf("") }
    var cropId by remember { mutableStateOf("") }
    var draftAttempt by remember { mutableStateOf<Pair<String, String>?>(null) }
    var quantity by remember { mutableStateOf("") }
    var unit by remember { mutableStateOf("kg") }
    var place by remember { mutableStateOf("") }
    var day by remember { mutableStateOf("") }
    var notes by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var notice by remember { mutableIntStateOf(0) }
    var confirmation by remember { mutableStateOf("") }
    var action by remember { mutableStateOf("") }
    val base = origin + "/api/v1/"
    fun run(task: suspend () -> Unit) {
        if (busy) return
        busy = true
        notice = 0
        scope.launch {
            try {
                task()
            } catch (_: Exception) {
                notice = R.string.operation_failed
            } finally {
                busy = false
            }
        }
    }
    val pushState = remember { strings.getSharedPreferences("push-state", Context.MODE_PRIVATE) }
    fun registerPush() {
        val messaging = pushClient(strings) ?: return
        messaging.token.addOnSuccessListener { device ->
            scope.launch {
                try {
                    deviceId =
                        JSONObject(
                                exchange(
                                    base + "devices/push-tokens",
                                    token,
                                    "POST",
                                    JSONObject().put("token", device).put("platform", "android"),
                                )
                            )
                            .getString("id")
                    pushState.edit {
                        putString("owner", uid)
                        putString("device", deviceId)
                    }
                } catch (_: Exception) {
                    notice = R.string.operation_failed
                }
            }
        }
    }
    DisposableEffect(uid, token) {
        val listener =
            android.content.SharedPreferences.OnSharedPreferenceChangeListener { _, changed ->
                if (
                    changed == "rotation" &&
                        uid.isNotEmpty() &&
                        pushState.getString("owner", null) == uid
                )
                    registerPush()
            }
        pushState.registerOnSharedPreferenceChangeListener(listener)
        if (uid.isNotEmpty() && pushState.getString("owner", null) == uid) {
            deviceId = pushState.getString("device", "").orEmpty()
            registerPush()
        }
        onDispose { pushState.unregisterOnSharedPreferenceChangeListener(listener) }
    }
    val permission =
        androidx.activity.compose.rememberLauncherForActivityResult(
            androidx.activity.result.contract.ActivityResultContracts.RequestPermission()
        ) { allowed ->
            if (allowed) registerPush()
        }
    suspend fun reload() {
        val me = JSONObject(exchange(base + "me", token))
        uid = me.getString("id")
        role = me.getString("role")
        if (role == "farmer") {
            crops = JSONArray(exchange(base + "commodities", token))
            lots = JSONArray(exchange(base + "me/listings", token))
        }
    }
    fun draft() =
        JSONObject()
            .put("commodity_id", cropId)
            .put("quantity", quantity)
            .put("quantity_unit", unit)
            .put("public_location_label", place)
            .put("availability_from", day)
            .put("quality_notes", notes)
    fun restore() {
        val saved = JSONObject(prefs.getString(uid, "{}") ?: "{}")
        cropId = saved.optString("commodity_id")
        quantity = saved.optString("quantity")
        unit = saved.optString("quantity_unit", "kg")
        place = saved.optString("public_location_label")
        day = saved.optString("availability_from")
        notes = saved.optString("quality_notes")
    }
    Text(strings.getString(R.string.farm_workspace), style = MaterialTheme.typography.titleLarge)
    if (token.isEmpty()) {
        OutlinedTextField(
            email,
            { email = it },
            label = { Text(strings.getString(R.string.email)) },
            singleLine = true,
        )
        OutlinedTextField(
            password,
            { password = it },
            label = { Text(strings.getString(R.string.password)) },
            singleLine = true,
            visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
        )
        Button(
            enabled = !busy,
            onClick = {
                run {
                    // Only send a bearer token to the operator's build-time trusted API.
                    check(
                        origin == BuildConfig.TRUSTED_PORTAL &&
                            origin.startsWith("https://") &&
                            BuildConfig.SUPABASE_URL.startsWith("https://")
                    )
                    val session =
                        JSONObject(
                            exchange(
                                BuildConfig.SUPABASE_URL.trimEnd('/') +
                                    "/auth/v1/token?grant_type=password",
                                "",
                                "POST",
                                JSONObject().put("email", email).put("password", password),
                                BuildConfig.SUPABASE_PUBLISHABLE_KEY,
                            )
                        )
                    token = session.getString("access_token")
                    password = ""
                    reload()
                    restore()
                }
            },
        ) {
            Text(strings.getString(R.string.sign_in))
        }
    } else {
        if (BuildConfig.FCM_PROJECT_ID.isNotEmpty())
            TextButton(
                onClick = {
                    if (android.os.Build.VERSION.SDK_INT >= 33)
                        permission.launch(android.Manifest.permission.POST_NOTIFICATIONS)
                    else registerPush()
                }
            ) {
                Text(strings.getString(R.string.offer_update))
            }
        Button(
            enabled = !busy,
            onClick = {
                run {
                    if (deviceId.isNotEmpty()) {
                        exchange(base + "devices/push-tokens/" + deviceId, token, "DELETE")
                        pushState.edit {
                            remove("owner")
                            remove("device")
                        }
                        deviceId = ""
                    }
                    exchange(
                        BuildConfig.SUPABASE_URL.trimEnd('/') + "/auth/v1/logout",
                        token,
                        "POST",
                        key = BuildConfig.SUPABASE_PUBLISHABLE_KEY,
                    )
                    token = ""
                    uid = ""
                    role = ""
                    email = ""
                    lots = JSONArray()
                    bids = JSONArray()
                    quantity = ""
                    place = ""
                    day = ""
                    notes = ""
                    selected = ""
                    confirmation = ""
                    action = ""
                }
            },
        ) {
            Text(strings.getString(R.string.sign_out))
        }
        Conversations(base, token, strings)
        if (role == "member") {
            Button(
                enabled = !busy,
                onClick = {
                    run {
                        exchange(
                            base + "me/enroll",
                            token,
                            "POST",
                            JSONObject().put("role", "farmer"),
                        )
                        reload()
                    }
                },
            ) {
                Text(strings.getString(R.string.enroll))
            }
        }
        if (role == "farmer") {
            for (i in 0 until crops.length()) {
                val crop = crops.getJSONObject(i)
                FilterChip(
                    selected = cropId == crop.getString("id"),
                    onClick = { cropId = crop.getString("id") },
                    label = { Text(crop.getString("name")) },
                )
            }
            OutlinedTextField(
                quantity,
                { quantity = it },
                label = { Text(strings.getString(R.string.quantity)) },
            )
            Row {
                listOf("kg", "quintal").forEach { u ->
                    FilterChip(selected = unit == u, onClick = { unit = u }, label = { Text(u) })
                }
            }
            OutlinedTextField(
                place,
                { place = it },
                label = { Text(strings.getString(R.string.district)) },
            )
            OutlinedTextField(
                day,
                { day = it },
                label = { Text(strings.getString(R.string.available)) },
            )
            OutlinedTextField(
                notes,
                { notes = it },
                label = { Text(strings.getString(R.string.notes)) },
            )
            OutlinedButton(
                onClick = {
                    prefs.edit { putString(uid, draft().toString()) }
                    notice = R.string.saved_local
                }
            ) {
                Text(strings.getString(R.string.save_local))
            }
            Button(
                enabled =
                    !busy &&
                        cropId.isNotEmpty() &&
                        quantity.isNotEmpty() &&
                        place.isNotBlank() &&
                        day.isNotBlank(),
                onClick = {
                    run {
                        val data = draft()
                        val fingerprint = uid + data.toString()
                        val attempt =
                            draftAttempt?.takeIf { it.first == fingerprint }
                                ?: (fingerprint to java.util.UUID.randomUUID().toString())
                        draftAttempt = attempt
                        exchange(
                            base + "listings",
                            token,
                            "POST",
                            data,
                            idempotency = attempt.second,
                        )
                        draftAttempt = null
                        reload()
                        notice = R.string.saved_remote
                    }
                },
            ) {
                Text(strings.getString(R.string.save_remote))
            }
            for (i in 0 until lots.length()) {
                val lot = lots.getJSONObject(i)
                val id = lot.getString("id")
                val status = lot.getString("status")
                Card {
                    Column(Modifier.padding(12.dp)) {
                        Text(
                            lot.getString("public_location_label") +
                                " · " +
                                lot.getString("quantity") +
                                " " +
                                lot.getString("quantity_unit") +
                                " · " +
                                status
                        )
                        val actions =
                            when (status) {
                                "draft",
                                "paused" -> listOf("publish", "close")
                                "published" -> listOf("pause", "close")
                                "awarded" -> listOf("close")
                                else -> emptyList()
                            }
                        actions.forEach { cmd ->
                            TextButton(
                                enabled = !busy,
                                onClick = {
                                    confirmation = "listings/" + id + "/" + cmd
                                    action = cmd
                                },
                            ) {
                                Text(strings.getString(actionLabel(cmd)))
                            }
                        }
                        TextButton(
                            enabled = !busy,
                            onClick = {
                                run {
                                    bids =
                                        JSONArray(
                                            exchange(
                                                base + "listings/" + id + "/offer-comparison",
                                                token,
                                            )
                                        )
                                    selected = id
                                }
                            },
                        ) {
                            Text(strings.getString(R.string.offers))
                        }
                        if (selected == id)
                            for (j in 0 until bids.length()) {
                                val bid = bids.getJSONObject(j)
                                Text(
                                    bid.getString("offered_price") +
                                        " INR/" +
                                        bid.getString("price_unit") +
                                        " · " +
                                        bid.getString("terms") +
                                        " · " +
                                        bid.getString("validity_until")
                                )
                                Text(
                                    strings.getString(R.string.net) +
                                        " INR " +
                                        bid.getString("estimated_net") +
                                        " · " +
                                        bid.getJSONArray("excluded_unknown_costs")
                                )
                                if (bid.getString("status") == "active")
                                    listOf("accept", "decline").forEach { cmd ->
                                        TextButton(
                                            enabled = !busy,
                                            onClick = {
                                                confirmation =
                                                    "bids/" + bid.getString("id") + "/" + cmd
                                                action = cmd
                                            },
                                        ) {
                                            Text(strings.getString(actionLabel(cmd)))
                                        }
                                    }
                            }
                    }
                }
            }
        }
    }
    if (confirmation.isNotEmpty())
        AlertDialog(
            onDismissRequest = { confirmation = "" },
            title = { Text(strings.getString(actionLabel(action))) },
            text = { Text(strings.getString(R.string.confirm_change)) },
            confirmButton = {
                TextButton(
                    onClick = {
                        val path = confirmation
                        confirmation = ""
                        run {
                            exchange(base + path, token, "POST")
                            selected = ""
                            reload()
                        }
                    }
                ) {
                    Text(strings.getString(R.string.confirm))
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmation = "" }) {
                    Text(strings.getString(android.R.string.cancel))
                }
            },
        )
    if (busy) Text(strings.getString(R.string.loading))
    if (notice != 0) Text(strings.getString(notice))
}

private fun actionLabel(action: String) =
    when (action) {
        "publish" -> R.string.publish
        "pause" -> R.string.pause
        "close" -> R.string.close
        "accept" -> R.string.accept
        else -> R.string.decline
    }
