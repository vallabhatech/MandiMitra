package org.mandimitra.farmer

import android.content.Context
import androidx.compose.material3.*
import androidx.compose.runtime.*
import java.util.UUID
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
internal fun Conversations(base: String, token: String, strings: Context) {
    var open by remember { mutableStateOf(false) }
    var chats by remember { mutableStateOf(JSONArray()) }
    var selected by remember { mutableStateOf("") }
    var messages by remember { mutableStateOf(JSONArray()) }
    var draft by remember { mutableStateOf("") }
    var pending by remember { mutableStateOf(false) }
    var key by remember { mutableStateOf(UUID.randomUUID().toString()) }
    var failed by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    OutlinedButton(onClick = { open = !open }) { Text(strings.getString(R.string.chat)) }
    if (!open) return
    LaunchedEffect(base, token, open) {
        try {
            chats = JSONArray(exchange(base + "conversations", token))
            failed = false
        } catch (_: java.io.IOException) {
            failed = true
        } catch (_: IllegalStateException) {
            failed = true
        }
    }
    for (i in 0 until chats.length()) {
        val item = chats.getJSONObject(i)
        TextButton(
            onClick = {
                selected = item.getString("id")
                messages = JSONArray()
                draft = ""
                key = UUID.randomUUID().toString()
            }
        ) {
            Text(item.getString("listing_id"))
        }
    }
    if (chats.length() == 0) Text(strings.getString(R.string.no_chat))
    if (selected.isNotEmpty()) {
        LaunchedEffect(selected, token) {
            while (true) {
                try {
                    messages =
                        JSONArray(exchange(base + "conversations/" + selected + "/messages", token))
                    failed = false
                } catch (_: java.io.IOException) {
                    failed = true
                } catch (_: IllegalStateException) {
                    failed = true
                }
                delay(5000)
            }
        }
        for (i in messages.length() - 1 downTo 0) Text(messages.getJSONObject(i).getString("body"))
        OutlinedTextField(
            draft,
            {
                draft = it
                key = UUID.randomUUID().toString()
            },
            enabled = !pending,
            label = { Text(strings.getString(R.string.chat)) },
        )
        Button(
            enabled = !pending && draft.isNotBlank(),
            onClick = {
                pending = true
                scope.launch {
                    try {
                        exchange(
                            base + "conversations/" + selected + "/messages",
                            token,
                            "POST",
                            JSONObject().put("body", draft),
                            idempotency = key,
                        )
                        draft = ""
                        key = UUID.randomUUID().toString()
                        failed = false
                    } catch (_: Exception) {
                        failed = true
                    } finally {
                        pending = false
                    }
                }
            },
        ) {
            Text(strings.getString(R.string.send))
        }
    }
    if (failed) Text(strings.getString(R.string.operation_failed))
}
