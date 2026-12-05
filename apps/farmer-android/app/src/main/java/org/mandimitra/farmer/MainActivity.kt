package org.mandimitra.farmer

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.net.Uri
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import androidx.core.net.toUri
import java.net.URL
import java.util.Locale
import javax.net.ssl.HttpsURLConnection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

private fun getJson(url: String): String {
    val connection = URL(url).openConnection() as HttpsURLConnection
    return try {
        connection.connectTimeout = 5000
        connection.readTimeout = 8000
        connection.instanceFollowRedirects = false
        check(connection.responseCode == 200)
        connection.inputStream.bufferedReader().use { it.readText() }
    } finally {
        connection.disconnect()
    }
}

class MainActivity : ComponentActivity() {
    private var speaker: TextToSpeech? = null

    override fun onDestroy() {
        speaker?.shutdown()
        super.onDestroy()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        speaker = TextToSpeech(this) {}
        setContent { MaterialTheme { Market() } }
    }

    @Composable
    private fun Market() {
        val prefs = remember { getSharedPreferences("market", Context.MODE_PRIVATE) }
        var language by rememberSaveable {
            mutableStateOf(prefs.getString("language", "en") ?: "en")
        }
        val strings =
            remember(language) {
                createConfigurationContext(
                    Configuration(resources.configuration).apply {
                        setLocale(Locale.forLanguageTag(language))
                    }
                )
            }
        var origin by rememberSaveable {
            mutableStateOf(prefs.getString("origin", BuildConfig.TRUSTED_PORTAL) ?: "")
        }
        var query by rememberSaveable { mutableStateOf("") }
        var mandi by rememberSaveable { mutableStateOf("") }
        var sourceDay by rememberSaveable { mutableStateOf("") }
        var result by remember { mutableStateOf(JSONArray()) }
        var message by remember { mutableIntStateOf(0) }
        var busy by remember { mutableStateOf(false) }
        val scope = rememberCoroutineScope()
        val voice =
            rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
                reply ->
                if (reply.resultCode == Activity.RESULT_OK) {
                    reply.data
                        ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                        ?.firstOrNull()
                        ?.let { text ->
                            val day = Regex("""\b\d{4}-\d{2}-\d{2}\b""").find(text)?.value.orEmpty()
                            val parts =
                                text
                                    .replace(day, "")
                                    .trim()
                                    .split(
                                        Regex(
                                            """\s+(?:at|in|లో|में)\s+""",
                                            RegexOption.IGNORE_CASE,
                                        ),
                                        limit = 2,
                                    )
                            query = parts.first().trim()
                            mandi = parts.getOrNull(1)?.trim().orEmpty()
                            sourceDay = day
                        }
                }
            }
        Column(
            Modifier.fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row {
                listOf("en" to "English", "te" to "తెలుగు", "hi" to "हिन्दी").forEach {
                    (code, label) ->
                    TextButton(
                        onClick = {
                            language = code
                            prefs.edit { putString("language", code) }
                        }
                    ) {
                        Text(label)
                    }
                }
            }
            Text(
                strings.getString(R.string.prices),
                style = MaterialTheme.typography.headlineMedium,
            )
            OutlinedTextField(
                origin,
                { origin = it },
                label = { Text(strings.getString(R.string.service)) },
                singleLine = true,
                enabled = !busy,
            )
            OutlinedTextField(
                query,
                { query = it },
                label = { Text(strings.getString(R.string.query)) },
                singleLine = true,
                enabled = !busy,
            )
            OutlinedTextField(
                mandi,
                { mandi = it },
                label = { Text(strings.getString(R.string.market_name)) },
                singleLine = true,
                enabled = !busy,
            )
            OutlinedTextField(
                sourceDay,
                { sourceDay = it },
                label = { Text(strings.getString(R.string.source_day)) },
                singleLine = true,
                enabled = !busy,
            )
            OutlinedButton(
                onClick = {
                    val intent =
                        Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                            .putExtra(
                                RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM,
                            )
                            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, language)
                    try {
                        voice.launch(intent)
                    } catch (_: android.content.ActivityNotFoundException) {
                        message = R.string.voice_fail
                    }
                }
            ) {
                Text(strings.getString(R.string.voice))
            }
            Button(
                enabled = !busy,
                onClick = {
                    val base = origin.trim().trimEnd('/')
                    val name = query.trim()
                    if (!base.startsWith("https://") || base.toUri().host.isNullOrEmpty()) {
                        message = R.string.failed
                        return@Button
                    }
                    val cacheKey = listOf(base, name, mandi, sourceDay).joinToString("|")
                    busy = true
                    message = R.string.loading
                    result = JSONArray()
                    scope.launch {
                        try {
                            val rows =
                                withContext(Dispatchers.IO) {
                                    val crops =
                                        JSONArray(
                                            getJson(
                                                base +
                                                    "/api/v1/commodities?name=" +
                                                    Uri.encode(name)
                                            )
                                        )
                                    val prices = JSONArray()
                                    val location = mandi.trim()
                                    val queryDay = sourceDay.trim()
                                    val dayFilter =
                                        if (queryDay.isEmpty()) ""
                                        else
                                            "&from=" +
                                                java.time.LocalDate.parse(queryDay) +
                                                "&to=" +
                                                queryDay
                                    val marketIds = mutableListOf<String>()
                                    if (location.isNotEmpty()) {
                                        val refs =
                                            JSONArray(
                                                getJson(
                                                    base +
                                                        "/api/v1/markets?name=" +
                                                        Uri.encode(location)
                                                )
                                            )
                                        for (k in 0 until minOf(refs.length(), 5)) marketIds.add(
                                            "&market_id=" + refs.getJSONObject(k).getString("id")
                                        )
                                    } else marketIds.add("")
                                    for (i in 0 until minOf(crops.length(), 10)) {
                                        for (filter in marketIds) {
                                            val page =
                                                JSONObject(
                                                        getJson(
                                                            base +
                                                                "/api/v1/prices?limit=10&commodity_id=" +
                                                                crops
                                                                    .getJSONObject(i)
                                                                    .getString("id") +
                                                                filter +
                                                                dayFilter
                                                        )
                                                    )
                                                    .getJSONArray("data")
                                            for (j in 0 until page.length()) prices.put(
                                                page.getJSONObject(j)
                                            )
                                        }
                                    }
                                    prices
                                }
                            result = rows
                            prefs.edit {
                                putString("origin", base)
                                putString("cacheKey", cacheKey)
                                putString("rows", rows.toString())
                            }
                            message = if (rows.length() == 0) R.string.empty else 0
                        } catch (_: java.io.IOException) {
                            val cached = prefs.getString("rows", null)
                            if (cached != null && prefs.getString("cacheKey", null) == cacheKey) {
                                result = JSONArray(cached)
                                message = R.string.cached
                            } else message = R.string.failed
                        } catch (_: Exception) {
                            message = R.string.failed
                        } finally {
                            busy = false
                        }
                    }
                },
            ) {
                Text(strings.getString(R.string.search))
            }
            if (message != 0) Text(strings.getString(message))
            for (i in 0 until result.length()) {
                val p = result.getJSONObject(i)
                val value =
                    if (p.isNull("modal_price")) strings.getString(R.string.unavailable)
                    else p.getString("modal_price")
                val summary =
                    listOf(
                            p.getJSONObject("commodity").getString("name"),
                            p.getJSONObject("market").getString("name"),
                            p.getString("observation_date"),
                            strings.getString(R.string.modal) +
                                " " +
                                value +
                                " " +
                                p.getString("currency") +
                                "/" +
                                p.getString("price_unit"),
                        )
                        .joinToString(" · ")
                Card {
                    Column(Modifier.padding(12.dp)) {
                        Text(summary)
                        Text(
                            strings.getString(R.string.price_range) +
                                " " +
                                listOf("min_price", "max_price").joinToString("–") {
                                    if (p.isNull(it)) strings.getString(R.string.unavailable)
                                    else p.getString(it)
                                } +
                                " " +
                                p.getString("currency") +
                                "/" +
                                p.getString("price_unit")
                        )
                        PriceOutlook(origin.trim().trimEnd('/'), p, strings)
                        Text(
                            listOf("variety", "grade")
                                .map {
                                    if (p.isNull(it)) strings.getString(R.string.unavailable)
                                    else p.getString(it)
                                }
                                .joinToString(" · ")
                        )
                        Text(
                            p.getString("source") +
                                " · " +
                                strings.getString(R.string.retrieved) +
                                " " +
                                p.getString("retrieved_at")
                        )
                        Text(
                            strings.getString(
                                if (
                                    p.getString("freshness") == "stale" ||
                                        message == R.string.cached
                                )
                                    R.string.stale
                                else R.string.current
                            )
                        )
                        TextButton(
                            onClick = {
                                val tts = speaker
                                if (
                                    tts == null ||
                                        tts.setLanguage(Locale.forLanguageTag(language)) < 0
                                )
                                    message = R.string.voice_fail
                                else tts.speak(summary, TextToSpeech.QUEUE_FLUSH, null, "price")
                            }
                        ) {
                            Text(strings.getString(R.string.speak))
                        }
                    }
                }
            }
            key(origin) { FarmerDesk(origin.trim().trimEnd('/'), strings) }
            OutlinedButton(
                onClick = {
                    val uri = origin.trim().toUri()
                    if (uri.scheme == "https" && !uri.host.isNullOrEmpty()) {
                        try {
                            startActivity(Intent(Intent.ACTION_VIEW, uri))
                        } catch (_: android.content.ActivityNotFoundException) {
                            message = R.string.failed
                        }
                    } else message = R.string.failed
                }
            ) {
                Text(strings.getString(R.string.trade))
            }
        }
    }
}
