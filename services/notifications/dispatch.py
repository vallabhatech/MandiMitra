"""Deliver a bounded FCM batch. The notification UUID lets clients deduplicate retries."""

import os
import psycopg
from cryptography.fernet import Fernet
from firebase_admin import initialize_app, messaging


def deliver(dsn, cipher):
    sent = 0
    for _ in range(100):
        with psycopg.connect(dsn) as db:
            row = db.execute("""SELECT p.notification_id,p.device_id,d.protected_token,n.event,n.target_id
                FROM mandi.push_deliveries p JOIN mandi.device_tokens d ON d.id=p.device_id
                JOIN mandi.notifications n ON n.id=p.notification_id
                WHERE p.sent_at IS NULL AND p.attempts<6 AND p.next_attempt<=now()
                ORDER BY p.next_attempt FOR UPDATE OF p SKIP LOCKED LIMIT 1""").fetchone()
            if not row:
                break
            notification, device, protected, event, target = row
            try:
                messaging.send(
                    messaging.Message(
                        token=cipher.decrypt(protected.encode()).decode(),
                        data={
                            "notification_id": str(notification),
                            "event": event,
                            "target_id": str(target),
                        },
                    )
                )
            except messaging.UnregisteredError:
                db.execute("DELETE FROM mandi.device_tokens WHERE id=%s", (device,))
            except Exception:
                db.execute(
                    "UPDATE mandi.push_deliveries SET attempts=attempts+1,next_attempt=now()+interval '1 minute'*power(2,attempts) WHERE notification_id=%s AND device_id=%s",
                    (notification, device),
                )
            else:
                db.execute(
                    "UPDATE mandi.push_deliveries SET sent_at=now() WHERE notification_id=%s AND device_id=%s",
                    (notification, device),
                )
                sent += 1
    return sent


if __name__ == "__main__":
    initialize_app()
    print(
        "Delivered",
        deliver(
            os.environ["PUSH_DATABASE_URL"], Fernet(os.environ["DEVICE_ENCRYPTION_KEY"])
        ),
    )
