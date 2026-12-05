package org.mandimitra.farmer

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.edit
import androidx.core.net.toUri
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import java.util.UUID

internal fun pushClient(context: Context): FirebaseMessaging? {
    if (
        listOf(
                BuildConfig.FCM_PROJECT_ID,
                BuildConfig.FCM_APP_ID,
                BuildConfig.FCM_API_KEY,
                BuildConfig.FCM_SENDER_ID,
            )
            .any { it.isEmpty() }
    )
        return null
    if (FirebaseApp.getApps(context).isEmpty()) {
        FirebaseApp.initializeApp(
            context,
            FirebaseOptions.Builder()
                .setProjectId(BuildConfig.FCM_PROJECT_ID)
                .setApplicationId(BuildConfig.FCM_APP_ID)
                .setApiKey(BuildConfig.FCM_API_KEY)
                .setGcmSenderId(BuildConfig.FCM_SENDER_ID)
                .build(),
        )
    }
    return FirebaseMessaging.getInstance()
}

class PushService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        // Firebase retains the token; retain only an event marker until authentication.
        getSharedPreferences("push-state", Context.MODE_PRIVATE).edit {
            putLong("rotation", System.currentTimeMillis())
        }
    }

    override fun onMessageReceived(message: RemoteMessage) {
        if (
            getSharedPreferences("push-state", Context.MODE_PRIVATE).getString("owner", null) ==
                null
        )
            return
        val id = runCatching { UUID.fromString(message.data["target_id"]) }.getOrNull() ?: return
        val nid =
            runCatching { UUID.fromString(message.data["notification_id"]) }.getOrNull() ?: return
        if (!BuildConfig.TRUSTED_PORTAL.startsWith("https://")) return
        if (
            Build.VERSION.SDK_INT >= 33 &&
                checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
                    PackageManager.PERMISSION_GRANTED
        )
            return
        val manager = getSystemService(NotificationManager::class.java)
        val label = getString(R.string.offer_update)
        manager.createNotificationChannel(
            NotificationChannel("offers", label, NotificationManager.IMPORTANCE_DEFAULT)
        )
        val intent =
            Intent(Intent.ACTION_VIEW, (BuildConfig.TRUSTED_PORTAL + "/?offer=" + id).toUri())
        val action =
            PendingIntent.getActivity(
                this,
                nid.hashCode(),
                intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        manager.notify(
            nid.toString(),
            0,
            NotificationCompat.Builder(this, "offers")
                .setSmallIcon(R.drawable.mandi_leaf)
                .setContentTitle(label)
                .setContentIntent(action)
                .setAutoCancel(true)
                .build(),
        )
    }
}
