package org.mandimitra.farmer

import android.content.Context
import androidx.core.net.toUri
import androidx.compose.material3.*
import androidx.compose.runtime.*
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
internal fun PriceOutlook(origin: String, row: JSONObject, strings: Context) {
    var output by remember(row, strings) { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    TextButton(
        onClick = {
            scope.launch {
                output = strings.getString(R.string.loading)
                try {
                    val uri =
                        (origin + "/api/v1/forecasts").toUri()
                            .buildUpon()
                            .appendQueryParameter(
                                "market_id",
                                row.getJSONObject("market").getString("id"),
                            )
                            .appendQueryParameter(
                                "commodity_id",
                                row.getJSONObject("commodity").getString("id"),
                            )
                            .appendQueryParameter("price_unit", row.getString("price_unit"))
                    for (key in listOf("variety_id", "grade")) if (!row.isNull(key))
                        uri.appendQueryParameter(key, row.getString(key))
                    val data =
                        JSONObject(exchange(uri.build().toString(), "")).optJSONObject("data")
                    output =
                        if (data == null) strings.getString(R.string.forecast)
                        else
                            listOf(
                                    strings.getString(R.string.forecast_label),
                                    data.getString("target_date"),
                                    data.getString("estimate") +
                                        " " +
                                        data.getString("currency") +
                                        "/" +
                                        data.getString("price_unit"),
                                    data.getString("lower_bound") +
                                        "–" +
                                        data.getString("upper_bound"),
                                    data.getString("data_through_date"),
                                    data.getString("model_name"),
                                    data.getString("model_version"),
                                )
                                .joinToString(" · ")
                } catch (_: Exception) {
                    output = strings.getString(R.string.failed)
                }
            }
        }
    ) {
        Text(strings.getString(R.string.forecast_label))
    }
    if (output.isNotBlank()) Text(output)
}
