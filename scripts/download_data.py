from huggingface_hub import hf_hub_download

p = hf_hub_download(
    repo_id="yandex/yambda",
    repo_type="dataset",
    filename="flat/50m/multi_event.parquet",
    local_dir="data/raw/yambda",
)
print(p)
