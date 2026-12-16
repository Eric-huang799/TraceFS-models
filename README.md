# TraceFS-models

Prebuilt **Qwen3-VL-Embedding-2B** weights for [TraceFS](https://github.com/Eric-huang799/TraceFS) visual search, so TraceFS users do not have to download the weights from Hugging Face by hand.

- Upstream: [Qwen/Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B)
- Pinned revision: `9f2f7e710d6d81056aa5c0a4f04764fec6bb7bda`
- License: Apache License 2.0 (see [LICENSE](LICENSE) and [MODEL_CARD.md](MODEL_CARD.md))
- Contents: 11 upstream inference files, **4,271,028,116 bytes** (4.27 GB)

## Download

```powershell
python download.py --out "C:\path\to\TraceFS\models\Qwen3-VL-Embedding-2B"
```

Options:

```powershell
# 只校验已有目录，不下载
python download.py --check-only --out "C:\path\to\TraceFS\models\Qwen3-VL-Embedding-2B"

# 使用镜像/自建地址覆盖 release 下载前缀
python download.py --base-url https://github.com/Eric-huang799/TraceFS-models/releases/download/v1.0.0
```

The script requires only the Python 3.12 standard library. It resumes interrupted downloads, verifies every part and every final file by SHA-256, and can be re-run at any time.

## Why the weights are not in the Git tree

GitHub rejects files over 100 MiB in ordinary commits, caps each release asset at 2 GiB, and the free Git LFS quota is far below 4.27 GB. The weights are therefore attached to the [v1.0.0 release](https://github.com/Eric-huang799/TraceFS-models/releases/tag/v1.0.0):

- 10 small tokenizer/config files, unchanged;
- `model.safetensors` split into `model.safetensors.part001` … `part003` (1,418,380,104 bytes each), raw slices concatenated in order.

`manifest.json` lists the release base URL, every file's size and SHA-256, and how the three parts form `model.safetensors` (SHA-256 `c73fa9caeddeb3ff831d46c085a7a5708343248ca777e90f2d486964464509c1`).

## Integration with TraceFS

1. Check for `models/Qwen3-VL-Embedding-2B/model.safetensors`.
2. If missing, prompt the user, then download the assets listed in `manifest.json` and verify SHA-256.
3. Put the 11 files in `models/Qwen3-VL-Embedding-2B/`; remove the temporary `*.part00N` files after concatenation.
4. Continue with the existing TraceFS setup (`setup --models ...` for the Agent Skill, or place the folder next to `TraceFS.exe`).

The manifest and license files are also mirrored in the repository root so the release tag is self-describing.
