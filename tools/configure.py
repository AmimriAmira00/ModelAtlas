"""Generate a separate Compose environment once. Never overwrite secrets."""
import os
import secrets

if __name__ == "__main__":
    with os.fdopen(os.open(".env.compose", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        for name in ("SIGNING_KEY", "DB_PASSWORD", "DB_ADMIN_PASSWORD", "REDIS_PASSWORD"):
            file.write(f"ATLAS_{name}={secrets.token_hex(32)}\n")
