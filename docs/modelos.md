# Modelos candidatos

Consultado el 2026-12-26 en Hugging Face. Todos se descargan por revisión fija y se comprueban
con SHA-256 antes de cargarlos.

| Modelo | Licencia | ¿Vale para uso personal? | Origen |
|---|---|---|---|
| screen2tex 104M | CC BY-NC-SA 4.0 | Sí, solo no comercial | `wei2hu0/screen2tex-student-104m` @ `3319cbf24023` |
| Uni-MuMER Qwen3.5-2B | Apache-2.0 | Sí | `phxember/Uni-MuMER-Qwen3.5-2B` @ `40a628829205` |
| Uni-MuMER Qwen3.5-4B | Apache-2.0 | Sí | `phxember/Uni-MuMER-Qwen3.5-4B` @ `29258dcd2821` |
| TexTeller 3.0 (reserva) | Apache-2.0 | Sí | `OleehyO/TexTeller` @ `7b96df06b9d8` |

Ninguno queda descartado por licencia. Los pesos nunca se copian a este repositorio.

## Versiones comprimidas de Uni-MuMER

Los autores solo publican los pesos completos (4,4 y 9,1 GB). Las versiones GGUF, necesarias para
ejecutarlos sin tarjeta gráfica, son conversiones de un tercero, `mradermacher`. La huella garantiza
que el archivo no cambia, no que la conversión sea fiel: si se eligen, conviene repetir la conversión
desde los pesos originales antes de conectar datos reales.

## Archivos y huellas

| Archivo | Revisión | MB | SHA-256 |
|---|---|---|---|
| screen2tex `encoder.int8.onnx` | `3319cbf24023` | 118 | `171d2c05206d54c70c47294932f1c15b8adfaa053d176f4f2701a43e1805dfe2` |
| screen2tex `decoder.int8.onnx` | `3319cbf24023` | 52 | `e78df474d9f632a7981112701a2eabd8ccc44a901f7dfd153bdfe049d5a55732` |
| Uni-MuMER 2B `Q4_K_M.gguf` | `9451fe296d68` | 1274 | `05eaa7c1593c1ba52d7b9ee848bd8303523be764e781aec9cb88a4442198f680` |
| Uni-MuMER 2B `Q8_0.gguf` | `9451fe296d68` | 2012 | `14d238e613737f612bb6ec82c0fd0085448cd957e5660b820bd4c3f3fa34246e` |
| Uni-MuMER 2B `mmproj-f16.gguf` | `9451fe296d68` | 668 | `efa4e7c7ad19508086a22df9377bd28bc40046a383341f0101c77964ddeb7607` |
| Uni-MuMER 4B `Q4_K_M.gguf` | `2cd8e2fc781b` | 2709 | `344006115a5edbb0b9f56f092831ec11b3bb2e07b9c88f6a85c647f2df995de1` |
| Uni-MuMER 4B `Q8_0.gguf` | `2cd8e2fc781b` | 4482 | `965f48c6163ecdd716059e67a186c1a1ae281e8248e50984a98f00df93fd84cd` |
| Uni-MuMER 4B `mmproj-f16.gguf` | `2cd8e2fc781b` | 672 | `a0a5907dc10f5ea6d43459efa9cc4f58e0cc2c9508c0ee568d8b6275efb78b17` |
| TexTeller `encoder_model.onnx` | `7b96df06b9d8` | 344 | `071afc0a0c92b2ee3847612127eb9e82b1c39413725e692f4405e5ea9e265bf0` |
| TexTeller `decoder_model_merged.onnx` | `7b96df06b9d8` | 909 | `8b78f10f67da98528fb507977f6d041fe0a8fb486a56b2132156f93b2d5de575` |

## Lector de frases (2026-12-28)

Qwen3.5 general, Apache-2.0, conversión a GGUF de `unsloth`. Se usa el de 4B.

| Archivo | Revisión | MB | SHA-256 |
|---|---|---|---|
| Qwen3.5-4B `Q4_K_M.gguf` | `e87f176479d0` | 2740 | `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` |
| Qwen3.5-4B `mmproj-F16.gguf` | `e87f176479d0` | 672 | `cd88edcf8d031894960bb0c9c5b9b7e1fea6ebee02b9f7ce925a00d12891f864` |

## InkTeX (2026-12-28)

Lee los trazos y la imagen dibujada a partir de ellos. Código MIT (`Wosca/inktex` @ `a1b381cef211`); pesos solo para uso no
comercial. Los `.pt` se han abierto con carga segura.

| Archivo | MB | SHA-256 |
|---|---|---|
| `inktex_v4_release.pt` | 763 | `6e98e1e5def3d5c90d85e1a8553c1992ecc88e5614fbc7b68886462c91a2da52` |
| `inktex-v4-onnx-fp16.zip` | 401 | `6fbcbe5afdb1db1ef882b103c9883901e6af2e9980a99f5ee20e3af46f34589c` |
| `inktex_v4_mini_release.pt` | 339 | `f8bb7804db665ce5a85552c4746005f2c8f470eaf7821779bbc5ba4f9db72bdc` |
| `inktex-coordinator-v2-onnx-fp16.zip` | 59 | `4d3b4110c60b0917faa3f1ce9ee3549078fe541ca376461079e178d7584ed055` |
