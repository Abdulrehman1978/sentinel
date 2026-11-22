#!/usr/bin/env python3
"""scripts/rotate_airflow_password.py

Rotates the Airflow admin password:
- Generates a cryptographically strong random token (32 bytes urlsafe)
- Updates stringData in infra/k8s/base/mlops/airflow-credentials.enc.yaml
- Re-encrypts via SOPS with age key and encrypted_regex
- Strictly prevents printing or logging of plaintext or base64 secrets
"""

import os
import secrets
import subprocess
import sys

import yaml

AGE_RECIPIENT = "age1rzzh8wvcag9r8qd850fuk6nu8lsfr2aywqgd4u0j92yky2ud7s5q3240nf"
TARGET_FILE = "infra/k8s/base/mlops/airflow-credentials.enc.yaml"


def main() -> None:
    if "SOPS_AGE_KEY_FILE" not in os.environ:
        age_key_path = os.path.expanduser("~/.sentinel/age.key")
        if os.path.exists(age_key_path):
            os.environ["SOPS_AGE_KEY_FILE"] = age_key_path

    sops_bin = (
        "/home/abdulrehman/.local/bin/sops"
        if os.path.exists("/home/abdulrehman/.local/bin/sops")
        else "sops"
    )

    if not os.path.exists(TARGET_FILE):
        print(f"ERROR: {TARGET_FILE} not found", file=sys.stderr)
        sys.exit(1)

    # 1. Decrypt existing secrets to retain DB connection and Fernet key
    decrypt_cmd = [sops_bin, "--decrypt", TARGET_FILE]
    res = subprocess.run(decrypt_cmd, capture_output=True, text=True, check=True)
    secret_data = yaml.safe_load(res.stdout)

    # 2. Generate new random 32-character admin password
    new_admin_password = secrets.token_urlsafe(32)
    secret_data["stringData"]["AIRFLOW_ADMIN_PASSWORD"] = new_admin_password

    # 3. Write plain data temporarily to file
    with open(TARGET_FILE, "w", encoding="utf-8") as f:
        yaml.dump(secret_data, f)

    # 4. Encrypt with SOPS
    encrypt_cmd = [
        sops_bin,
        "--encrypt",
        "--age",
        AGE_RECIPIENT,
        "--encrypted-regex",
        "^(data|stringData)$",
        "--in-place",
        TARGET_FILE,
    ]
    subprocess.run(encrypt_cmd, check=True)
    print("✓ Successfully rotated Airflow admin password and re-encrypted with SOPS.")


if __name__ == "__main__":
    main()
