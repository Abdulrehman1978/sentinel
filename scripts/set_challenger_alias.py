from mlflow import MlflowClient

client = MlflowClient("http://localhost:5000")
client.set_registered_model_alias("sentinel-fraud-model", "challenger", "1")
print("Challenger alias set to version 1 successfully!")
