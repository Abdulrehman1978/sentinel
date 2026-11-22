#!/usr/bin/env python3
import os
import subprocess

raw_yaml = """apiVersion: v1
kind: Secret
metadata:
  name: database-credentials
  namespace: sentinel-data
type: Opaque
stringData:
  POSTGRES_DB: sentinel_data
  POSTGRES_USER: sentinel
  POSTGRES_PASSWORD: sentinel_secure_password_sops_protected
"""

target_path = "infra/k8s/base/data/database-credentials.enc.yaml"

with open(target_path, "w", encoding="utf-8") as f:
    f.write(raw_yaml)

print(f"Written raw template to {target_path}")

cmd = [
    "wsl", "bash", "-c",
    "cd /mnt/c/sentinel && /home/abdulrehman/.local/bin/sops --encrypt --in-place infra/k8s/base/data/database-credentials.enc.yaml"
]
subprocess.run(cmd, check=True)
print("SOPS encryption completed.")

with open(target_path, "r", encoding="utf-8") as f:
    encrypted_content = f.read()

print("Encrypted file preview:")
for line in encrypted_content.splitlines()[:25]:
    print(line)
