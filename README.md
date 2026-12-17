# TraceFS-models

Prebuilt **Qwen3-VL-Embedding-2B** weights and an optional **portable visual runtime** for [TraceFS](https://github.com/Eric-huang799/TraceFS) visual search, so TraceFS users do not have to download weights from Hugging Face or install conda/Python by hand.

- Upstream: [Qwen/Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B)
- Pinned revision: `9f2f7e710d6d81056aa5c0a4f04764fec6bb7bda`
- License: Apache License 2.0 (see [LICENSE](LICENSE) and [MODEL_CARD.md](MODEL_CARD.md))
- Model contents: 11 upstream inference files, **4,271,028,116 bytes** (4.27 GB)
- Runtime: embedded CPython 3.12.7 + CPU PyTorch/Transformers, **154,843,549 bytes** compressed, **542,777,937 bytes** unpacked; no conda, pip or system Python required

## Download

Model only:

```powershell
python download.py --out "C:\path\to\TraceFS\models\Qwen3-VL-Embedding-2B"
```

Model + portable runtime (for machines without conda/Python):

```powershell
python download.py `
  --out "C:\path\to\TraceFS\models\Qwen3-VL-Embedding-2B" `
  --runtime-dir "C:\path\to\TraceFS\runtime\visual-py312"
```

Runtime only:

```powershell
python download.py --runtime-only --runtime-dir "C:\path\to\TraceFS\runtime\visual-py312"
```

Other options:

```powershell
# 只校验已有目录，不下载
python download.py --check-only --out "C:\path\to\TraceFS\models\Qwen3-VL-Embedding-2B" --runtime-dir "C:\path\to\TraceFS\runtime\visual-py312"

# 使用镜像/自建地址覆盖 release 下载前缀
python download.py --base-url https://github.com/Eric-huang799/TraceFS-models/releases/download/v1.0.0
```

The script requires only the Python 3.12 standard library. It resumes interrupted downloads, verifies every part and every final file by SHA-256, and can be re-run at any time.

## Portable visual runtime

`tracefs-visual-runtime-win64-cpu-v1.0.1.zip` contains an embedded Python 3.12.7 and all packages needed by `tracefs/visual_worker.py` (CPU-only `torch 2.11.0+cpu`, `torchvision 0.26.0+cpu`, `transformers 4.57.6`, `numpy`, `Pillow`, and their dependencies). It needs **no conda, pip, or system Python** at runtime. The embedded Python's `._pth` does not import `site`, so host-level user site-packages can never leak into the runtime.

After extraction, the runtime directory contains:

```text
runtime.json
python\python.exe
python\Lib\site-packages\...
```

TraceFS 1.1.3 detects an extracted runtime and the matching model automatically through its 「下载并配置」 prompt, so you can also let the app prepare and save this environment. To wire it in manually, set `TRACEFS_VISUAL_PYTHON` to `<extract-dir>\python\python.exe`. The runtime was verified end-to-end on this release: an extracted copy built an index for 3 test images through `visual_worker` and returned the correct text and reference-image rankings; the Agent Skill's `setup --gallery` and `images` (text + reference) also succeeded with a temporary `LOCALAPPDATA`. On the build machine (CPU, 4.27 GB model on local disk): about 10.7 s model load, 0.76 s image encode, 0.18 s text encode, 1.21/0.81 s warm text-query round trips, 16.2 s cold `images` query including model load.

`runtime-manifest.json` carries the archive name/size/SHA-256, layout, package versions and the release base URL. The runtime is CPU-only (works without a GPU, slower than CUDA); it does not include the model weights, which are the separate `manifest.json` download.

## Why the weights are not in the Git tree

GitHub rejects files over 100 MiB in ordinary commits, caps each release asset at 2 GiB, and the free Git LFS quota is far below 4.27 GB. The weights are therefore attached to the [v1.0.0 release](https://github.com/Eric-huang799/TraceFS-models/releases/tag/v1.0.0):

- 10 small tokenizer/config files, unchanged;
- `model.safetensors` split into `model.safetensors.part001` … `part003` (1,418,380,104 bytes each), raw slices concatenated in order.

`manifest.json` lists the release base URL, every file's size and SHA-256, and how the three parts form `model.safetensors` (SHA-256 `c73fa9caeddeb3ff831d46c085a7a5708343248ca777e90f2d486964464509c1`).

## Integration with TraceFS

1. Check for `models/Qwen3-VL-Embedding-2B/model.safetensors`.
2. If missing, prompt the user, then download the assets listed in `manifest.json` and verify SHA-256.
3. Put the 11 files in `models/Qwen3-VL-Embedding-2B/`; remove the temporary `*.part00N` files after concatenation.
4. On machines without a usable Python environment, also download/extract the runtime from `runtime-manifest.json`; TraceFS 1.1.3 can discover the extracted runtime automatically. When wiring the Python layer manually, use `<runtime-dir>/python/python.exe` as `TRACEFS_VISUAL_PYTHON`.
5. Continue with the existing TraceFS setup (`setup --models ...` for the Agent Skill, or place the folder next to `TraceFS.exe`).

The manifests and license files are also mirrored in the repository root so the release tag is self-describing.
